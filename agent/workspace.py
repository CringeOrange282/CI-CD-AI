import json
import os
import re
import sqlite3
from contextlib import closing
from dataclasses import asdict, replace
from pathlib import Path
from uuid import uuid4

from data_module.catalog import BUILTIN_DATASET, Dataset
from data_module.query import QueryResult

from .contracts import (
    AgentResult, ConversationTurn, ModelTrace, ModelUsage, ReportSpec, ToolCall, ToolError, ToolTrace,
)


def runtime_dir() -> Path:
    return Path(os.getenv("AGENT_RUNTIME_DIR", str(Path(__file__).resolve().parents[1] / ".agent_runtime")))


class Workspace:
    def __init__(self, chat_id: str):
        if re.fullmatch(r"[a-f0-9]{32}", chat_id) is None:
            raise ValueError("Неверный идентификатор чата.")
        self.directory = runtime_dir() / "chats" / chat_id
        self.directory.mkdir(parents=True, exist_ok=True)
        self._path = self.directory / "workspace.sqlite3"
        with closing(sqlite3.connect(self._path)) as connection, connection:
            connection.execute("CREATE TABLE IF NOT EXISTS turns (id INTEGER PRIMARY KEY, request TEXT UNIQUE, data TEXT)")
            connection.execute("CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, data TEXT)")
            connection.execute("CREATE TABLE IF NOT EXISTS reports (request TEXT PRIMARY KEY)")

    @staticmethod
    def chat_id(value: str) -> str:
        return value if re.fullmatch(r"[a-f0-9]{32}", value) else uuid4().hex

    def dataset(self) -> Dataset:
        with closing(sqlite3.connect(self._path)) as connection:
            active = connection.execute("SELECT data FROM settings WHERE name = 'dataset'").fetchone()
        if active is not None:
            data = json.loads(active[0])
            dataset_id = data["id"]
            return Dataset(dataset_id, data["source"], self.directory / f"{dataset_id}.sqlite3",
                           self.directory / f"{dataset_id}.json", data["bank_schema"])
        card = self.directory / "bank.json"
        return replace(BUILTIN_DATASET, dictionary_path=card) if card.is_file() else BUILTIN_DATASET

    def select_dataset(self, dataset: Dataset | None) -> None:
        with closing(sqlite3.connect(self._path)) as connection, connection:
            if dataset is None:
                connection.execute("DELETE FROM settings WHERE name = 'dataset'")
            else:
                data = json.dumps({"id": dataset.id, "source": dataset.source, "bank_schema": dataset.bank_schema})
                connection.execute("INSERT OR REPLACE INTO settings VALUES ('dataset', ?)", (data,))

    def append(self, turn: ConversationTurn) -> None:
        with closing(sqlite3.connect(self._path)) as connection, connection:
            connection.execute("INSERT OR IGNORE INTO turns (request, data) VALUES (?, ?)",
                               (turn.result.request_id, json.dumps(asdict(turn), ensure_ascii=False)))

    def history(self) -> tuple[ConversationTurn, ...]:
        with closing(sqlite3.connect(self._path)) as connection:
            rows = connection.execute("SELECT data FROM turns ORDER BY id").fetchall()
        return tuple(_read_turn(json.loads(row[0])) for row in rows)

    def pin(self, request_id: str) -> None:
        with closing(sqlite3.connect(self._path)) as connection, connection:
            connection.execute("INSERT OR IGNORE INTO reports VALUES (?)", (request_id,))

    def pinned(self) -> set[str]:
        with closing(sqlite3.connect(self._path)) as connection:
            return {row[0] for row in connection.execute("SELECT request FROM reports")}


def _read_turn(data: dict) -> ConversationTurn:
    result = data["result"]
    if result["table"] is not None:
        result["table"] = QueryResult(**result["table"])
    if result["error"] is not None:
        result["error"] = ToolError(**result["error"])
    if result.get("report") is not None:
        result["report"] = ReportSpec(**result["report"])
    result["trace"] = tuple(
        ToolTrace(ToolCall(**trace["call"]), trace["duration_ms"],
                  ToolError(**trace["error"]) if trace["error"] else None, trace.get("rows"))
        for trace in result["trace"]
    )
    result["model_trace"] = tuple(
        ModelTrace(trace["duration_ms"], ModelUsage(**trace["usage"]), trace["error"])
        for trace in result.get("model_trace", ())
    )
    return ConversationTurn(data["question"], AgentResult(**result))
