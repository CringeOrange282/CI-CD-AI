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
    purpose: str = ""


@dataclass(frozen=True)
class ReportSpec:
    title: str = ""
    period: str = ""
    filters: str = ""
    unit: str = ""
    formula: str = ""
    chart: Literal["auto", "bar", "line", "scatter", "table"] = "auto"
    x: str = ""
    y: str = ""


@dataclass(frozen=True)
class FinalAnswer:
    text: str
    report: ReportSpec | None = None


@dataclass(frozen=True)
class Clarification:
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
    rows: int | None = None


@dataclass(frozen=True)
class ModelUsage:
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None


ModelAction = ToolCall | FinalAnswer | Clarification


@dataclass(frozen=True)
class ModelReply:
    action: ModelAction
    usage: ModelUsage


@dataclass(frozen=True)
class ModelTrace:
    duration_ms: float
    usage: ModelUsage = ModelUsage()
    error: str | None = None


@dataclass(frozen=True)
class AgentResult:
    status: Literal["ok", "error", "clarification"]
    text: str
    table: QueryResult | None
    trace: tuple[ToolTrace, ...]
    error: ToolError | None = None
    report: ReportSpec | None = None
    model_trace: tuple[ModelTrace, ...] = ()
    duration_ms: float = 0.0
    request_id: str = ""
    source: str = ""
    dataset_id: str = ""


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
    ) -> ModelAction | ModelReply: ...
