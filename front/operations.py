from pathlib import Path

import pandas as pd
import streamlit as st

from agent.contracts import ConversationTurn
from agent.workspace import Workspace
from data_module.catalog import Dataset, import_xlsx, inspect_dataset, save_card
from data_module.dictionary import load_dictionary


def render_data(dataset: Dataset, workspace: Workspace) -> None:
    st.header("Данные")
    st.caption(f"Активный источник · {dataset.source}")
    with st.form("upload-data"):
        upload = st.file_uploader("Загрузить учебный XLSX", type=["xlsx"])
        synthetic = st.checkbox("Файл содержит синтетические данные")
        submitted = st.form_submit_button("Подключить источник")
    if submitted:
        if upload is None or not synthetic:
            st.warning("Выбери XLSX и подтверди, что данные синтетические.")
        else:
            try:
                workspace.select_dataset(import_xlsx(workspace.directory, upload.name, upload.getvalue()))
            except ValueError as error:
                st.error(f"Проверь заголовки и содержимое XLSX. {error}")
            except Exception:
                st.error("Не удалось прочитать XLSX. Можешь загрузить корректную книгу с данными?")
            else:
                st.rerun()
    if dataset.id != "bank" and st.button("Вернуть учебную БД"):
        workspace.select_dataset(None)
        st.rerun()

    try:
        profile = inspect_dataset(dataset.db_path, bank_schema=dataset.bank_schema)
    except Exception:
        st.error("Источник недоступен. Можешь выбрать учебную БД или загрузить XLSX заново?")
    else:
        counts = st.columns(4)
        counts[0].metric("Строки", profile["total_rows"])
        counts[1].metric("Столбцы", profile["total_columns"])
        counts[2].metric("Пропуски", sum(info["null_count"] for info in profile["columns"].values()))
        counts[3].metric("Дубликаты", profile["duplicate_rows"])
        st.dataframe([{"Поле": name, "Тип": info["dtype"], "Пропуски": info["null_count"],
                       "Уникальные": info["unique_count"]} for name, info in profile["columns"].items()], width="stretch")
        for issue in profile["issues"]:
            st.error(issue)
        for warning in profile["warnings"]:
            st.warning(warning)
        if profile["valid"]:
            st.success("Проверка структуры и типов пройдена.")

    _render_card(dataset, workspace)


def _render_card(dataset: Dataset, workspace: Workspace) -> None:
    st.subheader("Карточка данных")
    try:
        card = load_dictionary(dataset.dictionary_path, create_if_missing=False)
        fields = card["columns"]
    except (OSError, ValueError, KeyError):
        st.error("Карточка данных недоступна. Проверь выбранный источник.")
        return

    rows = [{"Поле": name, "Описание": info.get("description") or "", "Единица": info.get("unit") or "",
             "Формула": info.get("formula") or ""} for name, info in fields.items()]
    with st.form(f"card-{dataset.id}"):
        description = st.text_input("Описание набора", value=card.get("description", ""))
        edited = st.data_editor(pd.DataFrame(rows), disabled=["Поле"], hide_index=True, width="stretch")
        save = st.form_submit_button("Сохранить карточку")
    if save:
        card["description"] = description
        for row in edited.fillna("").to_dict("records"):
            fields[row["Поле"]].update(description=row["Описание"], unit=row["Единица"] or None,
                                       formula=row["Формула"] or None)
        path = Path(workspace.directory) / f"{dataset.id}.json"
        try:
            save_card(path, card)
        except (OSError, ValueError):
            st.error("Не удалось сохранить карточку данных.")
        else:
            st.success("Карточка сохранена.")


def render_observability(history: tuple[ConversationTurn, ...]) -> None:
    st.header("Журнал запросов")
    if not history:
        st.info("Отправь вопрос в чат, чтобы увидеть журнал.")
        return

    metrics = [step for turn in history for step in turn.result.model_trace]
    tokens = [step.usage.total_tokens for step in metrics if step.usage.total_tokens is not None]
    stats = st.columns(4)
    stats[0].metric("Запросы", len(history))
    stats[1].metric("Обращения к модели", len(metrics))
    stats[2].metric("Токены по данным Gemini", sum(tokens) if tokens else "—")
    stats[3].metric("Ошибки", sum(turn.result.error is not None for turn in history))
    rows = []
    for turn in reversed(history):
        result = turn.result
        rows.append({
            "ID": result.request_id, "Статус": result.status, "Всего, мс": round(result.duration_ms),
            "LLM, мс": round(sum(step.duration_ms for step in result.model_trace)),
            "Вызовы LLM": len(result.model_trace), "Инструменты": len(result.trace),
            "Ошибка": result.error.code if result.error else "",
        })
    st.dataframe(rows, width="stretch")
    selected = st.selectbox("Показать измерения", range(len(history)), index=len(history) - 1,
                            format_func=lambda index: history[index].result.request_id)
    result = history[selected].result
    if result.model_trace:
        st.dataframe([{"Шаг": index, "LLM, мс": round(step.duration_ms), "Вход": step.usage.input_tokens,
                       "Выход": step.usage.output_tokens, "Всего токенов": step.usage.total_tokens,
                       "Ошибка": step.error} for index, step in enumerate(result.model_trace, 1)], width="stretch")
    if result.trace:
        st.dataframe([{"Инструмент": step.call.name, "Время, мс": round(step.duration_ms),
                       "Строки": step.rows, "Ошибка": step.error.code if step.error else ""}
                      for step in result.trace], width="stretch")
