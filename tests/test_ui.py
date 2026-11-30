import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from streamlit.testing.v1 import AppTest

from agent.contracts import FinalAnswer, ModelAdapter, ToolCall
from agent.gemini import GeminiAdapter


APP_PATH = str(Path(__file__).resolve().parents[1] / "main.py")


class AgentUITests(unittest.TestCase):
    def test_harness_history_survives_reruns_and_is_isolated_by_session(self):
        first_question = "Сколько позиций по валютам?"
        follow_up = "А только в рублях?"
        model = Mock(spec=ModelAdapter)
        model.respond.side_effect = [
            ToolCall("query_data", {
                "sql": "SELECT currency, COUNT(*) AS count FROM loans GROUP BY currency ORDER BY currency",
            }),
            FinalAnswer("EUR — 153, RUB — 167, USD — 180."),
            ToolCall("query_data", {"sql": "SELECT COUNT(*) AS count FROM loans WHERE currency = 'RUB'"}),
            FinalAnswer("167 рублёвых позиций."),
        ]

        with TemporaryDirectory() as directory, patch.dict(os.environ, {"AGENT_RUNTIME_DIR": directory}), \
             patch.object(GeminiAdapter, "from_env", return_value=model) as create_model:
            app = AppTest.from_file(APP_PATH).run(timeout=20)
            for question in (first_question, follow_up):
                app.chat_input[0].set_value(question).run(timeout=20)
                self.assertFalse(app.exception)
            app.run(timeout=20)
            create_model.assert_called_once()
            other_app = AppTest.from_file(APP_PATH).run(timeout=20)
            restored = AppTest.from_file(APP_PATH)
            restored.query_params.update(app.query_params)
            restored.run(timeout=20)
            self.assertFalse(restored.exception)
            self.assertEqual(len(restored.chat_message), 4)

            pin = next(button for button in app.button if button.label == "Закрепить на дашборде")
            pin.click().run(timeout=20)
            app.sidebar.radio[0].set_value("Дашборд").run(timeout=20)
            self.assertFalse(app.exception)
            self.assertEqual(len(app.get("plotly_chart")), 4)
            app.selectbox[0].set_value("Q1").run(timeout=20)
            self.assertFalse(app.exception)
            self.assertEqual(app.metric[0].value, "112")
            app.sidebar.radio[0].set_value("Журнал").run(timeout=20)
            self.assertFalse(app.exception)
            self.assertEqual(app.metric[0].value, "2")
            app.sidebar.radio[0].set_value("Данные").run(timeout=20)
            self.assertFalse(app.exception)
            self.assertEqual(app.metric[0].value, "500")
            app.sidebar.radio[0].set_value("Чат").run(timeout=20)

        self.assertFalse(app.exception)
        self.assertEqual(len(app.chat_message), 4)
        self.assertEqual(app.dataframe[1].value.values.tolist(), [[167]])
        self.assertEqual(len(app.get("plotly_chart")), 1)
        self.assertEqual(len(app.expander), 2)
        self.assertEqual(model.respond.call_count, 4)
        self.assertEqual(model.respond.call_args_list[2].kwargs["conversation"][0].question, first_question)
        self.assertEqual([turn.question for turn in app.session_state["agent"].history], [first_question, follow_up])
        self.assertFalse(other_app.exception)
        self.assertEqual(other_app.session_state["agent"].history, ())
        self.assertEqual(len(other_app.chat_message), 0)
