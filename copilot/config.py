"""Settings and the chat model (TECH-REQUIREMENTS S3 to S5).

This is the only file that reads settings and the only file that creates a
chat model. Every other file gets the model passed in, so tests can use the
fake model from tests/fakes.py.

This project runs on Groq: MODEL looks like "groq:MODEL-NAME" and the key is
GROQ_API_KEY. Phase 2 adds embeddings that run on this computer (FastEmbed) and
the vector database (Pinecone). Their packages are imported only when they are
used, so Phase 1 commands stay fast.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Iterable
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Any

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_core.rate_limiters import InMemoryRateLimiter

if TYPE_CHECKING:
    from pinecone import Pinecone

# S3: read .env once, when the module is imported. Values that are already set
# in the environment win, so tests can control settings with monkeypatch.
load_dotenv()

PROVIDER = "groq"
API_KEY_SETTING = "GROQ_API_KEY"
STAFF_TOKEN_SETTING = "STAFF_TOKEN"
DEFAULT_STORE_TODAY = "2026-12-21"
DEFAULT_REQUESTS_PER_MINUTE = 6.0
MAX_RETRIES = 3

# Phase 2
PINECONE_KEY_SETTING = "PINECONE_API_KEY"
EMBEDDING_PREFIX = "fastembed:"
E5_SMALL = "intfloat/multilingual-e5-small"
E5_SMALL_SIZE = 384
E5_SMALL_SOURCE = "Xenova/multilingual-e5-small"  # the same model, ready for FastEmbed
E5_SMALL_FILE = "onnx/model_quantized.onnx"  # 118 MB instead of 470 MB
DEFAULT_HELP_INDEX = "quickbasket-help"
DEFAULT_PINECONE_CLOUD = "aws"
DEFAULT_PINECONE_REGION = "us-east-1"
DEFAULT_DB_PATH = "db/quickbasket.db"
DEFAULT_LOG_PATH = "logs/copilot.jsonl"
DEFAULT_FRONTEND_ORIGIN = "http://localhost:3000"
DEFAULT_MAX_MESSAGES = 20  # G15: per customer, in 10 minutes
DEFAULT_MIN_SCORE = 0.835  # K7: measured for E5 small, see specs/phase2/04-knowledge-base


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


def secret_values() -> list[str]:
    """Return the secret settings that are set, so the logs can remove them (L4)."""
    names = (API_KEY_SETTING, STAFF_TOKEN_SETTING, PINECONE_KEY_SETTING)
    secrets_set = [_setting(name) for name in names]
    # L4, B18, G18: the API keys and the staff token are never logged
    return [value for value in secrets_set if value]


def staff_token() -> str:
    """Return the STAFF_TOKEN setting, or "" when it is not set (B16, B17)."""
    return _setting(STAFF_TOKEN_SETTING)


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
    """Make the Groq chat model named in MODEL (S4).

    It retries a few times and uses a rate limiter that keeps to
    REQUESTS_PER_MINUTE. The temperature is not set on purpose: the model
    keeps its default. Raises ConfigError with a clear message when the key
    or the model name is missing or wrong.
    """
    api_key = _setting(API_KEY_SETTING)
    model_name = _setting("MODEL")
    if not api_key:
        raise ConfigError(
            f"{API_KEY_SETTING} is missing. Copy .env.example to .env and add your free key "
            "from console.groq.com (API Keys)."
        )
    if not model_name:
        raise ConfigError(
            "MODEL is missing. Set it in .env, like MODEL=groq:MODEL-NAME "
            "(copy the exact name from console.groq.com)."
        )
    if not model_name.startswith(f"{PROVIDER}:") or model_name == f"{PROVIDER}:":
        raise ConfigError(
            f"MODEL must look like groq:MODEL-NAME, not {model_name!r}. Fix it in .env."
        )

    rate_limiter = InMemoryRateLimiter(
        requests_per_second=requests_per_minute() / 60,
        check_every_n_seconds=0.1,
        max_bucket_size=1,
    )
    return init_chat_model(
        model_name,
        api_key=api_key,
        max_retries=MAX_RETRIES,
        rate_limiter=rate_limiter,
    )


class LocalEmbeddings(Embeddings):
    """Embeddings from a free model that runs on this computer with FastEmbed (P3).

    The model is loaded, and downloaded the first time, when it is first used.
    """

    def __init__(self, model_name: str, size: int) -> None:
        self.model_name = model_name
        self.size = size
        self._model: Any = None

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Return one vector for each help page text."""
        return self._embed("passage: ", texts)

    def embed_query(self, text: str) -> list[float]:
        """Return the vector of one question."""
        return self._embed("query: ", [text])[0]

    def _embed(self, prefix: str, texts: Iterable[str]) -> list[list[float]]:
        """Embed the texts. Only E5 models need the prefix in front of each text."""
        if self._model is None:
            self._model = _load_text_model(self.model_name)
        start = prefix if "e5" in self.model_name.lower() else ""
        vectors = [
            [float(number) for number in vector]
            for vector in self._model.embed([start + text for text in texts])
        ]
        for vector in vectors:
            if len(vector) != self.size:
                raise ConfigError(
                    f"EMBEDDING_DIM is {self.size}, but {self.model_name} gives "
                    f"{len(vector)} numbers. Fix it in .env."
                )
        return vectors


