import json
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from .paths import DB_PATH, DICTIONARY_PATH


@dataclass(frozen=True)
class Dataset:
    id: str
    source: str
    db_path: Path
    dictionary_path: Path
    bank_schema: bool = True


BUILTIN_DATASET = Dataset("bank", "Учебная БД · bank_data.db", Path(DB_PATH), Path(DICTIONARY_PATH))


def inspect_dataset(db_path: Path, *, bank_schema: bool) -> dict:
    from .profiler import profile_data
    from .validator import validate_data

    return {**profile_data(db_path), **validate_data(db_path, bank_schema=bank_schema)}


def save_card(path: Path, card: dict) -> None:
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(card, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def import_xlsx(directory: Path, source: str, content: bytes) -> Dataset:
    from io import BytesIO

    import pandas as pd

    from .data_loader import load_frame_to_db

    dataset_id = uuid4().hex
    database = directory / f"{dataset_id}.sqlite3"
    dictionary = directory / f"{dataset_id}.json"
    try:
        frame = pd.read_excel(BytesIO(content), engine="openpyxl")
        result = load_frame_to_db(frame, database)
        if not result["success"]:
            raise ValueError(result["error"])
        if not result["rows"]:
            raise ValueError("В XLSX нет строк с данными. Загрузи файл с заполненными строками.")
        bank_schema = {"date", "currency", "position_type", "amount", "balance"} <= set(result["column_names"])
        card = {
            "table": "loans",
            "description": Path(source).name,
            "columns": {
                name: {"description": name, "unit": None, "formula": None}
                for name in result["column_names"]
            },
        }
        save_card(dictionary, card)
    except Exception:
        database.unlink(missing_ok=True)
        dictionary.unlink(missing_ok=True)
        raise
    return Dataset(dataset_id, Path(source).name, database, dictionary, bank_schema)
