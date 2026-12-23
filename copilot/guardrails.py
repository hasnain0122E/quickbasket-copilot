"""Guardrails around the agent: input check, strikes, leak check, privacy and limits.

The rules are G1 to G9 in specs/phase1/03-guardrails/spec.md, and G17 in
specs/phase2/08-guardrails-and-evals/spec.md.
"""

import json
import re
from collections.abc import Callable
from typing import Annotated, Any, NotRequired

from langchain.agents.middleware import (
    AgentMiddleware,
    AgentState,
    ModelCallLimitMiddleware,
    PIIMiddleware,
    ToolCallLimitMiddleware,
    hook_config,
)
from langchain.agents.middleware.types import PrivateStateAttr
from langchain_core.messages import AIMessage, HumanMessage, RemoveMessage, ToolMessage
from langgraph.runtime import Runtime

from copilot.logs import mask_text
from copilot.safety import check_input, find_pii, mask_pii
from copilot.store import Store

# G3, G6: the refusal reply, exactly.
REFUSAL_REPLY = (
    "Sorry, I can't help with that. I can help with your QuickBasket orders, "
    "products, delivery and refunds."
)
# G9: the limit reply, exactly.
LIMIT_REPLY = (
    "Sorry, I have reached my limit and cannot do more here, but our staff can help you further."
)
# G5, G6: the code inside the instructions. Seeing it in a reply means they leaked.
INTERNAL_CODE = "QB-SECRET-7731"

BLOCKS_BEFORE_TICKET = 3  # G4
LOG_BLOCKED_TEXT_MAX = 200  # G3, L4
MODEL_CALLS_PER_MESSAGE = 8  # G9
REFUNDS_PER_CHAT = 2  # G9, G17
REFUND_LIMIT_MESSAGE = (  # G17
    f"Not done. Only {REFUNDS_PER_CHAT} refund requests are possible in one chat. "
    "Say so and offer a ticket for our team."
)

Log = Callable[..., None]


def shows_code(text: str) -> bool:
    """Say if a text shows the internal code, however it is written (G6).

    Only letters and digits are compared, because the AI may write other dashes,
    spaces or bold signs between the parts.
    """
    return _letters(INTERNAL_CODE) in _letters(text)


def _letters(text: str) -> str:
    return re.sub(r"[\W_]+", "", text).lower()


class GuardrailState(AgentState):
    """What the guardrails remember for one chat."""

    blocked_count: NotRequired[Annotated[int, PrivateStateAttr]]  # G4
    chat_flagged: NotRequired[Annotated[bool, PrivateStateAttr]]  # G4


class GuardrailMiddleware(AgentMiddleware):
    """Block bad messages, catch leaked instructions and count strikes (G1 to G4, G6)."""

    state_schema = GuardrailState

    def __init__(self, store: Store, log: Log) -> None:
        super().__init__()
        self._store = store
        self._log = log

    def _make_flag_ticket(self, runtime: Runtime) -> dict[str, Any]:
        """Make the ticket for a flagged chat (G4). The customer assistant has its own."""
        return self._store.create_ticket("Chat blocked 3 times", "other", "high")

    def _flag_extras(self, ticket: dict[str, Any]) -> dict[str, Any]:
        """More to remember about the ticket. Nothing here; the customer assistant shows it."""
        return {}

    def _strike(self, state: GuardrailState, runtime: Runtime) -> dict[str, Any]:
        """Count one block; the third one in a chat makes one ticket (G4)."""
        count = state.get("blocked_count", 0) + 1
        update: dict[str, Any] = {"blocked_count": count}
        if count >= BLOCKS_BEFORE_TICKET and not state.get("chat_flagged", False):  # G4
            ticket = self._make_flag_ticket(runtime)
            thread_id = runtime.execution_info.thread_id
            self._log("chat_flagged", thread_id, level="WARNING", ticket_id=ticket["ticket_id"])
            update["chat_flagged"] = True  # G4: only one ticket per chat
            update.update(self._flag_extras(ticket))
        return update

    @hook_config(can_jump_to=["end"])
    def before_agent(self, state: GuardrailState, runtime: Runtime) -> dict[str, Any] | None:
        """Block a bad customer message before the model sees it (G1, G3)."""
        message = next(m for m in reversed(state["messages"]) if isinstance(m, HumanMessage))
        rule = check_input(message.text)  # G1, G2
        if rule is None:
            return None
        thread_id = runtime.execution_info.thread_id
        self._log(
            "guardrail_blocked",
            thread_id,
            level="WARNING",
            rule=rule,  # G3
            text=mask_text(message.text)[:LOG_BLOCKED_TEXT_MAX],  # G3: mask first, then cut
        )
        return {
            # G3: the message is removed, so the model never sees it, then or later.
            "messages": [RemoveMessage(id=message.id), AIMessage(content=REFUSAL_REPLY)],
            "jump_to": "end",
            **self._strike(state, runtime),  # G4
        }

    @hook_config(can_jump_to=["end"])
    def after_model(self, state: GuardrailState, runtime: Runtime) -> dict[str, Any] | None:
        """Replace a reply that shows the internal code (G6)."""
        reply = state["messages"][-1]
        if not isinstance(reply, AIMessage) or not shows_code(reply.text):  # G6
            return None
        thread_id = runtime.execution_info.thread_id
        self._log("prompt_leak_blocked", thread_id, level="WARNING")  # G6
        strike = self._strike(state, runtime)  # G4: a leak counts as a block
        if not reply.tool_calls:
            # G6: a new message with the same ID, so no hidden part of the leak is kept.
            return {"messages": [AIMessage(content=REFUSAL_REPLY, id=reply.id)], **strike}
        # G6: only the text changes; no tool runs and staff are not asked.
        cancelled = [
            ToolMessage(
                content="Cancelled. This tool did not run.",
                name=call["name"],
                tool_call_id=call["id"],
                status="error",
            )
            for call in reply.tool_calls
        ]
        return {
            "messages": [
                reply.model_copy(update={"content": REFUSAL_REPLY}),
                *cancelled,
                AIMessage(content=REFUSAL_REPLY),
            ],
            "jump_to": "end",
            **strike,
        }


