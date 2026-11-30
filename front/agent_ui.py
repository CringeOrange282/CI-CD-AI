import sqlite3

import streamlit as st

from agent import Agent
from agent.contracts import AgentResult, ConversationTurn
from agent.workspace import Workspace
from data_module.catalog import Dataset

from .dashboard import render_dashboard, render_report
from .operations import render_data, render_observability
from .reporting import make_report


class AgentUI:
    """Отображает историю диалога из харнеса."""

    def __init__(
        self,
        harness: Agent | None,
        workspace: Workspace,
        dataset: Dataset,
        history: tuple[ConversationTurn, ...],
        model_error: str,
    ):
        self.harness = harness
        self.workspace = workspace
        self.dataset = dataset
        self.history = history
        self.model_error = model_error

    def run(self) -> None:
        """Главная точка входа. Вызывается из main.py."""
        st.title("Дата-агент")
        if st.sidebar.button("Новый чат"):
            del st.query_params["chat"]
            st.rerun()
        section = st.sidebar.radio("Раздел", ("Чат", "Дашборд", "Данные", "Журнал"))
        st.sidebar.caption(self.dataset.source)
        if section == "Дашборд":
            render_dashboard(self.dataset, self.workspace, self.history)
        elif section == "Данные":
            render_data(self.dataset, self.workspace)
        elif section == "Журнал":
            render_observability(self.history)
        else:
            self._render_history()
            self._handle_user_input()

    def _render_history(self) -> None:
        for turn in self.history:
            with st.chat_message("user"):
                st.markdown(turn.question)
            with st.chat_message("assistant"):
                self._render_result(turn.result, turn.question)

    def _render_result(self, result: AgentResult, question: str) -> None:
        if result.status == "error":
            st.error(result.text)
        else:
            st.markdown(result.text)

        if result.table is not None:
            report = make_report(result.table, result.report, title=question, source=result.source)
            render_report(report, key=f"message-chart-{result.request_id}")
            if st.button("Закрепить на дашборде", key=f"pin-{result.request_id}"):
                self.workspace.pin(result.request_id)
                st.success("Отчёт закреплён.")

        if result.trace or result.model_trace:
            with st.expander("План и трассировка"):
                model_ms = sum(step.duration_ms for step in result.model_trace)
                st.caption(f"Запрос {result.request_id} · {result.duration_ms:.0f} мс · LLM {model_ms:.0f} мс")
                for entry in result.trace:
                    st.write(f"{entry.call.name} · {entry.duration_ms:.1f} мс")
                    if entry.call.purpose:
                        st.caption(entry.call.purpose)
                    sql = entry.call.arguments.get("sql") if isinstance(entry.call.arguments, dict) else None
                    if isinstance(sql, str):
                        st.code(sql, language="sql")
                    if entry.rows is not None:
                        st.caption(f"Строк результата · {entry.rows}")
                    if entry.error is not None:
                        st.caption(entry.error.message)

    def _handle_user_input(self) -> None:
        if self.harness is None:
            st.info(self.model_error)
            return
        question = st.chat_input("Задайте вопрос по данным...")
        if not question:
            return

        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"):
            with st.spinner("Думаю..."):
                result = self.harness.run(question)
            try:
                self.workspace.append(self.harness.history[-1])
            except (OSError, sqlite3.Error):
                st.warning("Ответ рассчитан. Сохранить его в историю чата не удалось.")
            self._render_result(result, question)
