from collections.abc import Sequence
from dataclasses import asdict, replace
from threading import Lock
from time import perf_counter
from typing import Literal
from uuid import uuid4

from data_module.query import QueryResult

from .contracts import (
    AgentResult,
    Clarification,
    ConversationTurn,
    FinalAnswer,
    ModelAdapter,
    ModelError,
    ModelReply,
    ModelTrace,
    ModelUsage,
    Tool,
    ToolCall,
    ToolError,
    ToolMessage,
    ToolOutput,
    ToolTrace,
)
from .observability import EventLog


class Agent:
    def __init__(
        self, model: ModelAdapter, tools: Sequence[Tool], max_steps: int = 4, *,
        history: Sequence[ConversationTurn] = (), source: str = "", dataset_id: str = "",
        event_log: EventLog | None = None,
    ):
        if max_steps < 1:
            raise ValueError("max_steps должен быть положительным")
        self._model = model
        self._tools = {tool.spec.name: tool for tool in tools}
        if len(self._tools) != len(tools):
            raise ValueError("Имена инструментов должны быть уникальными")
        self._specs = tuple(tool.spec for tool in tools)
        self._max_steps = max_steps
        self._history = list(history)
        self._source = source
        self._dataset_id = dataset_id
        self._event_log = event_log
        self._run_lock = Lock()

    @property
    def history(self) -> tuple[ConversationTurn, ...]:
        return tuple(self._history)

    def run(self, question: str) -> AgentResult:
        with self._run_lock:
            request_id = uuid4().hex
            started = perf_counter()
            self._event("request_started", request_id, question_chars=len(question))
            conversation = tuple(turn for turn in self._history if turn.result.dataset_id == self._dataset_id)
            result = self._run(question, conversation, request_id)
            result = replace(
                result, request_id=request_id, duration_ms=(perf_counter() - started) * 1000,
                source=self._source, dataset_id=self._dataset_id,
            )
            self._history.append(ConversationTurn(question, result))
            self._event(
                "request_finished", request_id, status=result.status, duration_ms=result.duration_ms,
                model_calls=len(result.model_trace), tool_calls=len(result.trace),
                error=result.error.code if result.error else None,
            )
            return result

    def _run(
        self, question: str, conversation: tuple[ConversationTurn, ...], request_id: str
    ) -> AgentResult:
        tool_history: list[ToolMessage] = []
        trace: list[ToolTrace] = []
        model_trace: list[ModelTrace] = []
        table = None
        last_error = None

        for _ in range(self._max_steps):
            started = perf_counter()
            model_error = None
            usage = ModelUsage()
            try:
                action = self._model.respond(
                    question, tuple(tool_history), self._specs, conversation=conversation
                )
                if isinstance(action, ModelReply):
                    usage = action.usage
                    action = action.action
            except ModelError as error:
                model_error = ToolError("model_error", str(error))
            except Exception:
                model_error = ToolError("model_error", "Не удалось получить ответ модели.")

            if model_error is None and not isinstance(action, (ToolCall, FinalAnswer, Clarification)):
                model_error = ToolError("invalid_action", "Модель вернула неизвестное действие.")
            measurement = ModelTrace((perf_counter() - started) * 1000, usage,
                                     model_error.code if model_error else None)
            model_trace.append(measurement)
            self._event("model_call", request_id, **asdict(measurement))
            if model_error is not None:
                return self._failure(model_error, trace, model_trace)

            if isinstance(action, Clarification):
                return AgentResult("clarification", action.text, None, tuple(trace), model_trace=tuple(model_trace))
            if isinstance(action, FinalAnswer):
                if last_error is not None:
                    return self._failure(last_error, trace, model_trace)
                return AgentResult("ok", action.text, table, tuple(trace), report=action.report,
                                   model_trace=tuple(model_trace))

            started = perf_counter()
            output = self._execute(action)
            duration_ms = (perf_counter() - started) * 1000
            last_error = output if isinstance(output, ToolError) else None
            rows = len(output.rows) if isinstance(output, QueryResult) else None
            trace.append(ToolTrace(action, duration_ms, last_error, rows))
            self._event("tool_call", request_id, tool=action.name if isinstance(action.name, str)
                        and action.name in self._tools else "unknown", duration_ms=duration_ms,
                        rows=rows, error=last_error.code if last_error else None)
            tool_history.append(ToolMessage(action, output))
            if isinstance(output, QueryResult):
                table = output
            if last_error is not None and last_error.code in {"invalid_data", "data_unavailable"}:
                return self._failure(last_error, trace, model_trace, status="clarification")

        return self._failure(ToolError("step_limit", "Достигнут лимит шагов агента."), trace, model_trace)

    def _event(self, event: str, request_id: str, **fields: object) -> None:
        if self._event_log is not None:
            self._event_log.write(event, request_id, **fields)

    def _execute(self, call: ToolCall) -> ToolOutput:
        if not isinstance(call.name, str):
            return ToolError("invalid_action", "Имя инструмента должно быть строкой.")
        tool = self._tools.get(call.name)
        if tool is None:
            return ToolError("unknown_tool", f"Инструмент {call.name!r} недоступен.")
        if (
            not isinstance(call.arguments, dict)
            or call.arguments.keys() != tool.spec.string_arguments.keys()
            or any(not isinstance(value, str) or not value.strip() for value in call.arguments.values())
        ):
            return ToolError("invalid_arguments", f"Некорректные аргументы инструмента {call.name!r}.")
        try:
            return tool.handler(**call.arguments)
        except Exception:
            return ToolError("tool_error", f"Ошибка при вызове инструмента {call.name!r}.")

    @staticmethod
    def _failure(
        error: ToolError, trace: list[ToolTrace], model_trace: list[ModelTrace], *,
        status: Literal["error", "clarification"] = "error",
    ) -> AgentResult:
        return AgentResult(status, error.message, None, tuple(trace), error, model_trace=tuple(model_trace))
