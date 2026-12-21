"""Setup tests (TECH-REQUIREMENTS S4, S6, S7). They never call the real model."""

import json
from pathlib import Path

import pytest
from langchain.agents import create_agent
from langchain_core.messages import ToolMessage
from langchain_core.tools import tool
from pydantic import BaseModel

from copilot import config
from tests.fakes import FakeChatModel, tool_call

DATA = Path(__file__).resolve().parent.parent / "data"


def test_S7a_data_files_load_25_orders_and_20_products() -> None:
    orders = json.loads((DATA / "orders.json").read_text(encoding="utf-8"))
    products = json.loads((DATA / "products.json").read_text(encoding="utf-8"))
    assert len(orders) == 25
    assert len(products) == 20
    assert (DATA / "policies.md").read_text(encoding="utf-8").strip()


def test_S7b_fake_model_calls_one_tool_inside_an_agent() -> None:
    ran_with: list[str] = []

    @tool
    def echo(text: str) -> str:
        """Repeat the text back."""
        ran_with.append(text)
        return f"echo: {text}"

    model = FakeChatModel(responses=[tool_call("echo", text="hello"), "All done."])
    agent = create_agent(model, tools=[echo])

    result = agent.invoke({"messages": [{"role": "user", "content": "say hello"}]})

    assert ran_with == ["hello"]  # the tool really ran, with the scripted input
    assert model.call_count == 2
    assert model.bound_tools == ["echo"]
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert [m.content for m in tool_messages] == ["echo: hello"]
    assert any(isinstance(m, ToolMessage) for m in model.calls[1])  # 2nd call saw the result
    assert result["messages"][-1].content == "All done."


def test_S7c_settings_are_read_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STORE_TODAY", "2026-12-25")
    monkeypatch.setenv("REQUESTS_PER_MINUTE", "12")
    assert config.store_today() == "2026-12-25"
    assert config.requests_per_minute() == 12


def test_S7d_store_today_defaults_to_21_december(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("STORE_TODAY", raising=False)
    assert config.store_today() == "2026-12-21"


def test_S4a_missing_key_stops_with_a_clear_message(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("MODEL", "groq:openai/gpt-oss-20b")
    with pytest.raises(config.ConfigError, match="GROQ_API_KEY"):
        config.get_model()


def test_S4b_missing_model_name_stops_with_a_clear_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "not-a-real-key")
    monkeypatch.delenv("MODEL", raising=False)
    with pytest.raises(config.ConfigError, match="MODEL is missing"):
        config.get_model()


def test_S4c_model_comes_from_settings_with_retries_and_rate_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Building the model object makes no network call.
    monkeypatch.setenv("GROQ_API_KEY", "not-a-real-key")
    monkeypatch.setenv("MODEL", "groq:openai/gpt-oss-20b")
    monkeypatch.setenv("REQUESTS_PER_MINUTE", "6")
    model = config.get_model()
    assert model.model_name == "openai/gpt-oss-20b"
    assert model.max_retries == config.MAX_RETRIES
    assert model.rate_limiter is not None
    assert model.rate_limiter.requests_per_second == pytest.approx(0.1)


def test_S4d_model_without_groq_prefix_stops_with_a_clear_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "not-a-real-key")
    monkeypatch.setenv("MODEL", "openai/gpt-oss-20b")  # "groq:" forgotten
    with pytest.raises(config.ConfigError, match="groq:MODEL-NAME"):
        config.get_model()


def test_S6a_fake_model_returns_scripted_structured_output() -> None:
    class Answer(BaseModel):
        word: str

    model = FakeChatModel(structured_responses=[Answer(word="hi")])
    assert model.with_structured_output(Answer).invoke("anything") == Answer(word="hi")


# Backend bonus: the staff token (specs/05-backend B16 to B18)


def test_staff_token_reads_the_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STAFF_TOKEN", "test-staff-token")
    assert config.staff_token() == "test-staff-token"

    monkeypatch.delenv("STAFF_TOKEN")
    assert config.staff_token() == ""


def test_staff_token_is_hidden_by_mask_text(monkeypatch: pytest.MonkeyPatch) -> None:
    from copilot.logs import mask_text

    monkeypatch.setenv("STAFF_TOKEN", "test-staff-token")

    assert "test-staff-token" in config.secret_values()
    assert "test-staff-token" not in mask_text("the header was test-staff-token")
