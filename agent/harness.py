from collections.abc import Sequence
from threading import Lock
from time import perf_counter

from data_module.query import QueryResult

from .contracts import (
    AgentResult,
    ConversationTurn,
    FinalAnswer,
    ModelAdapter,
    ModelError,
    Tool,
    ToolCall,
    ToolError,
    ToolMessage,
    ToolOutput,
    ToolTrace,
)


class Agent:
    def __init__(self, model: ModelAdapter, tools: Sequence[Tool], max_steps: int = 4):
        if max_steps < 1:
            raise ValueError("max_steps должен быть положительным")
        self._model = model
        self._tools = {tool.spec.name: tool for tool in tools}
        if len(self._tools) != len(tools):
            raise ValueError("Имена инструментов должны быть уникальными")
        self._specs = tuple(tool.spec for tool in tools)
        self._max_steps = max_steps
        self._history: list[ConversationTurn] = []
        self._run_lock = Lock()

    @property
    def history(self) -> tuple[ConversationTurn, ...]:
        return tuple(self._history)

    def run(self, question: str) -> AgentResult:
        with self._run_lock:
            result = self._run(question, self.history)
            self._history.append(ConversationTurn(question, result))
            return result

    def _run(self, question: str, conversation: tuple[ConversationTurn, ...]) -> AgentResult:
        tool_history: list[ToolMessage] = []
        trace: list[ToolTrace] = []
        table = None
        last_error = None

        for _ in range(self._max_steps):
            try:
                action = self._model.respond(
                    question, tuple(tool_history), self._specs, conversation=conversation
                )
            except ModelError as error:
                return self._failure(ToolError("model_error", str(error)), trace)
            except Exception:
                return self._failure(ToolError("model_error", "Не удалось получить ответ модели."), trace)

            if isinstance(action, FinalAnswer):
                if last_error is not None:
                    return self._failure(last_error, trace)
                return AgentResult("ok", action.text, table, tuple(trace))
            if not isinstance(action, ToolCall):
                return self._failure(ToolError("invalid_action", "Модель вернула неизвестное действие."), trace)

            started = perf_counter()
            output = self._execute(action)
            duration_ms = (perf_counter() - started) * 1000
            last_error = output if isinstance(output, ToolError) else None
            trace.append(ToolTrace(action, duration_ms, last_error))
            tool_history.append(ToolMessage(action, output))
            if isinstance(output, QueryResult):
                table = output

        return self._failure(ToolError("step_limit", "Достигнут лимит шагов агента."), trace)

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
    def _failure(error: ToolError, trace: list[ToolTrace]) -> AgentResult:
        return AgentResult("error", error.message, None, tuple(trace), error)
