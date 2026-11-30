from __future__ import annotations

import json
from pathlib import Path

if __package__:
    from .paths import DICTIONARY_PATH
else:
    from paths import DICTIONARY_PATH

# ============================================
# 5. СЛОВАРЬ МЕТАДАННЫХ
# ============================================

DEFAULT_DICTIONARY = {
    "table": "loans",
    "description": "Кредитный портфель банка",
    "columns": {
        "id": {
            "description": "Уникальный идентификатор записи",
            "unit": None,
            "formula": None,
        },
        "date": {
            "description": "Дата операции",
            "unit": "YYYY-MM-DD",
            "formula": None,
        },
        "period": {
            "description": "Квартал (Q1-Q4)",
            "unit": None,
            "formula": "Вычисляется из date",
        },
        "position_type": {
            "description": "Тип позиции",
            "unit": None,
            "formula": None,
            "values": ["Кредит", "Депозит", "Ипотека"],
        },
        "currency": {
            "description": "Валюта позиции",
            "unit": None,
            "formula": None,
            "values": ["RUB", "USD", "EUR"],
        },
        "term_months": {
            "description": "Срок в месяцах",
            "unit": "месяцы",
            "formula": None,
        },
        "amount": {
            "description": "Сумма позиции",
            "unit": "в валюте currency",
            "formula": None,
        },
        "rate": {
            "description": "Процентная ставка",
            "unit": "% годовых",
            "formula": None,
        },
        "balance": {
            "description": "Остаток по позиции",
            "unit": "в валюте currency",
            "formula": "amount - погашения",
        },
    },
}


def save_dictionary(dict_path: str | Path = DICTIONARY_PATH):
    """Сохраняет словарь метаданных в JSON."""
    with open(dict_path, "w", encoding="utf-8") as f:
        json.dump(DEFAULT_DICTIONARY, f, ensure_ascii=False, indent=2)
    print(f"✅ Словарь сохранён: {dict_path}")


def load_dictionary(
    dict_path: str | Path = DICTIONARY_PATH, *, create_if_missing: bool = True
) -> dict:
    """Загружает словарь метаданных."""
    if create_if_missing and not Path(dict_path).exists():
        save_dictionary(dict_path)

    with open(dict_path, "r", encoding="utf-8") as f:
        return json.load(f)


def dictionary_to_prompt(dict_data: dict) -> str:
    """Конвертирует словарь в текст для промпта LLM."""
    lines = [f"Таблица: {dict_data['table']} — {dict_data['description']}", ""]

    for col, info in dict_data["columns"].items():
        desc = info["description"]
        unit = f" ({info['unit']})" if info["unit"] else ""
        formula = f". Формула: {info['formula']}" if info["formula"] else ""
        values = (
            f". Возможные значения: {', '.join(info['values'])}"
            if "values" in info
            else ""
        )
        lines.append(f"  • {col}: {desc}{unit}{formula}{values}")

    return "\n".join(lines)
