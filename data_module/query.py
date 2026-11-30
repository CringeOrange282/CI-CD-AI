import math
import sqlite3
from collections.abc import Sequence
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from time import monotonic

from .paths import DB_PATH
from .sql_validator import ALLOWED_TABLES


DEFAULT_DB = Path(DB_PATH)
MAX_ROWS = 100
QUERY_TIMEOUT_SECONDS = 1.0
READ_FUNCTIONS = {
    "abs", "avg", "coalesce", "count", "date", "ifnull", "length", "like", "lower",
    "max", "min", "nullif", "round", "strftime", "substr", "sum", "total", "upper",
}

SqlValue = str | int | float | None


@dataclass(frozen=True)
class QueryResult:
    columns: list[str]
    rows: list[list[SqlValue]]
    truncated: bool


class QueryError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def run_sql(sql: str, db_path: str | Path = DEFAULT_DB, *, parameters: Sequence[SqlValue] = ()) -> QueryResult:
    """Выполняет один запрос чтения к разрешённой таблице SQLite."""
    uri = Path(db_path).resolve().as_uri()
    try:
        connection = sqlite3.connect(f"{uri}?mode=ro", uri=True, timeout=QUERY_TIMEOUT_SECONDS)
    except sqlite3.Error as error:
        raise QueryError("data_unavailable", "Не удалось открыть учебную базу данных.") from error

    deadline = monotonic() + QUERY_TIMEOUT_SECONDS
    read_table = False
    rejected = False

    def authorize(action, name, detail, database, _source):
        nonlocal read_table, rejected
        if action == sqlite3.SQLITE_SELECT:
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_READ and name in ALLOWED_TABLES:
            # Для COUNT(*) SQLite может передать пустую колонку и не указать базу.
            if database == "main" or (database is None and detail == ""):
                read_table = True
                return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_FUNCTION and detail in READ_FUNCTIONS:
            return sqlite3.SQLITE_OK
        rejected = True
        return sqlite3.SQLITE_DENY

    try:
        with closing(connection):
            connection.set_authorizer(authorize)
            connection.set_progress_handler(lambda: int(monotonic() >= deadline), 1_000)
            cursor = connection.execute(sql, parameters)
            if cursor.description is None or not read_table:
                raise QueryError("sql_denied", "Запрос должен читать разрешённую таблицу.")
            columns = [column[0] for column in cursor.description]
            rows = cursor.fetchmany(MAX_ROWS + 1)
    except sqlite3.Error as error:
        if rejected:
            raise QueryError("sql_denied", "Запрос содержит запрещённую операцию, таблицу или функцию.") from error
        if monotonic() >= deadline:
            raise QueryError("query_timeout", "Превышено время выполнения SQL-запроса.") from error
        raise QueryError("invalid_sql", f"SQLite отклонила запрос ({error}).") from error

    visible_rows = [list(row) for row in rows[:MAX_ROWS]]
    for row in visible_rows:
        for value in row:
            if isinstance(value, bytes) or (isinstance(value, float) and not math.isfinite(value)):
                raise QueryError("unsupported_result", "Запрос вернул двоичные данные или бесконечное число.")
    return QueryResult(columns, visible_rows, truncated=len(rows) > MAX_ROWS)
