import json
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import Workbook, load_workbook

from agent import Agent
from agent.contracts import FinalAnswer, ReportSpec, ToolCall
from agent.data_tools import build_data_tools
from agent.observability import EventLog
from data_module.catalog import import_xlsx, inspect_dataset
from data_module.generate_data import load_etalon_sql
from data_module.query import run_sql
from front.reporting import export_csv, export_pdf, export_xlsx, make_report


class ReportTests(unittest.TestCase):
    def test_read_executor_accepts_reference_calculations(self):
        fixtures = load_etalon_sql()["correct"]
        self.assertEqual(len(fixtures), 12)
        for fixture in fixtures:
            with self.subTest(question=fixture["question"]):
                result = run_sql(fixture["sql"])
                expected = fixture["expected_rows"]
                if isinstance(expected, int):
                    self.assertEqual(len(result.rows), expected)
                elif expected.startswith(">="):
                    self.assertGreaterEqual(len(result.rows), int(expected[2:]))
                else:
                    self.assertLessEqual(len(result.rows), int(expected[2:]))

    def test_table_and_chart_exports(self):
        table = run_sql("SELECT currency, COUNT(*) AS positions FROM loans GROUP BY currency ORDER BY currency")
        report = make_report(table, ReportSpec(title="Позиции по валютам", unit="позиций"), title="Отчёт")
        self.assertEqual(report.chart, "bar")
        self.assertEqual(list(report.figure().data[0].y), [153, 167, 180])
        self.assertIn("RUB,167", export_csv(report).decode("utf-8-sig"))
        book = load_workbook(BytesIO(export_xlsx(report)))
        self.assertEqual(book["Данные"]["B3"].value, 167)
        self.assertEqual(len(book["Данные"]._charts), 1)
        self.assertTrue(export_pdf(report).startswith(b"%PDF"))

    def test_uploaded_dataset_profile_and_query(self):
        book = Workbook()
        book.active.append(["product", "units"])
        book.active.append(["A", 5])
        book.active.append(["A", 5])
        book.active.append(["B", None])
        buffer = BytesIO()
        book.save(buffer)
        with TemporaryDirectory() as directory:
            dataset = import_xlsx(Path(directory), "учебный.xlsx", buffer.getvalue())
            profile = inspect_dataset(dataset.db_path, bank_schema=dataset.bank_schema)
            self.assertEqual(profile["duplicate_rows"], 1)
            self.assertEqual(profile["columns"]["units"]["null_count"], 1)
            self.assertEqual(run_sql("SELECT SUM(units) FROM loans", dataset.db_path).rows, [[10]])

    def test_critical_defect_prompts_to_correct_the_source(self):
        class Model:
            def respond(self, question, history, tools, *, conversation=()):
                return ToolCall("query_data", {"sql": "SELECT SUM(amount) FROM loans"})

        book = Workbook()
        book.active.append(["date", "position_type", "currency", "amount", "balance"])
        book.active.append(["2025-01-01", "Кредит", "RUB", "ошибка", 15])
        buffer = BytesIO()
        book.save(buffer)
        with TemporaryDirectory() as directory:
            dataset = import_xlsx(Path(directory), "loans.xlsx", buffer.getvalue())
            tools = build_data_tools(dataset.db_path, dataset.dictionary_path, bank_schema=dataset.bank_schema)
            result = Agent(Model(), tools).run("Посчитай сумму")
        self.assertEqual(result.status, "clarification")
        self.assertEqual(result.error.code, "invalid_data")
        self.assertIsNone(result.table)

    def test_observability_records_measurements_without_query_text(self):
        class Model:
            def respond(self, question, history, tools, *, conversation=()):
                if history:
                    return FinalAnswer("Готово")
                return ToolCall("query_data", {"sql": "SELECT COUNT(*) FROM loans"})

        with TemporaryDirectory() as directory:
            path = Path(directory) / "events.jsonl"
            result = Agent(Model(), build_data_tools(), event_log=EventLog(path)).run("private input")
            raw = path.read_text()
            events = [json.loads(line) for line in raw.splitlines()]
        self.assertNotIn("private input", raw)
        self.assertNotIn("SELECT COUNT(*)", raw)
        self.assertEqual({event["request_id"] for event in events}, {result.request_id})
        self.assertEqual([event["event"] for event in events],
                         ["request_started", "model_call", "tool_call", "model_call", "request_finished"])
        self.assertEqual(events[-1]["model_calls"], 2)
