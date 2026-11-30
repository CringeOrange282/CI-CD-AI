import sqlite3
from contextlib import closing
import pandas as pd
from pathlib import Path

if __package__:
    from .paths import DB_PATH
else:
    from paths import DB_PATH

# ============================================
# 2. ЗАГРУЗКА XLSX/CSV
# ============================================


def load_file_to_db(
    file_path: str, db_path: str = DB_PATH, table_name: str = "loans"
) -> dict:
    """Загружает XLSX или CSV в SQLite. Возвращает отчёт о загрузке."""
    path = Path(file_path)

    if path.suffix.lower() == ".xlsx":
        df = pd.read_excel(file_path)
    elif path.suffix.lower() == ".csv":
        df = pd.read_csv(file_path)
    else:
        return {"success": False, "error": "Поддерживаются только .xlsx и .csv"}

    # Базовая очистка
    return load_frame_to_db(df, db_path, table_name)


def load_frame_to_db(df: pd.DataFrame, db_path: str | Path = DB_PATH, table_name: str = "loans") -> dict:
    df = df.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]
    if not df.columns.is_unique or any(not col for col in df.columns):
        return {"success": False, "error": "Названия столбцов должны быть непустыми и уникальными."}
    df = df.dropna(how="all")  # удаляем полностью пустые строки

    # Загрузка в БД
    with closing(sqlite3.connect(db_path)) as conn:
        df.to_sql(table_name, conn, if_exists="replace", index=False)

    return {
        "success": True,
        "rows": len(df),
        "columns": len(df.columns),
        "column_names": df.columns.tolist(),
    }
