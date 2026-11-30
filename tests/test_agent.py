import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from agent import Agent
from agent.__main__ import QUESTION, DemoModel
from agent.contracts import FinalAnswer, ToolCall, ToolError
from agent.data_tools import build_data_tools
from data_module.query import MAX_ROWS, QueryError, run_sql


class ScriptedModel:
    def __init__(self, *actions):
        self.actions = iter(actions)
        self.history = ()
        self.conversation = ()

    def respond(self, question, history, tools, *, conversation=()):
        self.history = history
        self.conversation = conversation
        return next(self.actions)


class AgentTests(unittest.TestCase):
    def test_demo_returns_database_result_and_trace(self):
        agent = Agent(DemoModel(), build_data_tools())
        result = agent.run(QUESTION)

        self.assertEqual(result.status, "ok")
        self.assertIn("167", result.text)
        self.assertEqual(result.table.columns, ["rub_positions"])
        self.assertEqual(result.table.rows, [[167]])
        self.assertEqual(
            [entry.call.name for entry in result.trace], ["get_data_dictionary", "query_data"]
        )
        self.assertTrue(all(entry.error is None for entry in result.trace))

    def test_next_question_receives_previous_turn(self):
        model = ScriptedModel(FinalAnswer("167 рублёвых позиций."), FinalAnswer("500 позиций всего."))
        agent = Agent(model, build_data_tools())

        first = agent.run(QUESTION)
        self.assertEqual(model.conversation, ())
        previous = agent.history
        follow_up = "А во всех валютах?"
        second = agent.run(follow_up)

        self.assertEqual(model.conversation, previous)
        self.assertEqual(model.history, ())
        self.assertEqual([turn.question for turn in agent.history], [QUESTION, follow_up])
        self.assertEqual([turn.result for turn in agent.history], [first, second])

    def test_invalid_calls_return_errors_to_the_model(self):
        for call, code in (
            (ToolCall("missing_tool", {}), "unknown_tool"),
            (ToolCall("query_data", {"sql": 123}), "invalid_arguments"),
            (ToolCall("get_data_dictionary", {"path": "other.json"}), "invalid_arguments"),
        ):
            with self.subTest(call=call):
                model = ScriptedModel(call, FinalAnswer("Готово"))
                result = Agent(model, build_data_tools()).run(QUESTION)

                self.assertEqual(result.status, "error")
                self.assertIsNone(result.table)
                self.assertEqual(result.error.code, code)
                self.assertEqual(model.history[-1].output, result.error)
                self.assertEqual(result.trace[-1].error, result.error)

    def test_model_can_correct_a_query(self):
        model = ScriptedModel(
            ToolCall("query_data", {"sql": "SELECT unknown_column FROM loans"}),
            ToolCall("query_data", {"sql": "SELECT COUNT(*) FROM loans"}),
            FinalAnswer("Готово"),
        )
        result = Agent(model, build_data_tools()).run(QUESTION)

        self.assertEqual(result.status, "ok")
        self.assertIsInstance(model.history[0].output, ToolError)
        self.assertEqual(result.trace[0].error.code, "invalid_sql")
        self.assertEqual(result.table.rows, [[500]])

    def test_step_limit_stops_the_run(self):
        model = ScriptedModel(ToolCall("get_data_dictionary", {}), FinalAnswer("Готово"))
        agent = Agent(model, build_data_tools(), max_steps=1)
        result = agent.run(QUESTION)

        self.assertEqual(result.error.code, "step_limit")
        self.assertEqual(len(result.trace), 1)
        self.assertEqual(agent.history[0].result, result)

    def test_missing_dictionary_does_not_create_a_file(self):
        with TemporaryDirectory() as directory:
            dictionary_path = Path(directory) / "missing.json"
            result = Agent(DemoModel(), build_data_tools(dictionary_path=dictionary_path)).run(QUESTION)

            self.assertEqual(result.error.code, "dictionary_unavailable")
            self.assertFalse(dictionary_path.exists())


class QueryTests(unittest.TestCase):
    def test_query_is_limited_to_reading_allowed_tables(self):
        for sql in (
            "SELECT name FROM sqlite_master",
            "UPDATE loans SET amount = amount WHERE 0",
        ):
            with self.subTest(sql=sql), self.assertRaises(QueryError) as caught:
                run_sql(sql)
            self.assertEqual(caught.exception.code, "sql_denied")

    def test_query_result_is_truncated(self):
        result = run_sql("SELECT currency FROM loans")

        self.assertEqual(result.columns, ["currency"])
        self.assertEqual(len(result.rows), MAX_ROWS)
        self.assertTrue(result.truncated)


if __name__ == "__main__":
    unittest.main()
