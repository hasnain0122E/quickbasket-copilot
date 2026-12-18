"""A fake chat model for tests (TECH-REQUIREMENTS S6).

It returns replies scripted in advance, records every list of messages it
receives, works inside LangChain's create_agent (it accepts bind_tools) and
never uses the network. LangChain's own GenericFakeChatModel cannot call tools
inside create_agent, so we write our own small one.

Example:
    model = FakeChatModel(responses=[
        tool_call("get_order", order_id="QB-1001"),  # 1st model call: ask for a tool
        "Your order was delivered.",                 # 2nd model call: plain reply
    ])
"""

from collections.abc import Callable, Sequence
from itertools import count
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel, LanguageModelInput
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable, RunnableLambda
from langchain_core.tools import BaseTool
from pydantic import Field

_ids = count(1)


def tool_call(name: str, **args: Any) -> AIMessage:
    """Build a scripted model reply that asks for one tool call."""
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": args, "id": f"call_{next(_ids)}", "type": "tool_call"}],
    )


class FakeChatModel(BaseChatModel):
    """A chat model that plays back scripted replies, in order.

    responses: plain text or AIMessage (use tool_call() for tool calls).
    structured_responses: objects returned by with_structured_output (triage bonus).
    calls: every list of messages the model received, one entry per call.
    """

    responses: list[str | AIMessage] = Field(default_factory=list)
    structured_responses: list[Any] = Field(default_factory=list)
    calls: list[list[BaseMessage]] = Field(default_factory=list)
    structured_calls: list[Any] = Field(default_factory=list)
    bound_tools: list[str] = Field(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "fake-chat-model"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.calls.append(list(messages))
        position = len(self.calls) - 1
        if position >= len(self.responses):
            raise AssertionError(
                f"FakeChatModel was called {len(self.calls)} times, "
                f"but only {len(self.responses)} replies were scripted."
            )
        reply = self.responses[position]
        message = reply.model_copy() if isinstance(reply, AIMessage) else AIMessage(content=reply)
        return ChatResult(generations=[ChatGeneration(message=message)])

    def bind_tools(
        self,
        tools: Sequence[dict[str, Any] | type | Callable | BaseTool],
        **kwargs: Any,
    ) -> Runnable[LanguageModelInput, AIMessage]:
        """Remember the tool names and return the same model (create_agent needs this)."""
        self.bound_tools = [getattr(tool, "name", str(tool)) for tool in tools]
        return self

    def with_structured_output(self, schema: Any, **kwargs: Any) -> Runnable:  # type: ignore[override]
        """Return a runnable that plays back structured_responses, in order."""

        def answer(prompt: Any) -> Any:
            self.structured_calls.append(prompt)
            position = len(self.structured_calls) - 1
            if position >= len(self.structured_responses):
                raise AssertionError("No more scripted structured responses.")
            return self.structured_responses[position]

        return RunnableLambda(answer)

    @property
    def call_count(self) -> int:
        """How many times the model was called."""
        return len(self.calls)
