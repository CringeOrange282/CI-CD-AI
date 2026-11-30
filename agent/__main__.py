import argparse
import json
from collections.abc import Sequence
from dataclasses import asdict

from data_module.query import QueryResult

from .contracts import (
    ConversationTurn, FinalAnswer, ModelAdapter, ModelError, ToolCall, ToolError, ToolMessage, ToolSpec,
)
from .data_tools import build_data_tools
from .gemini import GeminiAdapter
from .harness import Agent
from .observability import EventLog
from .workspace import runtime_dir


QUESTION = "Сколько рублёвых позиций в наборе?"


class DemoModel:
    def respond(
        self,
        question: str,
        history: Sequence[ToolMessage],
        tools: Sequence[ToolSpec],
        *,
        conversation: Sequence[ConversationTurn] = (),
    ) -> ToolCall | FinalAnswer:
        if question != QUESTION:
            return FinalAnswer("Заглушка обрабатывает демонстрационный вопрос о рублёвых позициях.")
        if not history:
            return ToolCall("get_data_dictionary", {})

        output = history[-1].output
        if isinstance(output, ToolError):
            return FinalAnswer(output.message)
        if isinstance(output, QueryResult):
            return FinalAnswer(f"Количество рублёвых позиций — {output.rows[0][0]}.")
        columns = output.get("columns")
        if output.get("table") != "loans" or not isinstance(columns, dict) or "currency" not in columns:
            return FinalAnswer("Для расчёта нужен столбец currency в таблице loans.")
        return ToolCall(
            "query_data",
            {"sql": "SELECT COUNT(*) AS rub_positions FROM loans WHERE currency = 'RUB'"},
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Запуск харнеса для учебных данных.")
    parser.add_argument("--gemini", action="store_true", help="Подключить Gemini API.")
    parser.add_argument("question", nargs="?", default=QUESTION, help="Вопрос к данным.")
    args = parser.parse_args()

    model: ModelAdapter = DemoModel()
    if args.gemini:
        try:
            model = GeminiAdapter.from_env()
        except ModelError as error:
            parser.exit(2, f"{error}\n")

    result = Agent(model, build_data_tools(), event_log=EventLog(runtime_dir() / "events.jsonl")).run(args.question)
    print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    return int(result.status == "error")


if __name__ == "__main__":
    raise SystemExit(main())
