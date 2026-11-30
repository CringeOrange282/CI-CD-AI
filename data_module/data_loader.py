import sqlite3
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
    df.columns = [c.strip().lower() for c in df.columns]
    df = df.dropna(how="all")  # удаляем полностью пустые строки

    # Загрузка в БД
    conn = sqlite3.connect(db_path)
    df.to_sql(table_name, conn, if_exists="replace", index=False)
    conn.commit()
    conn.close()

    return {
        "success": True,
        "rows": len(df),
        "columns": len(df.columns),
        "column_names": df.columns.tolist(),
    }
