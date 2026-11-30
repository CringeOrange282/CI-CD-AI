from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from .data import QueryResult


class SqlArgs(BaseModel):
    model_config = ConfigDict(extra='forbid')
    sql: str = Field(min_length=1)


class ToolCall(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: Literal['execute_sql']
    arguments: SqlArgs


class ToolResult(BaseModel):
    status: Literal['success', 'rejected', 'error']
    data: QueryResult | None = None
    error: str | None = None
    retryable: bool = False

    @model_validator(mode='after')
    def check_status(self):
        if self.status == 'success':
            if self.data is None or self.error or self.retryable:
                raise ValueError('Success requires data and no error')
        elif self.data is not None or not self.error:
            raise ValueError('Failure requires an error and no data')
        if self.status == 'rejected' and self.retryable:
            raise ValueError('Policy violations cannot be retried')
        return self
