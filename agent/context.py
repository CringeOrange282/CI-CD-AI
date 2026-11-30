"""Сбор контекста без обращений к внешним сервисам."""
from contracts.agent import AgentContext, AgentRequest
from contracts.data import DatasetMetadata
from contracts.memory import ChatState


def build_context(request: AgentRequest, dataset: DatasetMetadata,
                  state: ChatState) -> AgentContext:
    # Полная история остаётся в Memory; модель получает ограниченную копию.
    recent = state.model_copy(deep=True)
    recent.messages = [m.model_copy(update={"content": m.content[:4000]})
                       for m in recent.messages[-12:]]
    return AgentContext(message=request.message, dataset=dataset, state=recent)
