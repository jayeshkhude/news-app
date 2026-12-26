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
    "LLM_API_KEY": "test-secret",
    "LLM_MODEL": "test-model",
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

    def test_required_configuration_and_safe_repr(self):
        os.environ.pop("LLM_MODEL")
        os.environ["LLM_API_KEY"] = "must-not-appear"
        with self.assertRaises(llm_client.LLMConfigurationError) as caught:
            llm_client.load_config()
        self.assertIn("LLM_MODEL", str(caught.exception))
        self.assertNotIn("must-not-appear", str(caught.exception))

        os.environ.update(_CONFIG)
        self.assertNotIn("test-secret", repr(llm_client.load_config()))

    def test_rejects_non_https_and_invalid_limits(self):
        os.environ["LLM_BASE_URL"] = "http://localhost/v1"
        with self.assertRaisesRegex(llm_client.LLMConfigurationError, "HTTPS URL"):
            llm_client.load_config()
        os.environ["LLM_BASE_URL"] = _CONFIG["LLM_BASE_URL"]
        os.environ["LLM_TIMEOUT"] = "0"
        with self.assertRaisesRegex(llm_client.LLMConfigurationError, "LLM_TIMEOUT"):
            llm_client.load_config()
        os.environ["LLM_TIMEOUT"] = "30"
        os.environ["LLM_MAX_RETRIES"] = "6"
        with self.assertRaisesRegex(llm_client.LLMConfigurationError, "LLM_MAX_RETRIES"):
            llm_client.load_config()

    def test_shared_client_and_configured_model(self):
        client = Mock()
        client.chat.completions.create.return_value = _response("done")
        with patch.object(llm_client, "OpenAI", return_value=client) as factory:
            first = llm_client.get_client()
            self.assertIs(first, llm_client.get_client())
            factory.assert_called_once_with(
                api_key="test-secret",
                base_url="https://llm.example/v1",
                timeout=30.0,
                max_retries=2,
            )
            response = llm_client.create_chat_completion(
                messages=[{"role": "user", "content": "hello"}]
            )

        self.assertEqual(response.choices[0].message.content, "done")
        client.chat.completions.create.assert_called_once_with(
            model="test-model",
            messages=[{"role": "user", "content": "hello"}],
        )

    def test_api_error_is_sanitized(self):
        class FakeStatusError(Exception):
            status_code = 401

        client = Mock()
        client.chat.completions.create.side_effect = FakeStatusError("test-secret leaked")
        with (
            patch.object(llm_client, "APIStatusError", FakeStatusError),
            patch.object(llm_client, "get_client", return_value=client),
        ):
            with self.assertRaises(llm_client.LLMRequestError) as caught:
                llm_client.create_chat_completion(messages=[])
        self.assertEqual(caught.exception.status_code, 401)
        self.assertNotIn("test-secret", str(caught.exception))

    def test_rate_limit_timeout_connection_and_empty_response(self):
        cases = (
            ("RateLimitError", "rate limit"),
            ("APITimeoutError", "timed out"),
            ("APIConnectionError", "connect"),
        )
        client = Mock()
        for error_name, expected_message in cases:
            with self.subTest(error=error_name):
                error_type = type("FakeError", (Exception,), {})
                client.chat.completions.create.side_effect = error_type()
                with (
                    patch.object(llm_client, error_name, error_type),
                    patch.object(llm_client, "get_client", return_value=client),
                ):
                    with self.assertRaisesRegex(
                        llm_client.LLMRequestError, expected_message
                    ):
                        llm_client.create_chat_completion(messages=[])

        client.chat.completions.create.side_effect = None
        client.chat.completions.create.return_value = _response(" ")
        with patch.object(llm_client, "get_client", return_value=client):
            with self.assertRaisesRegex(llm_client.LLMRequestError, "empty completion"):
                llm_client.create_chat_completion(messages=[])

    def test_sdk_retries_transient_server_error_with_bounded_retry(self):
        attempts = 0

        def respond(request):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                return httpx2.Response(500, request=request, json={"error": "temporary"})
            return httpx2.Response(
                200,
                request=request,
                json={
                    "id": "test",
                    "object": "chat.completion",
                    "created": 1,
                    "model": "test-model",
                    "choices": [{
                        "index": 0,
                        "message": {"role": "assistant", "content": "ok"},
                        "finish_reason": "stop",
                    }],
                },
            )

        http_client = httpx2.Client(transport=httpx2.MockTransport(respond))
        self.addCleanup(http_client.close)
        os.environ["LLM_MAX_RETRIES"] = "1"
        with patch.object(
            llm_client,
            "OpenAI",
            side_effect=lambda **kwargs: SDKOpenAI(
                **kwargs, http_client=http_client
            ),
        ):
            result = llm_client.create_chat_completion(messages=[])
        self.assertEqual(result.choices[0].message.content, "ok")
        self.assertEqual(attempts, 2)


if __name__ == "__main__":
    unittest.main()
