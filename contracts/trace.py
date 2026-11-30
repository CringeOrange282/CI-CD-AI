from datetime import datetime, timezone
from typing import Any, Literal
from pydantic import BaseModel, Field


class TraceEvent(BaseModel):
    trace_id: str
    step: str
    status: Literal['success', 'error', 'rejected', 'info']
    duration_ms: float = Field(default=0, ge=0)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    details: dict[str, Any] = Field(default_factory=dict)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
