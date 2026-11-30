from typing import Literal
from pydantic import BaseModel, Field, ConfigDict, model_validator
from .data import DatasetMetadata
from .memory import ChatState, AnalysisState
from .tools import ToolCall
from .reporting import Report, ReportSpec


class AgentRequest(BaseModel):
    # user_id must originate from the trusted application session.
    user_id: str = Field(min_length=1)
    chat_id: str = Field(min_length=1)
    dataset_id: str = Field(min_length=1)
    message: str = Field(min_length=1)


class AgentContext(BaseModel):
    message: str
    dataset: DatasetMetadata
    state: ChatState
    errors: list[str] = Field(default_factory=list)


class AgentPlan(BaseModel):
    model_config = ConfigDict(extra='forbid')
    action: Literal['execute', 'clarify', 'reject']
    steps: list[str] = Field(default_factory=list)
    tool_call: ToolCall | None = None
    report_spec: ReportSpec | None = None
    analysis: AnalysisState | None = None
    message: str | None = None

    @model_validator(mode='after')
    def check_action(self):
        if self.action == 'execute':
            if self.tool_call is None or self.report_spec is None:
                raise ValueError('Execute requires tool_call and report_spec')
        elif self.tool_call is not None or self.report_spec is not None or self.analysis is not None or not self.message:
            raise ValueError('Clarify/reject requires a message and no execution payload')
        return self


class LLMResult(BaseModel):
    plan: AgentPlan
    duration_ms: float = Field(ge=0)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)


class AgentResponse(BaseModel):
    status: Literal['success', 'clarification', 'rejected', 'error']
    message: str
    trace_id: str
    report: Report | None = None
    sql: str | None = None

    @model_validator(mode='after')
    def check_report(self):
        if (self.status == 'success') != (self.report is not None):
            raise ValueError('Only success carries a report')
        return self
