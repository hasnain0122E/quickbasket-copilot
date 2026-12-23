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
from math import sqrt
from types import SimpleNamespace
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.embeddings import DeterministicFakeEmbedding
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


# Phase 2: fake embeddings and Pinecone in memory (specs/phase2/00-setup P4)


def fake_embeddings() -> DeterministicFakeEmbedding:
    """Return embeddings that give the same 64 numbers for the same text (P4)."""
    return DeterministicFakeEmbedding(size=64)


def _cosine(first: Sequence[float], second: Sequence[float]) -> float:
    """Return the cosine similarity of two vectors, like Pinecone's cosine metric."""
    dot = sum(a * b for a, b in zip(first, second, strict=True))
    return dot / (sqrt(sum(a * a for a in first)) * sqrt(sum(b * b for b in second)))


class FakePineconeIndex:
    """One index in memory. It has the parts that PineconeVectorStore and our code use."""

    def __init__(self, name: str, dimension: int) -> None:
        self.config = SimpleNamespace(host=f"memory://{name}", api_key="not-a-real-key")
        self.dimension = dimension
        self._rows: dict[str, dict[str, tuple[list[float], dict[str, Any]]]] = {}

    def upsert(
        self,
        vectors: Sequence[tuple[str, list[float], dict[str, Any]]],
        namespace: str | None = None,
        async_req: bool = False,
        **kwargs: Any,
    ) -> Any:
        """Store the vectors. A known ID is replaced, as in Pinecone."""
        rows = self._rows.setdefault(namespace or "", {})
        for row_id, vector, metadata in vectors:
            if len(vector) != self.dimension:
                raise ValueError(f"Vector has {len(vector)} numbers, not {self.dimension}.")
            rows[row_id] = (list(vector), dict(metadata))
        answer = SimpleNamespace(upserted_count=len(vectors))
        return SimpleNamespace(get=lambda: answer) if async_req else answer

    def query(
        self,
        vector: Sequence[float],
        top_k: int,
        namespace: str | None = None,
        include_metadata: bool = False,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Return the top_k nearest vectors, best first."""
        if kwargs.get("filter"):
            raise NotImplementedError("The fake Pinecone has no filters.")
        matches = [
            {
                "id": row_id,
                "score": _cosine(vector, stored),
                "metadata": dict(metadata) if include_metadata else {},
            }
            for row_id, (stored, metadata) in self._rows.get(namespace or "", {}).items()
        ]
        matches.sort(key=lambda match: match["score"], reverse=True)
        return {"matches": matches[:top_k]}

    def describe_index_stats(self) -> dict[str, Any]:
        """Return the size of the index."""
        total = sum(len(rows) for rows in self._rows.values())
        return {"dimension": self.dimension, "total_vector_count": total}


class FakePinecone:
    """A Pinecone client in memory. It never uses the network."""

    def __init__(self) -> None:
        self._indexes: dict[str, FakePineconeIndex] = {}

    def has_index(self, name: str) -> bool:
        """Say if the index exists."""
        return name in self._indexes

    def list_indexes(self) -> list[dict[str, Any]]:
        """Return the name and size of every index."""
        return [{"name": n, "dimension": i.dimension} for n, i in self._indexes.items()]

    def create_index(
        self, name: str, spec: Any, dimension: int, metric: str = "cosine", **kwargs: Any
    ) -> None:
        """Make an empty index. A name that exists is an error, as in Pinecone."""
        if name in self._indexes:
            raise ValueError(f"Index {name} already exists.")
        if metric != "cosine":
            raise NotImplementedError("The fake Pinecone only has the cosine metric.")
        self._indexes[name] = FakePineconeIndex(name, dimension)

    def delete_index(self, name: str, **kwargs: Any) -> None:
        """Delete the index and everything in it."""
        self._existing(name)
        del self._indexes[name]

    def Index(self, name: str = "", **kwargs: Any) -> FakePineconeIndex:  # noqa: N802
        """Return an index that exists (Pinecone's own method name)."""
        return self._existing(name)

    def _existing(self, name: str) -> FakePineconeIndex:
        if name not in self._indexes:
            raise KeyError(f"Index {name} does not exist.")
        return self._indexes[name]


def memory_pinecone() -> FakePinecone:
    """Return a new, empty Pinecone in memory (P4)."""
    return FakePinecone()
