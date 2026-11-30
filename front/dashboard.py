import streamlit as st

from agent.contracts import ConversationTurn, ReportSpec
from agent.workspace import Workspace
from data_module.catalog import Dataset, inspect_dataset
from data_module.query import QueryError, run_sql

from .reporting import Report, export_csv, export_pdf, export_xlsx, make_report


def render_dashboard(dataset: Dataset, workspace: Workspace, history: tuple[ConversationTurn, ...]) -> None:
    st.header("Дашборд")
    st.caption(dataset.source)
    reports = []
    try:
        profile = inspect_dataset(dataset.db_path, bank_schema=dataset.bank_schema)
        if not profile["valid"]:
            st.warning("Проверь ошибки на странице «Данные» перед расчётом сводок.")
        elif {"date", "period", "currency", "position_type", "rate"} <= profile["columns"].keys() and dataset.bank_schema:
            reports = _bank_dashboard(dataset)
        else:
            st.metric("Строк в источнике", profile["total_rows"])
            st.info("Построй отчёт в чате и закрепи его, чтобы добавить график этого набора на дашборд.")
    except (OSError, ValueError, QueryError) as error:
        st.warning(f"Сводки недоступны ({type(error).__name__}). Проверь источник на странице «Данные».")

    pinned = workspace.pinned()
    saved = [turn for turn in history if turn.result.table is not None]
    for turn in saved:
        result = turn.result
        report = make_report(result.table, result.report, title=turn.question, source=result.source)
        reports.append(report)
        if result.request_id in pinned:
            with st.expander(report.title, expanded=True):
                render_report(report, key=f"pin-{result.request_id}")

    if reports:
        _render_export(reports)


def render_report(report: Report, *, key: str, show_title: bool = True) -> None:
    if show_title:
        st.markdown(f"**{report.title}**")
    for label, value in report.details.items():
        if value:
            st.caption(f"{label} · {value}")
    st.dataframe(report.table, width="stretch")
    figure = report.figure()
    if figure is not None:
        st.plotly_chart(figure, width="stretch", key=key)


def _bank_dashboard(dataset: Dataset) -> list[Report]:
    periods = run_sql("SELECT DISTINCT period FROM loans WHERE period IS NOT NULL ORDER BY period", dataset.db_path)
    currencies = run_sql("SELECT DISTINCT currency FROM loans WHERE currency IS NOT NULL ORDER BY currency", dataset.db_path)
    first, second = st.columns(2)
    period = first.selectbox("Квартал", [None, *[row[0] for row in periods.rows]], format_func=lambda item: item or "Все")
    currency = second.selectbox("Валюта", [None, *[row[0] for row in currencies.rows]], format_func=lambda item: item or "Все")
    conditions = [(field, value) for field, value in (("period", period), ("currency", currency)) if value is not None]
    where = " WHERE " + " AND ".join(f"{field} = ?" for field, _ in conditions) if conditions else ""
    params = tuple(value for _, value in conditions)
    filters = f"Валюта — {currency or 'все'}"

    totals = run_sql(f"SELECT COUNT(*), ROUND(AVG(rate), 2) FROM loans{where}", dataset.db_path, parameters=params)
    count, rate = totals.rows[0]
    first.metric("Позиций", count)
    second.metric("Средняя ставка", f"{rate:.2f} %" if rate is not None else "—")

    definitions = (
        ("Динамика числа позиций", "substr(date, 1, 7) AS month", "COUNT(*) AS positions", "month",
         "line", "позиций", "COUNT(*)"),
        ("Распределение по валютам", "currency", "COUNT(*) AS positions", "currency",
         "bar", "позиций", "COUNT(*)"),
        ("Средняя ставка по типам позиций", "position_type", "ROUND(AVG(rate), 2) AS avg_rate", "position_type",
         "bar", "% годовых", "AVG(rate)"),
    )
    reports = []
    for index, (title, dimension, metric, group, chart, unit, formula) in enumerate(definitions):
        table = run_sql(f"SELECT {dimension}, {metric} FROM loans{where} GROUP BY {group} ORDER BY {group}",
                        dataset.db_path, parameters=params)
        spec = ReportSpec(title=title, period=period or "Весь набор", filters=filters, unit=unit,
                          formula=formula, chart=chart)
        report = make_report(table, spec, title=title, source=dataset.source)
        reports.append(report)
        with st.expander(title, expanded=True):
            render_report(report, key=f"overview-{index}", show_title=False)
    return reports


def _render_export(reports: list[Report]) -> None:
    st.subheader("Выгрузка отчёта")
    index = st.selectbox("Отчёт", range(len(reports)), format_func=lambda value: reports[value].title)
    kind = st.radio("Формат", ("CSV", "XLSX", "PDF"), horizontal=True)
    with st.form("prepare-report"):
        prepare = st.form_submit_button("Подготовить файл")
    if prepare:
        builders = {
            "CSV": (export_csv, "text/csv"),
            "XLSX": (export_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
            "PDF": (export_pdf, "application/pdf"),
        }
        export, mime = builders[kind]
        try:
            data = export(reports[index])
        except (ValueError, OSError, ImportError) as error:
            st.error(f"Не удалось подготовить файл ({type(error).__name__}).")
        else:
            st.download_button(f"Скачать {kind}", data, file_name=f"report.{kind.lower()}", mime=mime,
                               on_click="ignore")
