from typing import Literal, Any
from pydantic import BaseModel, Field
from .data import QueryResult


class ChartSpec(BaseModel):
    kind: Literal['line', 'bar', 'pie']
    x: str
    y: str


class ReportSpec(BaseModel):
    title: str
    period: str | None = None
    filters: list[str] = Field(default_factory=list)
    units: dict[str, str] = Field(default_factory=dict)
    chart: ChartSpec | None = None


class Report(BaseModel):
    report_id: str
    spec: ReportSpec
    table: QueryResult
    # Plotly figure as JSON-compatible dict, not an executable object.
    chart: dict[str, Any] | None = None
    summary: str
    dashboard_url: str | None = None