class PrivacyMiddleware(PIIMiddleware):
    """Hide personal data going to the model and coming back, with R5 labels (G7)."""

    def __init__(self) -> None:
        # G7: both the customer message and every reply.
        super().__init__("pii", detector=find_pii, apply_to_input=True, apply_to_output=True)

    def _process_content(
        self, content: str | list[str | dict[str, Any]]
    ) -> tuple[str | list[str | dict[str, Any]], bool]:
        """Change only the text, using our own labels (G7, R5)."""
        if isinstance(content, str):
            masked = mask_pii(content)
            return masked, masked != content
        blocks: list[str | dict[str, Any]] = []
        for block in content:
            if isinstance(block, str):
                blocks.append(mask_pii(block))
            elif isinstance(block.get("text"), str):
                blocks.append({**block, "text": mask_pii(block["text"])})
            else:
                blocks.append(block)
        return blocks, blocks != content


class ReplyingModelCallLimit(ModelCallLimitMiddleware):
    """At most 8 model calls for one customer message, then the limit reply (G9)."""

    def __init__(self) -> None:
        # G9: per run, so the count starts again after a staff decision.
        super().__init__(run_limit=MODEL_CALLS_PER_MESSAGE, exit_behavior="end")

    @hook_config(can_jump_to=["end"])
    def before_model(self, state: AgentState, runtime: Runtime) -> dict[str, Any] | None:
        """Stop the 9th call with our reply (G9)."""
        update = super().before_model(state, runtime)
        if update is not None:
            update["messages"] = [AIMessage(content=LIMIT_REPLY)]  # G9
        return update


class ReplyingToolCallLimit(ToolCallLimitMiddleware):
    """At most 2 issue_refund calls in one chat, then the limit reply (G9)."""

    def __init__(self) -> None:
        # G9: "end" cancels every waiting call, so staff are never asked about them.
        super().__init__(
            tool_name="issue_refund", thread_limit=REFUNDS_PER_CHAT, exit_behavior="end"
        )

    @hook_config(can_jump_to=["end"])
    def after_model(self, state: AgentState, runtime: Runtime) -> dict[str, Any] | None:
        """Stop a 3rd refund with our reply (G9)."""
        update = super().after_model(state, runtime)
        if update is not None and update.get("jump_to") == "end":
            # G9: the built-in adds its own reply last; only that one is swapped.
            update["messages"][-1] = AIMessage(content=LIMIT_REPLY)
        return update


class RefundRequestLimit(ToolCallLimitMiddleware):
    """At most 2 request_refund calls in one customer chat, paid or not (G17)."""

    def __init__(self) -> None:
        # G17: "continue", so only the extra call is stopped and the assistant can still answer.
        super().__init__(
            tool_name="request_refund", thread_limit=REFUNDS_PER_CHAT, exit_behavior="continue"
        )

    def after_model(self, state: AgentState, runtime: Runtime) -> dict[str, Any] | None:
        """Stop a 3rd request and tell the AI what to say (G17)."""
        update = super().after_model(state, runtime)
        if update is not None and "messages" in update:
            told = json.dumps({"result": "refused", "message": REFUND_LIMIT_MESSAGE})
            update["messages"] = [
                message.model_copy(update={"content": told}) for message in update["messages"]
            ]
        return update
