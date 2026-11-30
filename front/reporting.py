from dataclasses import dataclass
from io import BytesIO

import pandas as pd
import plotly.express as px
from openpyxl.chart import BarChart, LineChart, Reference, ScatterChart, Series
from plotly.graph_objects import Figure

from agent.contracts import ReportSpec
from data_module.query import QueryResult


@dataclass(frozen=True)
class Report:
    table: pd.DataFrame
    title: str
    details: dict[str, str]
    chart: str
    x: str | None
    y: str | None
    unit: str

    def figure(self) -> Figure | None:
        if self.chart == "table" or self.x is None or self.y is None:
            return None
        labels = {self.y: f"{self.y} ({self.unit})"} if self.unit else {}
        renderer = {"line": px.line, "bar": px.bar, "scatter": px.scatter}[self.chart]
        return renderer(self.table, x=self.x, y=self.y, title=self.title, labels=labels)


def make_report(table: QueryResult, spec: ReportSpec | None, *, title: str, source: str = "") -> Report:
    spec = spec or ReportSpec()
    columns = []
    for name in table.columns:
        candidate = name
        suffix = 2
        while candidate in columns:
            candidate = f"{name} ({suffix})"
            suffix += 1
        columns.append(candidate)
    frame = pd.DataFrame(table.rows, columns=columns)
    details = {
        "Источник": source, "Период": spec.period, "Фильтры": spec.filters,
        "Единица": spec.unit, "Формула": spec.formula,
        "Результат": f"Первые {len(frame)} строк" if table.truncated else f"Строк: {len(frame)}",
    }
    if len(frame) < 2 or len(columns) < 2 or spec.chart == "table":
        return Report(frame, spec.title or title, details, "table", None, None, spec.unit)

    x = spec.x if spec.x in frame else columns[0]
    numeric = [name for name in frame.select_dtypes(include="number").columns if name != x]
    y = spec.y if spec.y in numeric else (numeric[0] if numeric else None)
    if y is None:
        return Report(frame, spec.title or title, details, "table", None, None, spec.unit)
    is_time = any(token in x.casefold() for token in ("date", "period", "month", "дата", "период", "месяц"))
    kind = spec.chart if spec.chart in {"bar", "line", "scatter"} else ("line" if is_time else "bar")
    return Report(frame, spec.title or title, details, kind, x, y, spec.unit)


def _spreadsheet_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _spreadsheet_table(frame: pd.DataFrame) -> pd.DataFrame:
    safe = frame.map(_spreadsheet_cell)
    safe.columns = [_spreadsheet_cell(column) for column in frame.columns]
    return safe


def export_csv(report: Report) -> bytes:
    return _spreadsheet_table(report.table).to_csv(index=False).encode("utf-8-sig")


def export_xlsx(report: Report) -> bytes:
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        _spreadsheet_table(report.table).to_excel(writer, sheet_name="Данные", index=False)
        metadata = pd.DataFrame({"Параметр": list(report.details), "Значение": list(report.details.values())})
        _spreadsheet_table(metadata).to_excel(writer, sheet_name="Описание", index=False)
        if report.chart != "table" and report.x is not None and report.y is not None:
            sheet = writer.sheets["Данные"]
            x_column = report.table.columns.get_loc(report.x) + 1
            y_column = report.table.columns.get_loc(report.y) + 1
            x = Reference(sheet, min_col=x_column, min_row=2, max_row=len(report.table) + 1)
            y = Reference(sheet, min_col=y_column, min_row=2, max_row=len(report.table) + 1)
            if report.chart == "scatter" and pd.api.types.is_numeric_dtype(report.table[report.x]):
                chart = ScatterChart()
                chart.series.append(Series(y, x, title=report.y))
            else:
                chart = LineChart() if report.chart == "line" else BarChart()
                chart.add_data(y)
                chart.set_categories(x)
            chart.title = report.title
            chart.x_axis.title = report.x
            chart.y_axis.title = report.unit or report.y
            chart.legend = None
            sheet.add_chart(chart, sheet.cell(row=2, column=len(report.table.columns) + 2).coordinate)
    return output.getvalue()


def export_pdf(report: Report) -> bytes:
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.figure import Figure as PdfFigure

    output = BytesIO()
    with PdfPages(output) as pages:
        if report.chart != "table" and report.x is not None and report.y is not None:
            chart = PdfFigure(figsize=(11.7, 8.3), layout="constrained")
            axes = chart.subplots()
            x, y = report.table[report.x], report.table[report.y]
            getattr(axes, {"line": "plot", "bar": "bar", "scatter": "scatter"}[report.chart])(x, y)
            axes.set(title=report.title, xlabel=report.x, ylabel=report.unit or report.y)
            axes.tick_params(axis="x", labelrotation=35)
            pages.savefig(chart)

        for col in range(0, max(len(report.table.columns), 1), 7):
            for row in range(0, max(len(report.table), 1), 20):
                figure = PdfFigure(figsize=(11.7, 8.3))
                figure.text(0.05, 0.94, report.title, fontsize=15)
                details = [f"{label} — {value}" for label, value in report.details.items() if value]
                for offset, detail in enumerate(details):
                    figure.text(0.05, 0.90 - 0.025 * offset, detail, fontsize=9, wrap=True)
                axes = figure.add_axes((0.05, 0.06, 0.90, 0.64))
                axes.axis("off")
                page = report.table.iloc[row:row + 20, col:col + 7]
                if not page.empty:
                    axes.table(cellText=page.fillna("").values, colLabels=page.columns, loc="upper center")
                else:
                    axes.text(0.01, 0.98, "Запрос вернул пустую таблицу.", va="top")
                pages.savefig(figure)
    return output.getvalue()