def _load_text_model(name: str) -> Any:
    """Load a FastEmbed model. E5 small is not in FastEmbed's own list, so add it."""
    from fastembed import TextEmbedding
    from fastembed.common.model_description import ModelSource, PoolingType

    known = {model["model"].lower() for model in TextEmbedding.list_supported_models()}
    if name.lower() == E5_SMALL and E5_SMALL not in known:
        TextEmbedding.add_custom_model(
            model=E5_SMALL,
            pooling=PoolingType.MEAN,
            normalization=True,
            sources=ModelSource(hf=E5_SMALL_SOURCE),
            dim=E5_SMALL_SIZE,
            model_file=E5_SMALL_FILE,
        )
    elif name.lower() not in known:
        raise ConfigError(f"EMBEDDING_MODEL: FastEmbed does not know {name!r}. Fix it in .env.")
    # FastEmbed's own default is a temporary folder, which can be emptied at any time
    folder = fastembed_cache_path()
    if is_vercel():
        os.environ.setdefault("HF_HOME", folder)
    return TextEmbedding(model_name=name, cache_dir=folder)


def _embedding_size() -> int:
    """Return EMBEDDING_DIM as a whole number above 0."""
    value = _setting("EMBEDDING_DIM")
    if not value.isdecimal() or int(value) == 0:
        raise ConfigError(
            f"EMBEDDING_DIM must be a whole number above 0, like 384, not {value!r}. "
            "Fix it in .env."
        )
    return int(value)


def get_embeddings() -> Embeddings:
    """Return the embedding model named in EMBEDDING_MODEL (P3).

    Nothing is loaded yet. Raises ConfigError when a setting is missing or wrong.
    """
    value = _setting("EMBEDDING_MODEL")
    name = value.removeprefix(EMBEDDING_PREFIX)
    if not name or name == value:
        raise ConfigError(
            f"EMBEDDING_MODEL must look like {EMBEDDING_PREFIX}{E5_SMALL}, not {value!r}. "
            "Fix it in .env."
        )
    return LocalEmbeddings(name, _embedding_size())


def get_vector_client() -> Pinecone:
    """Return the Pinecone client (P3). Making it does not use the network."""
    api_key = _setting(PINECONE_KEY_SETTING)
    if not api_key:
        raise ConfigError(
            f"{PINECONE_KEY_SETTING} is missing. Add your free key from app.pinecone.io to .env."
        )
    from pinecone import Pinecone

    return Pinecone(api_key=api_key)


def help_index() -> str:
    """Return the name of the Pinecone index with the help pages (K4)."""
    return _setting("PINECONE_INDEX") or DEFAULT_HELP_INDEX


def index_place() -> tuple[str, str]:
    """Return the cloud and the region where a new Pinecone index is made (K4)."""
    return (
        _setting("PINECONE_CLOUD") or DEFAULT_PINECONE_CLOUD,
        _setting("PINECONE_REGION") or DEFAULT_PINECONE_REGION,
    )


def min_score() -> float:
    """Return MIN_SCORE, the search cutoff, as a number from 0 to 1 (K7)."""
    value = _setting("MIN_SCORE")
    if not value:
        return DEFAULT_MIN_SCORE
    try:
        number = float(value)
    except ValueError:
        number = -1.0
    if not 0 <= number <= 1:
        raise ConfigError(f"MIN_SCORE must be a number from 0 to 1, not {value!r}. Fix it in .env.")
    return number


def is_vercel() -> bool:
    """Return True when running inside Vercel's runtime or build environment."""
    return bool(_setting("VERCEL"))


def db_path() -> str:
    """Return the path of the SQLite file with the tickets (T1)."""
    return _setting("DB_PATH") or ("/tmp/quickbasket.db" if is_vercel() else DEFAULT_DB_PATH)


def log_path() -> str:
    """Return the JSONL log file path (writable /tmp on Vercel)."""
    return _setting("LOG_PATH") or ("/tmp/copilot.jsonl" if is_vercel() else DEFAULT_LOG_PATH)


def fastembed_cache_path() -> str:
    """Return the cache folder for FastEmbed models (writable /tmp on Vercel)."""
    default = "/tmp/fastembed" if is_vercel() else str(Path.home() / ".cache" / "fastembed")
    return _setting("FASTEMBED_CACHE_PATH") or default


def frontend_origin() -> str:
    """Return the one web address that may call the backend from a browser (A10)."""
    return _setting("FRONTEND_ORIGIN") or DEFAULT_FRONTEND_ORIGIN


def max_messages() -> int:
    """Return MAX_MESSAGES_PER_10_MIN, the chat messages of one customer in 10 minutes (G15)."""
    value = _setting("MAX_MESSAGES_PER_10_MIN")
    if not value:
        return DEFAULT_MAX_MESSAGES
    if not value.isdecimal() or int(value) == 0:
        raise ConfigError(
            f"MAX_MESSAGES_PER_10_MIN must be a whole number above 0, not {value!r}. Fix it in .env."
        )
    return int(value)


def check_rag() -> int:
    """P3: embed one text, call Pinecone once and print the result."""
    try:
        embeddings = get_embeddings()
        client = get_vector_client()
    except ConfigError as error:
        print(f"Setup problem: {error}", file=sys.stderr)
        return 1
    step = "The embedding model"
    try:
        vector = embeddings.embed_query("How much is the delivery fee?")
        print(f"Embedding length: {len(vector)}")
        step = "Pinecone"
        client.list_indexes()
    except ConfigError as error:
        print(f"Setup problem: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        # G18: only the kind of error, because its text could hold the key
        print(
            f"{step} did not work ({type(error).__name__}). Check your internet and .env.",
            file=sys.stderr,
        )
        return 1
    print("Pinecone OK")
    return 0


def main(argv: list[str] | None = None) -> int:
    """S5: make one real call to the model and print the reply. With "rag": check P3."""
    arguments = sys.argv[1:] if argv is None else argv
    if arguments[:1] == ["rag"]:
        return check_rag()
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
