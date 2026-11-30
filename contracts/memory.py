from typing import Literal
from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal['user', 'assistant']
    content: str


class AnalysisState(BaseModel):
    metric: str | None = None
    period: str | None = None
    filters: list[str] = Field(default_factory=list)
    group_by: list[str] = Field(default_factory=list)
    sql: str | None = None


class ChatState(BaseModel):
    messages: list[ChatMessage] = Field(default_factory=list)
    # State is specific to the selected dataset, not shared across datasets.
    previous_analysis: AnalysisState | None = None
    pending_question: str | None = None
