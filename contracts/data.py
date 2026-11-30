from pydantic import BaseModel, Field, model_validator

# Dates are normalized to ISO strings by the data module.
Cell = str | int | float | bool | None


class ColumnMetadata(BaseModel):
    name: str
    data_type: str
    description: str = ''
    unit: str | None = None


class Metric(BaseModel):
    name: str
    formula: str
    unit: str
    description: str = ''


class TableMetadata(BaseModel):
    name: str
    row_count: int = Field(ge=0)
    columns: list[ColumnMetadata]
    null_counts: dict[str, int] = Field(default_factory=dict)
    duplicate_count: int = Field(default=0, ge=0)


class DatasetMetadata(BaseModel):
    dataset_id: str
    source: str
    tables: list[TableMetadata]
    metrics: list[Metric] = Field(default_factory=list)
    critical_errors: list[str] = Field(default_factory=list)


class QueryResult(BaseModel):
    columns: list[str]
    rows: list[list[Cell]]
    row_count: int = Field(ge=0)

    @model_validator(mode='after')
    def check_shape(self):
        if self.row_count != len(self.rows) or any(len(r) != len(self.columns) for r in self.rows):
            raise ValueError('Invalid result shape')
        return self
