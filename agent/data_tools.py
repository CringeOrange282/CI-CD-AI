from functools import lru_cache
from pathlib import Path

from data_module import dictionary
from data_module.catalog import inspect_dataset
from data_module.paths import DICTIONARY_PATH
from data_module.query import DEFAULT_DB, QueryError, QueryResult, run_sql

from .contracts import Tool, ToolError, ToolSpec


DEFAULT_DICTIONARY_PATH = Path(DICTIONARY_PATH)


def build_data_tools(
    db_path: str | Path = DEFAULT_DB, dictionary_path: str | Path = DEFAULT_DICTIONARY_PATH,
    *, source: str = "Учебная БД · bank_data.db", bank_schema: bool = True,
) -> tuple[Tool, ...]:
    @lru_cache(maxsize=1)
    def get_data_profile() -> dict[str, object] | ToolError:
        try:
            return {"source": source, **inspect_dataset(Path(db_path), bank_schema=bank_schema)}
        except Exception:
            return ToolError("data_unavailable", "Не удалось проверить источник. Можешь выбрать другой набор данных?")

    def get_data_dictionary() -> dict[str, object] | ToolError:
        try:
            metadata = dictionary.load_dictionary(dictionary_path, create_if_missing=False)
        except (OSError, ValueError):
            return ToolError("dictionary_unavailable", "Не удалось прочитать словарь данных.")
        if (
            not isinstance(metadata, dict)
            or not isinstance(metadata.get("table"), str)
            or not isinstance(metadata.get("columns"), dict)
        ):
            return ToolError("invalid_dictionary", "В словаре данных отсутствуют таблица или описание колонок.")
        return metadata

    def query_data(sql: str) -> QueryResult | ToolError:
        quality = get_data_profile()
        if isinstance(quality, ToolError):
            return quality
        if not quality["valid"]:
            problems = " ".join(quality["issues"])
            return ToolError("invalid_data", f"{problems} Можешь исправить источник или выбрать другой набор данных?")
        try:
            return run_sql(sql, db_path)
        except QueryError as error:
            return ToolError(error.code, str(error))

    return (
        Tool(
            ToolSpec("get_data_dictionary", "Возвращает описание таблицы и её полей.", {}),
            get_data_dictionary,
        ),
        Tool(
            ToolSpec(
                "query_data",
                "Возвращает колонки и строки SQL-запроса к учебной базе SQLite.",
                {"sql": "Один запрос чтения к разрешённой таблице."},
            ),
            query_data,
        ),
        Tool(
            ToolSpec("get_data_profile", "Показывает источник, типы, пропуски, дубликаты и проверки качества.", {}),
            get_data_profile,
        ),
    )
