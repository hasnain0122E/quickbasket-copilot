"""Settings and the chat model (TECH-REQUIREMENTS S3 to S5).

This is the only file that reads settings and the only file that creates a
chat model. Every other file gets the model passed in, so tests can use the
fake model from tests/fakes.py.
"""

import os
import sys
from datetime import date

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.rate_limiters import InMemoryRateLimiter

# S3: read .env once, when the module is imported. Values that are already set
# in the environment win, so tests can control settings with monkeypatch.
load_dotenv()

DEFAULT_STORE_TODAY = "2026-12-21"
DEFAULT_REQUESTS_PER_MINUTE = 6.0
MAX_RETRIES = 3


class ConfigError(RuntimeError):
    """A setting is missing or wrong. The message says how to fix it."""


def _setting(name: str) -> str:
    """Return a setting from the environment, or "" when it is missing."""
    return os.environ.get(name, "").strip()


def store_today() -> str:
    """Return the store's today (STORE_TODAY) as text, like "2026-12-21"."""
    value = _setting("STORE_TODAY") or DEFAULT_STORE_TODAY
    try:
        date.fromisoformat(value)
    except ValueError:
        raise ConfigError(
            f"STORE_TODAY must be a date like 2026-12-21, not {value!r}. Fix it in .env."
        ) from None
    return value


def requests_per_minute() -> float:
    """Return REQUESTS_PER_MINUTE as a positive number (default 6)."""
    value = _setting("REQUESTS_PER_MINUTE")
    if not value:
        return DEFAULT_REQUESTS_PER_MINUTE
    try:
        number = float(value)
    except ValueError:
        number = 0.0
    if number <= 0:
        raise ConfigError(
            f"REQUESTS_PER_MINUTE must be a number above 0, not {value!r}. Fix it in .env."
        )
    return number


def get_model() -> BaseChatModel:
    """Make the chat model named in MODEL (S4).

    It retries a few times and uses a rate limiter that keeps to
    REQUESTS_PER_MINUTE. The temperature is not set on purpose: Gemini 3
    models should keep their default. Raises ConfigError with a clear message
    when the key or the model name is missing.
    """
    api_key = _setting("GOOGLE_API_KEY")
    model_name = _setting("MODEL")
    if not api_key:
        raise ConfigError(
            "GOOGLE_API_KEY is missing. Copy .env.example to .env and add your free key "
            "from Google AI Studio."
        )
    if not model_name:
        raise ConfigError(
            "MODEL is missing. Set it in .env, like MODEL=google_genai:gemini-3.1-flash-lite."
        )

    rate_limiter = InMemoryRateLimiter(
        requests_per_second=requests_per_minute() / 60,
        check_every_n_seconds=0.1,
        max_bucket_size=1,
    )
    return init_chat_model(
        model_name,
        google_api_key=api_key,
        max_retries=MAX_RETRIES,
        rate_limiter=rate_limiter,
    )


def main() -> int:
    """S5: make one real call to the model and print the reply."""
    try:
        model = get_model()
    except ConfigError as error:
        print(f"Setup problem: {error}", file=sys.stderr)
        return 1
    print(f"Model: {_setting('MODEL')}  Store today: {store_today()}")
    reply = model.invoke("Reply with one short friendly sentence to say you are working.")
    print(f"Reply: {reply.text}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
