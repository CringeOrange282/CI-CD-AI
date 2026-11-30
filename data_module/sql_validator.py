import re

ALLOWED_TABLES = ["loans"]

def validate_sql(sql: str) -> tuple[bool, str]:
    """Проверяет SQL на безопасность. Возвращает (успех, текст_ошибки)."""
    sql = sql.strip().rstrip(";")

    # 1. Разрешены только SELECT
    if not re.match(r"^\s*SELECT\s+", sql, re.IGNORECASE):
        return False, "Только SELECT-запросы разрешены"

    # 2. Блокировка деструктивных операций и кода
    upper_sql = sql.upper()
    for kw in ["INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "EXEC", "IMPORT"]:
        if kw in upper_sql:
            return False, f"Запрещённая операция: {kw}"

    # 3. Проверка таблиц (whitelist)
    for table in ALLOWED_TABLES:
        if table.upper() in upper_sql:
            return True, ""

    return False, f"Разрешены только таблицы: {ALLOWED_TABLES}"