import sqlite3
from contextlib import closing
from pathlib import Path

import pandas as pd

if __package__:
    from .paths import DB_PATH
else:
    from paths import DB_PATH

# ============================================
# 4. ВХОДНОЙ КОНТРОЛЬ (ВАЛИДАЦИЯ)
# ============================================


def validate_data(db_path: str = DB_PATH, table_name: str = "loans", *, bank_schema: bool = True) -> dict:
    """Проверяет данные на корректность. Возвращает список проблем."""
    uri = Path(db_path).resolve().as_uri()
    identifier = '"' + table_name.replace('"', '""') + '"'
    with closing(sqlite3.connect(f"{uri}?mode=ro", uri=True)) as conn:
        df = pd.read_sql_query(f"SELECT * FROM {identifier}", conn)

    issues = []
    warnings = []
    if df.empty:
        issues.append("В таблице нет строк с данными.")

    # 1. Проверка пустых обязательных полей
    required_columns = ["date", "position_type", "currency", "amount", "balance"] if bank_schema else []
    for col in required_columns:
        if col not in df.columns:
            issues.append(f"❌ Отсутствует обязательная колонка: {col}")
        elif df[col].isna().sum() > 0:
            warnings.append(
                f"⚠️ Колонка '{col}' содержит {df[col].isna().sum()} пропусков"
            )

    # 2. Проверка типов
    if bank_schema:
        numeric_columns = {"amount", "balance", "rate", "term_months"} & set(df)
        for col in sorted(numeric_columns):
            if not pd.api.types.is_numeric_dtype(df[col]):
                issues.append(f"Колонка '{col}' должна быть числовой.")
        if "amount" in df and pd.api.types.is_numeric_dtype(df["amount"]) and (df["amount"] < 0).any():
            warnings.append("⚠️ Найдены отрицательные значения в 'amount'")
        if "rate" in df and pd.api.types.is_numeric_dtype(df["rate"]):
            if ((df["rate"] < 0) | (df["rate"] > 100)).any():
                warnings.append("⚠️ Ставки вне диапазона 0–100%")

    # 3. Проверка дат
    if bank_schema and "date" in df:
        try:
            pd.to_datetime(df["date"])
        except (TypeError, ValueError):
            issues.append("❌ Колонка 'date' содержит некорректные даты")

    # 4. Дубликаты
    dup_count = df.duplicated().sum()
    if dup_count > 0:
        warnings.append(f"⚠️ Найдено {dup_count} дублирующихся строк")

    return {
        "valid": len(issues) == 0,
        "issues": issues,
        "warnings": warnings,
    }
