import pandas as pd
import plotly.express as px
import streamlit as st
from plotly.graph_objects import Figure

from agent import Agent
from agent.contracts import AgentResult


class AgentUI:
    """Отображает историю диалога из харнеса."""

    def __init__(
        self,
        harness: Agent,
        title: str = "🤖 Дата-агент для анализа банковских данных",
    ):
        self.harness = harness
        self.title = title

    def run(self) -> None:
        """Главная точка входа. Вызывается из main.py."""
        st.set_page_config(page_title="Data Agent MVP", layout="wide")
        st.title(self.title)

        self._render_history()
        self._handle_user_input()

    def _render_history(self) -> None:
        for index, turn in enumerate(self.harness.history):
            with st.chat_message("user"):
                st.markdown(turn.question)
            with st.chat_message("assistant"):
                self._render_result(turn.result, index)

    def _render_result(self, result: AgentResult, index: int) -> None:
        if result.status == "error":
            st.error(result.text)
        else:
            st.markdown(result.text)

        if result.table is not None:
            df = pd.DataFrame(result.table.rows, columns=result.table.columns)
            st.dataframe(df, width="stretch")
            if result.table.truncated:
                st.caption(f"Показаны первые {len(df)} строк.")
            figure = self._auto_figure(df)
            if figure is not None:
                st.plotly_chart(figure, width="stretch", key=f"message-chart-{index}")

        if result.trace:
            with st.expander("🔍 Трассировка"):
                for entry in result.trace:
                    st.write(f"{entry.call.name} · {entry.duration_ms:.1f} мс")
                    sql = entry.call.arguments.get("sql")
                    if isinstance(sql, str):
                        st.code(sql, language="sql")
                    if entry.error is not None:
                        st.caption(entry.error.message)

    def _handle_user_input(self) -> None:
        question = st.chat_input("Задайте вопрос по данным...")
        if not question:
            return

        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"):
            with st.spinner("Думаю..."):
                result = self.harness.run(question)
            self._render_result(result, len(self.harness.history) - 1)

    @staticmethod
    def _auto_figure(df: pd.DataFrame) -> Figure | None:
        """Автоматически выбирает тип графика по структуре DataFrame."""
        if len(df) < 2 or len(df.columns) < 2:
            return None

        numeric_cols = df.select_dtypes(include="number").columns.tolist()
        if not numeric_cols:
            return None

        x_col = df.columns[0]
        y_col = numeric_cols[0]

        # Если первая колонка похожа на дату — линейный график
        if "date" in x_col.lower() or "period" in x_col.lower():
            return px.line(df, x=x_col, y=y_col, title=f"{y_col} по {x_col}")

        # Иначе — столбчатая диаграмма
        return px.bar(df, x=x_col, y=y_col, title=f"{y_col} по {x_col}")
