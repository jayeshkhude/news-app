import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx2
from openai import OpenAI as SDKOpenAI

from backend import llm_client


_CONFIG = {
    "LLM_PROVIDER": "test-provider",
    "LLM_BASE_URL": "https://llm.example/v1",
    "LLM_API_KEY": "test-secret-key",
    "LLM_MODEL": "test-chat-model",
    "LLM_TIMEOUT": "12.5",
    "LLM_MAX_RETRIES": "2",
}


def _response(content):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


class LLMClientTests(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(os.environ, _CONFIG, clear=True)
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.reset_client()
        self.addCleanup(self.reset_client)

    @staticmethod
    def reset_client():
        with llm_client._client_lock:
            llm_client._client_config = None
            llm_client._client_instance = None

    def test_missing_required_variables_are_named_without_exposing_key(self):
        os.environ.pop("LLM_MODEL")
        os.environ["LLM_API_KEY"] = "must-not-appear-in-errors"

        with self.assertRaises(llm_client.LLMConfigurationError) as caught:
            llm_client.load_config()

        self.assertIn("LLM_MODEL", str(caught.exception))
        self.assertNotIn("must-not-appear-in-errors", str(caught.exception))

    def test_config_validation_and_shared_client_rebuild(self):
        config = llm_client.load_config()
        self.assertEqual(config.timeout, 12.5)
        self.assertEqual(config.max_retries, 2)
        self.assertNotIn("test-secret-key", repr(config))

        with patch.object(
            llm_client, "OpenAI", side_effect=[Mock(), Mock()]
        ) as openai:
            first = llm_client.get_client()
            second = llm_client.get_client()
            self.assertIs(first, second)
            openai.assert_called_once_with(
                api_key="test-secret-key",
                base_url="https://llm.example/v1",
                timeout=12.5,
                max_retries=2,
            )

            os.environ["LLM_MODEL"] = "new-model"
            third = llm_client.get_client()
            self.assertIsNot(first, third)
            self.assertEqual(openai.call_count, 2)

    def test_invalid_endpoint_timeout_and_retry_values_fail_clearly(self):
        os.environ["LLM_BASE_URL"] = "http://localhost:11434/v1"
        with self.assertRaisesRegex(llm_client.LLMConfigurationError, "HTTPS URL"):
            llm_client.load_config()

        os.environ["LLM_BASE_URL"] = _CONFIG["LLM_BASE_URL"]
        os.environ["LLM_TIMEOUT"] = "0"
        with self.assertRaisesRegex(llm_client.LLMConfigurationError, "LLM_TIMEOUT"):
            llm_client.load_config()

        os.environ["LLM_TIMEOUT"] = "12"
        os.environ["LLM_MAX_RETRIES"] = "6"
        with self.assertRaisesRegex(llm_client.LLMConfigurationError, "LLM_MAX_RETRIES"):
            llm_client.load_config()

    def test_completion_uses_configured_model(self):
        client = Mock()
        client.chat.completions.create.return_value = _response("done")
        with patch.object(llm_client, "get_client", return_value=client):
            response = llm_client.create_chat_completion(
                messages=[{"role": "user", "content": "hello"}],
                max_tokens=50,
            )

        self.assertEqual(response.choices[0].message.content, "done")
        client.chat.completions.create.assert_called_once_with(
            model="test-chat-model",
            messages=[{"role": "user", "content": "hello"}],
            max_tokens=50,
        )

    def test_api_errors_are_sanitized(self):
        class FakeStatusError(Exception):
            status_code = 401

        client = Mock()
        client.chat.completions.create.side_effect = FakeStatusError(
            "provider echoed test-secret-key"
        )
        with (
            patch.object(llm_client, "APIStatusError", FakeStatusError),
            patch.object(llm_client, "get_client", return_value=client),
        ):
            with self.assertRaises(llm_client.LLMRequestError) as caught:
                llm_client.create_chat_completion(messages=[])

        self.assertEqual(caught.exception.status_code, 401)
        self.assertIn("HTTP 401", str(caught.exception))
        self.assertNotIn("test-secret-key", str(caught.exception))

    def test_rate_limit_timeout_and_empty_responses_are_reported(self):
        class FakeRateLimitError(Exception):
            pass

        class FakeTimeoutError(Exception):
            pass

        class FakeConnectionError(Exception):
            pass

        client = Mock()
        client.chat.completions.create.side_effect = FakeRateLimitError()
        with (
            patch.object(llm_client, "RateLimitError", FakeRateLimitError),
            patch.object(llm_client, "get_client", return_value=client),
        ):
            with self.assertRaisesRegex(llm_client.LLMRequestError, "rate limit"):
                llm_client.create_chat_completion(messages=[])

        client.chat.completions.create.side_effect = FakeTimeoutError()
        with (
            patch.object(llm_client, "APITimeoutError", FakeTimeoutError),
            patch.object(llm_client, "get_client", return_value=client),
        ):
            with self.assertRaisesRegex(llm_client.LLMRequestError, "timed out"):
                llm_client.create_chat_completion(messages=[])

        client.chat.completions.create.side_effect = FakeConnectionError()
        with (
            patch.object(llm_client, "APIConnectionError", FakeConnectionError),
            patch.object(llm_client, "get_client", return_value=client),
        ):
            with self.assertRaisesRegex(llm_client.LLMRequestError, "connect"):
                llm_client.create_chat_completion(messages=[])

        client.chat.completions.create.side_effect = None
        client.chat.completions.create.return_value = _response("")
        with patch.object(llm_client, "get_client", return_value=client):
            with self.assertRaisesRegex(llm_client.LLMRequestError, "empty completion"):
                llm_client.create_chat_completion(messages=[])

    def test_sdk_retries_transient_server_errors_with_configured_bound(self):
        attempts = 0

        def respond(request):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                return httpx2.Response(
                    500,
                    request=request,
                    json={"error": {"message": "temporary"}},
                )
            return httpx2.Response(
                200,
                request=request,
                json={
                    "id": "chatcmpl-test",
                    "object": "chat.completion",
                    "created": 1,
                    "model": "test-chat-model",
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": "recovered"},
                            "finish_reason": "stop",
                        }
                    ],
                },
            )

        http_client = httpx2.Client(transport=httpx2.MockTransport(respond))
        self.addCleanup(http_client.close)
        original_openai = SDKOpenAI

        def sdk_factory(**options):
            return original_openai(**options, http_client=http_client)

        os.environ["LLM_MAX_RETRIES"] = "1"
        with patch.object(llm_client, "OpenAI", side_effect=sdk_factory):
            response = llm_client.create_chat_completion(messages=[])

        self.assertEqual(response.choices[0].message.content, "recovered")
        self.assertEqual(attempts, 2)


if __name__ == "__main__":
    unittest.main()
