import json
import os
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError

from agent import Agent
from agent.__main__ import QUESTION
from agent.data_tools import build_data_tools
from agent.gemini import API_URL, GeminiAdapter


def api_response(action, usage=None):
    parts = [{"thought": True, "text": "Рассуждение модели"}, {"text": json.dumps(action)}]
    return BytesIO(json.dumps({"candidates": [{"content": {"parts": parts}}],
                               "usageMetadata": usage or {}}).encode())


class GeminiTests(unittest.TestCase):
    def test_adapter_runs_calculation_through_registered_tools(self):
        sql = "SELECT COUNT(*) AS rub_positions FROM loans WHERE currency = 'RUB'"
        follow_up = "А во всех валютах?"
        responses = [
            api_response({"name": "get_data_dictionary", "arguments": {}}),
            api_response({"name": "query_data", "arguments": {"sql": sql}}),
            api_response({"text": "В наборе 167 рублёвых позиций.", "report": {"title": "Рублёвые позиции"}},
                         {"promptTokenCount": 80, "candidatesTokenCount": 20, "totalTokenCount": 106}),
            api_response({"name": "query_data", "arguments": {"sql": "SELECT COUNT(*) FROM loans"}}),
            api_response({"text": "Всего 500 позиций."}),
        ]
        with patch("agent.gemini.urlopen", side_effect=responses) as request_api:
            agent = Agent(GeminiAdapter("test-key"), build_data_tools())
            result = agent.run(QUESTION)
            follow_up_result = agent.run(follow_up)

        self.assertEqual(result.status, "ok")
        self.assertEqual(result.table.rows, [[167]])
        self.assertEqual(result.report.title, "Рублёвые позиции")
        self.assertEqual(result.model_trace[-1].usage.total_tokens, 106)
        self.assertEqual([entry.call.name for entry in result.trace], ["get_data_dictionary", "query_data"])
        first_request = request_api.call_args_list[0].args[0]
        first_body = json.loads(first_request.data)
        self.assertEqual(first_request.get_header("X-goog-api-key"), "test-key")
        self.assertNotIn(b"test-key", first_request.data)
        actions = first_body["generationConfig"]["responseJsonSchema"]["anyOf"]
        tool_names = [action["properties"]["name"]["enum"][0] for action in actions if "name" in action["properties"]]
        self.assertEqual(tool_names, ["get_data_dictionary", "query_data", "get_data_profile"])
        final_request = request_api.call_args_list[2].args[0]
        context = json.loads(json.loads(final_request.data)["contents"][0]["parts"][0]["text"])
        self.assertEqual(context["question"], QUESTION)
        self.assertEqual(context["history"][0]["output"]["table"], "loans")
        self.assertEqual(context["history"][1]["output"]["rows"], [[167]])
        self.assertEqual(context["conversation"], [])

        next_request = request_api.call_args_list[3].args[0]
        next_context = json.loads(json.loads(next_request.data)["contents"][0]["parts"][0]["text"])
        self.assertEqual(next_context["question"], follow_up)
        self.assertEqual(next_context["history"], [])
        self.assertEqual(next_context["conversation"], [{
            "question": QUESTION, "answer": result.text, "status": "ok", "sql": [sql],
        }])
        self.assertEqual(follow_up_result.table.rows, [[500]])

    def test_http_error_is_reported_by_harness(self):
        error = HTTPError(API_URL, 429, "quota", None, BytesIO())
        with patch("agent.gemini.urlopen", side_effect=error):
            result = Agent(GeminiAdapter("test-key"), build_data_tools()).run(QUESTION)

        self.assertEqual(result.status, "error")
        self.assertEqual(result.error.code, "model_error")
        self.assertIn("429", result.text)

    def test_clarification_does_not_run_sql(self):
        with patch("agent.gemini.urlopen", return_value=api_response({"clarification": "Какую метрику сравнить?"})):
            result = Agent(GeminiAdapter("test-key"), build_data_tools()).run("Покажи динамику")
        self.assertEqual(result.status, "clarification")
        self.assertEqual(result.trace, ())

    def test_adapter_loads_colleague_key_name_from_dotenv(self):
        with TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            path = Path(directory) / ".env"
            path.write_text('API_KEY_2="test-key"\nGEMINI_MODEL=gemini-test\n', encoding="utf-8")
            model = GeminiAdapter.from_env(path)

        with patch("agent.gemini.urlopen", return_value=api_response({"text": "Ответ"})) as request_api:
            model.respond(QUESTION, (), ())
        request = request_api.call_args.args[0]
        self.assertEqual(request.get_header("X-goog-api-key"), "test-key")
        self.assertEqual(request.full_url, f"{API_URL}/gemini-test:generateContent")


if __name__ == "__main__":
    unittest.main()
