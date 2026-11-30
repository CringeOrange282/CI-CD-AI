import sqlite3
import pandas as pd

if __package__:
    from .paths import DB_PATH
else:
    from paths import DB_PATH

# ============================================
# 4. ВХОДНОЙ КОНТРОЛЬ (ВАЛИДАЦИЯ)
# ============================================


def validate_data(db_path: str = DB_PATH, table_name: str = "loans") -> dict:
    """Проверяет данные на корректность. Возвращает список проблем."""
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query(f"SELECT * FROM {table_name}", conn)
    conn.close()

    issues = []
    warnings = []

    # 1. Проверка пустых обязательных полей
    required_columns = ["date", "position_type", "currency", "amount", "balance"]
    for col in required_columns:
        if col not in df.columns:
            issues.append(f"❌ Отсутствует обязательная колонка: {col}")
        elif df[col].isna().sum() > 0:
            warnings.append(
                f"⚠️ Колонка '{col}' содержит {df[col].isna().sum()} пропусков"
            )

    # 2. Проверка типов
    if "amount" in df.columns:
        if not pd.api.types.is_numeric_dtype(df["amount"]):
            issues.append("❌ Колонка 'amount' должна быть числовой")
        if (df["amount"] < 0).any():
            warnings.append("⚠️ Найдены отрицательные значения в 'amount'")

    if "rate" in df.columns:
        if not pd.api.types.is_numeric_dtype(df["rate"]):
            issues.append("❌ Колонка 'rate' должна быть числовой")
        if ((df["rate"] < 0) | (df["rate"] > 100)).any():
            warnings.append("⚠️ Ставки вне диапазона 0–100%")

    # 3. Проверка дат
    if "date" in df.columns:
        try:
            pd.to_datetime(df["date"])
        except:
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
