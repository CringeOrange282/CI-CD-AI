import sqlite3
import pandas as pd

if __package__:
    from .paths import DB_PATH
else:
    from paths import DB_PATH

# ============================================
# 3. ПРОФИЛИРОВАНИЕ ДАННЫХ
# ============================================


def profile_data(db_path: str = DB_PATH, table_name: str = "loans") -> dict:
    """Анализирует данные и возвращает профиль."""
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query(f"SELECT * FROM {table_name}", conn)
    conn.close()

    profile = {
        "table_name": table_name,
        "total_rows": len(df),
        "total_columns": len(df.columns),
        "columns": {},
    }

    for col in df.columns:
        col_info = {
            "dtype": str(df[col].dtype),
            "non_null_count": int(df[col].notna().sum()),
            "null_count": int(df[col].isna().sum()),
            "null_pct": round(df[col].isna().mean() * 100, 2),
            "unique_count": int(df[col].nunique()),
        }

        # Статистика для числовых колонок
        if pd.api.types.is_numeric_dtype(df[col]):
            col_info.update(
                {
                    "min": float(df[col].min()),
                    "max": float(df[col].max()),
                    "mean": round(float(df[col].mean()), 2),
                    "median": round(float(df[col].median()), 2),
                }
            )
        # Примеры для текстовых колонок
        elif df[col].dtype == "object":
            col_info["sample_values"] = df[col].dropna().unique()[:5].tolist()

        profile["columns"][col] = col_info

    # Дубликаты
    profile["duplicate_rows"] = int(df.duplicated().sum())

    return profile


def format_profile_report(profile: dict) -> str:
    """Форматирует профиль в читаемый текст."""
    lines = [
        f"📊 Таблица: {profile['table_name']}",
        f"   Строк: {profile['total_rows']}",
        f"   Колонок: {profile['total_columns']}",
        f"   Дубликатов: {profile['duplicate_rows']}",
        "",
        "📋 Колонки:",
    ]

    for col, info in profile["columns"].items():
        lines.append(f"  • {col} ({info['dtype']})")
        lines.append(
            f"      Заполнено: {info['non_null_count']}/{profile['total_rows']} ({100 - info['null_pct']}%)"
        )
        if "min" in info:
            lines.append(
                f"      Диапазон: {info['min']} — {info['max']}, среднее: {info['mean']}"
            )
        if "sample_values" in info:
            lines.append(
                f"      Примеры: {', '.join(map(str, info['sample_values'][:3]))}"
            )

    return "\n".join(lines)
