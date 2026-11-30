"""Единственная точка диспетчеризации инструментов MVP."""
from pydantic import ValidationError
from contracts.agent import AgentRequest
from contracts.interfaces import SqlTool
from contracts.tools import ToolCall, ToolResult


class ToolRegistry:
    def __init__(self, sql_tool: SqlTool):
        self._tools = {"execute_sql": sql_tool.execute}

    def execute(self, call: ToolCall, request: AgentRequest,
                timeout_s: float) -> ToolResult:
        try:
            # Повторная проверка даже для уже созданного DTO.
            call = ToolCall.model_validate(call.model_dump())
        except (ValidationError, AttributeError):
            return ToolResult(status="rejected", error="Недопустимый вызов инструмента.")
        handler = self._tools.get(call.name)
        if handler is None:
            return ToolResult(status="rejected", error="Инструмент не разрешён.")
        if timeout_s <= 0:
            return ToolResult(status="error", error="Лимит времени исчерпан.")
        # Проверка владельца, AST, read-only и таймаута — внутри SqlTool.
        return handler(call.arguments, request.user_id, request.dataset_id, timeout_s)
