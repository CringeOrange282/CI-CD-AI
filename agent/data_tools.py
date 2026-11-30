from pathlib import Path

from data_module import dictionary
from data_module.path import DICTIONARY_PATH
from data_module.query import DEFAULT_DB, QueryError, QueryResult, run_sql

from .contracts import Tool, ToolError, ToolSpec


DEFAULT_DICTIONARY_PATH = Path(dictionary.__file__).resolve().with_name(DICTIONARY_PATH)


def build_data_tools(
    db_path: str | Path = DEFAULT_DB, dictionary_path: str | Path = DEFAULT_DICTIONARY_PATH
) -> tuple[Tool, ...]:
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
    )
