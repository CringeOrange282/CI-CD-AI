import streamlit as st
import pandas as pd
import plotly.express as px
import time
import sqlite3
from typing import Optional, Dict, Any, List


class AgentUI:
    """
    Класс интерфейса дата-агента.

    Принимает зависимости через конструктор (DI), чтобы можно было
    подменить харнесс на заглушку для тестирования.

    Использование:
        ui = AgentUI(harness=real_harness)
        ui.run()
    """

    def __init__(
        self,
        harness=None,
        db_path: str = "bank_data.db",
        title: str = "🤖 Дата-агент для анализа банковских данных",
    ):
        self.harness = harness
        self.db_path = db_path
        self.title = title

    # =====================================================
    # Публичный API
    # =====================================================

    def run(self) -> None:
        """Главная точка входа. Вызывается из main.py."""
        st.set_page_config(page_title="Data Agent MVP", layout="wide")
        st.title(self.title)

        self._init_session_state()
        self._render_history()
        self._handle_user_input()

    # =====================================================
    # Приватные методы
    # =====================================================

    def _init_session_state(self) -> None:
        """Инициализация состояния сессии."""
        if "messages" not in st.session_state:
            st.session_state.messages = []

    def _render_history(self) -> None:
        """Отрисовка истории чата."""
        for msg in st.session_state.messages:
            self._render_message(msg)

    def _render_message(self, msg: Dict[str, Any]) -> None:
        """Рендер одного сообщения со всеми вложениями."""
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

            if msg.get("df") is not None:
                st.dataframe(msg["df"], use_container_width=True)

            if msg.get("fig") is not None:
                st.plotly_chart(msg["fig"], use_container_width=True)

            if "trace" in msg:
                with st.expander("🔍 Трассировка"):
                    trace = msg["trace"]
                    st.code(trace.get("sql", ""), language="sql")
                    st.write(f"⏱ Время SQL: {trace.get('time_ms', '—')} мс")
                    st.write(f"📊 Строк: {trace.get('rows', '—')}")
                    if "llm_time_ms" in trace:
                        st.write(f"🧠 Время LLM: {trace['llm_time_ms']} мс")

    def _handle_user_input(self) -> None:
        """Обработка ввода пользователя."""
        user_input = st.chat_input("Задайте вопрос по данным...")
        if not user_input:
            return

        # Добавляем сообщение пользователя
        st.session_state.messages.append({"role": "user", "content": user_input})
        with st.chat_message("user"):
            st.markdown(user_input)

        # Обрабатываем запрос
        with st.chat_message("assistant"):
            with st.spinner("Думаю..."):
                result = self._process_query(user_input)

            self._render_message(result)
            st.session_state.messages.append(result)

    def _process_query(self, user_input: str) -> Dict[str, Any]:
        """
        Обрабатывает запрос: вызывает харнесс или заглушку.
        Возвращает готовый словарь сообщения.
        """
        if self.harness is not None:
            return self.harness.run(user_input, st.session_state.messages)

        # Заглушка, пока харнесс не готов
        return self._stub_process(user_input)

    # =====================================================
    # Заглушка (удалить, когда харнесс будет готов)
    # =====================================================

    def _stub_process(self, user_input: str) -> Dict[str, Any]:
        """Демонстрационный режим без харнесса."""
        from data_module.generate_data import load_etalon_sql
        from data_module.sql_validator import validate_sql

        etalon = load_etalon_sql()
        sql = etalon["correct"][0]["sql"]

        ok, error = validate_sql(sql)
        if not ok:
            return {"role": "assistant", "content": f"❌ Отказ: {error}"}

        t0 = time.time()
        conn = sqlite3.connect(self.db_path)
        df = pd.read_sql_query(sql, conn)
        conn.close()
        t_ms = int((time.time() - t0) * 1000)

        fig = self._auto_figure(df)
        response = f"✅ Запрос выполнен.\n\n```sql\n{sql}\n```"

        return {
            "role": "assistant",
            "content": response,
            "df": df,
            "fig": fig,
            "trace": {"sql": sql, "time_ms": t_ms, "rows": len(df)},
        }

    # =====================================================
    # Утилиты
    # =====================================================

    @staticmethod
    def _auto_figure(df: pd.DataFrame) -> Optional[px.line]:
        """Автоматически выбирает тип графика по структуре DataFrame."""
        if df is None or len(df) < 2 or len(df.columns) < 2:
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
