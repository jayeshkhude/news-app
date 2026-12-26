"""Central cloud LLM configuration and OpenAI-compatible chat-completions client."""

import os
import threading
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    OpenAI,
    OpenAIError,
    RateLimitError,
)


_MAX_RETRIES = 5
_MAX_TIMEOUT_SECONDS = 300
_client_lock = threading.Lock()
_client_config = None
_client_instance = None


@dataclass(frozen=True)
class LLMConfig:
    provider: str
    base_url: str
    api_key: str = field(repr=False)
    model: str
    timeout: float
    max_retries: int


class LLMConfigurationError(RuntimeError):
    """Raised when required LLM environment variables are missing or invalid."""


class LLMRequestError(RuntimeError):
    """Safe-to-display LLM request failure; never includes provider response bodies."""

    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code = status_code


def load_config() -> LLMConfig:
    required = ("LLM_PROVIDER", "LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL")
    values = {name: os.environ.get(name, "").strip() for name in required}
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise LLMConfigurationError(
            "Missing required LLM environment variable(s): " + ", ".join(missing)
        )

    try:
        parsed_url = urlsplit(values["LLM_BASE_URL"])
        if (
            parsed_url.scheme.lower() != "https"
            or not parsed_url.hostname
            or parsed_url.username
            or parsed_url.password
            or parsed_url.query
            or parsed_url.fragment
        ):
            raise ValueError
    except ValueError:
        raise LLMConfigurationError(
            "LLM_BASE_URL must be an HTTPS URL without embedded credentials, query, or fragment."
        ) from None

    try:
        timeout = float(os.environ.get("LLM_TIMEOUT", "30"))
    except ValueError:
        raise LLMConfigurationError(
            "LLM_TIMEOUT must be a number from 0 to 300 seconds."
        ) from None
    if not 0 < timeout <= _MAX_TIMEOUT_SECONDS:
        raise LLMConfigurationError(
            "LLM_TIMEOUT must be greater than 0 and no more than 300 seconds."
        )

    retries_raw = os.environ.get("LLM_MAX_RETRIES", "2").strip()
    try:
        max_retries = int(retries_raw)
    except ValueError:
        raise LLMConfigurationError(
            "LLM_MAX_RETRIES must be an integer from 0 to 5."
        ) from None
    if not 0 <= max_retries <= _MAX_RETRIES:
        raise LLMConfigurationError("LLM_MAX_RETRIES must be an integer from 0 to 5.")

    return LLMConfig(
        provider=values["LLM_PROVIDER"],
        base_url=values["LLM_BASE_URL"],
        api_key=values["LLM_API_KEY"],
        model=values["LLM_MODEL"],
        timeout=timeout,
        max_retries=max_retries,
    )


def get_client() -> OpenAI:
    """Return a shared client, rebuilding it only when its configuration changes."""
    global _client_config, _client_instance
    config = load_config()
    with _client_lock:
        if _client_config != config:
            _client_instance = OpenAI(
                api_key=config.api_key,
                base_url=config.base_url,
                timeout=config.timeout,
                max_retries=config.max_retries,
            )
            _client_config = config
        return _client_instance


def create_chat_completion(*, messages, **options):
    """Send a completion using configured model and bounded SDK retry behavior."""
    config = load_config()
    try:
        response = get_client().chat.completions.create(
            model=config.model,
            messages=messages,
            **options,
        )
    except RateLimitError:
        raise LLMRequestError(
            "LLM provider rate limit exceeded.", status_code=429
        ) from None
    except APITimeoutError:
        raise LLMRequestError(
            "LLM provider request timed out.", status_code=504
        ) from None
    except APIConnectionError:
        raise LLMRequestError(
            "Unable to connect to the configured LLM provider.", status_code=502
        ) from None
    except APIStatusError as error:
        status_code = error.status_code
        if status_code in (401, 403):
            message = f"LLM provider rejected credentials or access (HTTP {status_code})."
        else:
            message = f"LLM provider returned an API error (HTTP {status_code})."
        raise LLMRequestError(message, status_code=status_code) from None
    except OpenAIError:
        raise LLMRequestError("LLM provider request failed.") from None

    choices = getattr(response, "choices", None)
    if not choices:
        raise LLMRequestError("LLM provider returned no completion choices.")
    message = getattr(choices[0], "message", None)
    content = getattr(message, "content", None)
    if (
        content is None
        or (isinstance(content, str) and not content.strip())
        or (isinstance(content, list) and not content)
    ):
        raise LLMRequestError("LLM provider returned an empty completion.")
    return response
