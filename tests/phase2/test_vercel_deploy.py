"""Vercel deployment readiness tests (specs/phase2/10-vercel-deploy: V1 to V3)."""

import importlib
import json
import sys
import tomllib
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from copilot import config
from tests.fakes import FakeChatModel, fake_embeddings, memory_pinecone

ROOT = Path(__file__).resolve().parents[2]


def test_V1a_local_defaults_stay_unchanged_without_vercel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in ("VERCEL", "DB_PATH", "LOG_PATH", "FASTEMBED_CACHE_PATH"):
        monkeypatch.delenv(name, raising=False)
    assert config.is_vercel() is False
    assert config.db_path() == "db/quickbasket.db"
    assert config.log_path() == "logs/copilot.jsonl"
    assert Path(config.fastembed_cache_path()) == Path.home() / ".cache" / "fastembed"


def test_V1b_vercel_uses_tmp_paths_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("DB_PATH", "LOG_PATH", "FASTEMBED_CACHE_PATH"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("VERCEL", "1")
    assert config.is_vercel() is True
    assert config.db_path() == "/tmp/quickbasket.db"
    assert config.log_path() == "/tmp/copilot.jsonl"
    assert config.fastembed_cache_path() == "/tmp/fastembed"


def test_V1c_explicit_env_overrides_win_on_vercel(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("DB_PATH", "/tmp/custom.db")
    monkeypatch.setenv("LOG_PATH", "/tmp/custom.jsonl")
    monkeypatch.setenv("FASTEMBED_CACHE_PATH", "/tmp/custom-cache")
    assert config.db_path() == "/tmp/custom.db"
    assert config.log_path() == "/tmp/custom.jsonl"
    assert config.fastembed_cache_path() == "/tmp/custom-cache"


def test_V1d_create_app_uses_config_log_path_when_omitted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from copilot.api import create_app

    target_log = tmp_path / "vercel-log.jsonl"
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "vercel.db"))
    monkeypatch.setenv("LOG_PATH", str(target_log))
    app = create_app(
        model=FakeChatModel(responses=[]),
        search=object(),
    )
    client = TestClient(app)
    client.post("/api/login", json={"customer_id": "C-101", "last4": "4567"})
    assert target_log.is_file()
    assert '"login"' in target_log.read_text(encoding="utf-8")


def test_V2a_vercel_entrypoint_exports_working_fastapi_app(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "vercel.db"))
    monkeypatch.setenv("LOG_PATH", str(tmp_path / "vercel.jsonl"))
    monkeypatch.setattr(config, "get_model", lambda: FakeChatModel(responses=[]))
    monkeypatch.setattr(config, "get_vector_client", memory_pinecone)
    monkeypatch.setattr(config, "get_embeddings", fake_embeddings)

    sys.modules.pop("copilot.vercel_app", None)
    vercel_app = importlib.import_module("copilot.vercel_app")
    assert isinstance(vercel_app.app, FastAPI)

    client = TestClient(vercel_app.app)
    assert client.get("/api/health").json() == {"status": "ok"}
    page = client.get("/")
    assert page.status_code == 200
    assert "QuickBasket" in page.text


def test_V3a_vercel_config_entrypoint_and_ignore_are_valid() -> None:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject["tool"]["vercel"]["entrypoint"] == "copilot.vercel_app:app"

    vercel_json = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
    assert vercel_json["functions"]["copilot/vercel_app.py"]["maxDuration"] == 300

    ignored = {
        line.strip()
        for line in (ROOT / ".vercelignore").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    for entry in ("tests/", "evals/", "specs/", "db/", "logs/", ".env", "*.docx"):
        assert entry in ignored, entry
    for kept in ("copilot/", "data/", "web/"):
        assert kept not in ignored, kept
