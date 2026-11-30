from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from data_module.query import QueryResult


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    string_arguments: dict[str, str]


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict[str, object]


@dataclass(frozen=True)
class FinalAnswer:
    text: str


@dataclass(frozen=True)
class ToolError:
    code: str
    message: str


ToolOutput = dict[str, object] | QueryResult | ToolError


@dataclass(frozen=True)
class Tool:
    spec: ToolSpec
    handler: Callable[..., ToolOutput]


@dataclass(frozen=True)
class ToolMessage:
    call: ToolCall
    output: ToolOutput


class ModelError(Exception):
    """Ошибка адаптера с сообщением для результата агента."""


@dataclass(frozen=True)
class ToolTrace:
    call: ToolCall
    duration_ms: float
    error: ToolError | None


@dataclass(frozen=True)
class AgentResult:
    status: Literal["ok", "error"]
    text: str
    table: QueryResult | None
    trace: tuple[ToolTrace, ...]
    error: ToolError | None = None


@dataclass(frozen=True)
class ConversationTurn:
    question: str
    result: AgentResult


class ModelAdapter(Protocol):
    def respond(
        self,
        question: str,
        history: Sequence[ToolMessage],
        tools: Sequence[ToolSpec],
        *,
        conversation: Sequence[ConversationTurn] = (),
    ) -> ToolCall | FinalAnswer: ...
