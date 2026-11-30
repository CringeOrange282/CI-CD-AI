# DATA.md — Документация модуля данных

## 1. Что такое модуль данных и зачем он нужен

**Модуль данных** — это фундамент всего приложения. Он отвечает за:
- Создание и хранение данных (база данных SQLite)
- Описание данных (словарь метаданных для LLM)
- Проверку качества данных (профилирование и валидация)
- Тестовые сценарии (эталонные SQL для проверки)

**Без этого модуля** остальные роли не могут работать:
- LLM-инженер не знает, какие данные есть и как их описать
- Product не может тестировать ответы агента
- Frontend не может показывать данные пользователю

---

## 2. Структура файлов

```
data_module/
├── path.py              # Пути к файлам (константы)
├── generate_data.py     # Генерация синтетических данных
├── data_loader.py       # Загрузка XLSX/CSV в базу данных
├── profiler.py          # Анализ структуры и качества данных
├── validator.py         # Проверка данных на ошибки
├── dictionary.py        # Словарь метаданных (описание полей)
├── etalon_sql.py        # Тестовые вопросы и правильные SQL-запросы
├── bank_data.db         # База данных (создаётся автоматически)
├── data_dictionary.json # Словарь в формате JSON (создаётся автоматически)
└── etalon_sql.json      # Тестовые сценарии в JSON (создаётся автоматически)
```

### Описание каждого файла

#### `path.py`
Хранит пути к файлам, чтобы не дублировать их в коде.

```python
DB_PATH = "bank_data.db"
DICTIONARY_PATH = "data_dictionary.json"
ETALON_PATH = "etalon_sql.json"
```

#### `generate_data.py`
**Что делает:** Создаёт таблицу с синтетическими банковскими данными (500 строк).

**Функции:**
- `generate_synthetic_data(n_rows=500)` — создаёт DataFrame с данными
- `init_database(df, db_path)` — сохраняет DataFrame в SQLite

**Когда использовать:** Только один раз при первом запуске проекта.

#### `data_loader.py`
**Что делает:** Загружает внешние файлы (XLSX/CSV) в базу данных.

**Функции:**
- `load_file_to_db(file_path, db_path, table_name)` — загружает файл в БД, возвращает отчёт

**Когда использовать:** Если пользователь хочет загрузить свои данные через интерфейс.

#### `profiler.py`
**Что делает:** Анализирует данные и создаёт отчёт о их структуре.

**Функции:**
- `profile_data(db_path, table_name)` — возвращает словарь с информацией о каждой колонке
- `format_profile_report(profile)` — превращает словарь в читаемый текст

**Когда использовать:** После загрузки данных, чтобы показать пользователю, что за данные он загрузил.

#### `validator.py`
**Что делает:** Проверяет данные на ошибки (пропуски, неправильные типы, аномалии).

**Функции:**
- `validate_data(db_path, table_name)` — возвращает список проблем и предупреждений

**Когда использовать:** После загрузки данных, чтобы убедиться, что они корректны.

#### `dictionary.py`
**Что делает:** Хранит описание полей таблицы (что означает каждая колонка).

**Функции:**
- `save_dictionary(dict_path)` — сохраняет словарь в JSON
- `load_dictionary(dict_path)` — загружает словарь из JSON
- `dictionary_to_prompt(dict_data)` — превращает словарь в текст для промпта LLM

**Когда использовать:** LLM-инженер использует словарь, чтобы модель понимала данные.

#### `etalon_sql.py`
**Что делает:** Хранит 20 тестовых вопросов с правильными SQL-запросами.

**Функции:**
- `save_etalon_sql(path)` — сохраняет тесты в JSON
- `load_etalon_sql(path)` — загружает тесты из JSON

**Когда использовать:** Product использует для приёмки, LLM-инженер — для проверки промпта.

---

## 3. Что такое XLSX файл и как он используется

### Что это?

**XLSX** — это файл Excel. В контексте задания это **альтернативный источник данных**.

**Два сценария работы:**

1. **Основной (для MVP):** Данные генерируются автоматически скриптом `generate_data.py` и сразу лежат в `bank_data.db`. XLSX не нужен.

2. **Расширенный (если успеем):** Пользователь загружает свой XLSX-файл через интерфейс, и система конвертирует его в SQLite.

### Что должно быть в XLSX?

Таблица с колонками:
- `date` — дата (YYYY-MM-DD)
- `period` — квартал (Q1, Q2, Q3, Q4)
- `position_type` — тип (Кредит, Депозит, Ипотека)
- `currency` — валюта (RUB, USD, EUR)
- `term_months` — срок в месяцах (число)
- `amount` — сумма (число)
- `rate` — ставка % (число)
- `balance` — остаток (число)

### Нужен ли XLSX для MVP?

**Нет.** Для демонстрации достаточно данных из `generate_data.py`. XLSX — это дополнительная функция, которую можно добавить, если останется время.

---

## 4. Инициализация: что происходит и что делать после

### Что такое инициализация?

**Инициализация** — это процесс создания всех необходимых файлов для работы модуля.

**Что происходит:**
1. Генерируются синтетические данные (500 строк)
2. Создаётся база данных `bank_data.db`
3. Создаётся словарь `data_dictionary.json`
4. Создаются тестовые сценарии `etalon_sql.json`
5. Выводится отчёт о профилировании и валидации

### Как запустить инициализацию?

```bash
python generate_data.py
```

Или вызвать функцию из кода:

```python
from generate_data import generate_synthetic_data, init_database
from dictionary import save_dictionary
from etalon_sql import save_etalon_sql

# 1. Генерация данных
df = generate_synthetic_data(500)

# 2. Создание БД
init_database(df)

# 3. Сохранение словаря
save_dictionary()

# 4. Сохранение тестов
save_etalon_sql()
```

### Что делать после инициализации?

После инициализации у вас есть три файла-артефакта:

1. **`bank_data.db`** — база данных с 500 строками
2. **`data_dictionary.json`** — описание полей для LLM
3. **`etalon_sql.json`** — 20 тестовых сценариев

**Следующие шаги:**
- Отдать `data_dictionary.json` LLM-инженеру
- Отдать `etalon_sql.json` Product и LLM-инженеру
- Отдать `bank_data.db` всем (или положить в общий репозиторий)

**Больше инициализацию запускать не нужно** — файлы уже созданы.

---

## 5. Сквозной процесс с примерами кода

### Сценарий 1: Пользователь задаёт вопрос

```
Пользователь: "Покажи динамику баланса по месяцам"
```

**Шаг 1: LLM-инженер получает вопрос**

```python
from dictionary import load_dictionary, dictionary_to_prompt

# Загружаем словарь
dict_data = load_dictionary()
schema_text = dictionary_to_prompt(dict_data)

# Формируем промпт для LLM
prompt = f"""
Ты — SQL-агент для аналитики банковских данных.
Схема БД:
{schema_text}

Отвечай только валидным SQLite SELECT-запросом.
Вопрос пользователя: Покажи динамику баланса по месяцам
"""

# Отправляем в LLM (код LLM-инженера)
sql = ask_llm(prompt)
# LLM возвращает: "SELECT date, SUM(balance) as total_balance FROM loans GROUP BY date ORDER BY date"
```

**Шаг 2: Валидация SQL (Архитектор)**

```python
import re

def validate_sql(sql: str) -> tuple[bool, str]:
    sql = sql.strip().rstrip(";")
    
    # Проверка: только SELECT
    if not re.match(r"^\s*SELECT\s+", sql, re.IGNORECASE):
        return False, "Только SELECT-запросы разрешены"
    
    # Проверка: нет запрещённых операций
    upper = sql.upper()
    for kw in ["INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE"]:
        if kw in upper:
            return False, f"Запрещённая операция: {kw}"
    
    # Проверка: таблица loans существует
    if "loans" not in upper:
        return False, "Разрешена только таблица loans"
    
    return True, ""

ok, error = validate_sql(sql)
if not ok:
    print(f"❌ {error}")
else:
    print("✅ SQL валиден")
```

**Шаг 3: Выполнение SQL и получение данных (Data-инженер)**

```python
import sqlite3
import pandas as pd

def run_sql(sql: str, db_path: str = "bank_data.db") -> pd.DataFrame:
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query(sql, conn)
    conn.close()
    return df

df = run_sql(sql)
print(df)
#    date        total_balance
# 0  2025-01-01  1234567.89
# 1  2025-01-02  2345678.90
# ...
```

**Шаг 4: Профилирование результата (опционально)**

```python
from profiler import profile_data

profile = profile_data()
print(f"Всего строк в БД: {profile['total_rows']}")
print(f"Всего колонок: {profile['total_columns']}")
```

**Шаг 5: Визуализация (Frontend)**

```python
import plotly.express as px

fig = px.line(df, x="date", y="total_balance", title="Динамика баланса по месяцам")
fig.show()
```

**Шаг 6: Тестирование (Product)**

```python
from etalon_sql import load_etalon_sql
import sqlite3
import pandas as pd

etalon = load_etalon_sql()
conn = sqlite3.connect("bank_data.db")

# Проверяем первый корректный вопрос
test = etalon["correct"][0]
print(f"Вопрос: {test['question']}")
print(f"Ожидаемый SQL: {test['sql']}")

# Выполняем SQL
df = pd.read_sql_query(test["sql"], conn)
print(f"Получено строк: {len(df)}")
print(f"Ожидалось: {test['expected_rows']}")

conn.close()
```

---

## 6. Как использовать каждую роль

### LLM-инженер (п.4)

**Что нужно:** Словарь метаданных для промпта.

```python
from dictionary import load_dictionary, dictionary_to_prompt

dict_data = load_dictionary()
schema_text = dictionary_to_prompt(dict_data)

# Вставить в системный промпт
SYSTEM_PROMPT = f"""
Ты — SQL-агент.
Схема данных:
{schema_text}
"""
```

**Что нужно:** Эталонные SQL для проверки промпта.

```python
from etalon_sql import load_etalon_sql

etalon = load_etalon_sql()

for test in etalon["correct"][:3]:  # Первые 3 теста
    print(f"Вопрос: {test['question']}")
    print(f"Ожидаемый SQL: {test['sql']}")
    print("---")
```

### Product (п.1)

**Что нужно:** Эталонные SQL для приёмки.

```python
from etalon_sql import load_etalon_sql

etalon = load_etalon_sql()

print(f"Всего тестов: {len(etalon['correct']) + len(etalon['ambiguous']) + len(etalon['invalid'])}")
print(f"Корректных: {len(etalon['correct'])}")
print(f"Неоднозначных: {len(etalon['ambiguous'])}")
print(f"Некорректных: {len(etalon['invalid'])}")

# Проверить все корректные запросы
import sqlite3
import pandas as pd

conn = sqlite3.connect("bank_data.db")
passed = 0

for test in etalon["correct"]:
    try:
        df = pd.read_sql_query(test["sql"], conn)
        passed += 1
        print(f"✅ {test['question']}: {len(df)} строк")
    except Exception as e:
        print(f"❌ {test['question']}: {e}")

print(f"\nПройдено: {passed}/{len(etalon['correct'])}")
conn.close()
```

### Frontend (п.5)

**Что нужно:** Профилирование для отображения информации о данных.

```python
from profiler import profile_data, format_profile_report

profile = profile_data()
report = format_profile_report(profile)

# Показать в Streamlit
import streamlit as st

st.text_area("Профиль данных", report, height=400)
```

**Что нужно:** Валидация для отображения ошибок.

```python
from validator import validate_data

validation = validate_data()

if not validation["valid"]:
    st.error("Критические проблемы:")
    for issue in validation["issues"]:
        st.error(issue)

if validation["warnings"]:
    st.warning("Предупреждения:")
    for warning in validation["warnings"]:
        st.warning(warning)
```

---

## 7. Артефакты (что получается на выходе)

### `bank_data.db`
- **Что это:** База данных SQLite
- **Содержит:** Таблицу `loans` с 500 строками
- **Размер:** ~50 КБ
- **Как использовать:** `sqlite3.connect("bank_data.db")`

### `data_dictionary.json`
- **Что это:** Описание полей таблицы
- **Содержит:** Названия колонок, описания, единицы измерения, формулы
- **Размер:** ~2 КБ
- **Как использовать:** `from dictionary import load_dictionary`

### `etalon_sql.json`
- **Что это:** Тестовые сценарии
- **Содержит:** 20 вопросов (12 корректных + 4 неоднозначных + 4 некорректных)
- **Размер:** ~5 КБ
- **Как использовать:** `from etalon_sql import load_etalon_sql`

---

## 8. Чек-лист для команды

### Data-инженер (вы)
- [x] Создать `generate_data.py` — генерация данных
- [x] Создать `data_loader.py` — загрузка XLSX/CSV
- [x] Создать `profiler.py` — профилирование
- [x] Создать `validator.py` — валидация
- [x] Создать `dictionary.py` — словарь метаданных
- [x] Создать `etalon_sql.py` — тестовые сценарии
- [x] Запустить инициализацию — создать `bank_data.db`, `data_dictionary.json`, `etalon_sql.json`
- [ ] Протестировать все 12 корректных SQL-запросов
- [ ] Отдать артефакты команде

### LLM-инженер
- [ ] Получить `data_dictionary.json`
- [ ] Использовать `dictionary_to_prompt()` для системного промпта
- [ ] Получить `etalon_sql.json`
- [ ] Протестировать промпт на 12 корректных вопросах
- [ ] Проверить, что LLM генерирует правильный SQL

### Product
- [ ] Получить `etalon_sql.json`
- [ ] Проверить все 20 тестовых сценариев
- [ ] Зафиксировать результаты приёмки

### Frontend
- [ ] Получить `bank_data.db`
- [ ] Использовать `profiler.py` для отображения информации о данных
- [ ] Использовать `validator.py` для отображения ошибок
- [ ] Построить графики на основе данных из БД

---

## 9. Часто задаваемые вопросы

### Q: Нужно ли каждый раз запускать инициализацию?
**A:** Нет. Один раз создали файлы — и они остаются. Перезапускать нужно только если изменили структуру данных.

### Q: Что делать, если LLM генерирует неправильный SQL?
**A:** Проверить промпт — возможно, нужно добавить больше примеров из `etalon_sql.json`. Также убедиться, что словарь метаданных полный.

### Q: Можно ли добавить новые колонки в таблицу?
**A:** Да, но нужно обновить:
1. `generate_data.py` — добавить генерацию новой колонки
2. `dictionary.py` — добавить описание новой колонки
3. `validator.py` — добавить проверку новой колонки
4. Перезапустить инициализацию

### Q: Что делать, если XLSX файл не загружается?
**A:** Проверить:
1. Формат файла (должен быть .xlsx или .csv)
2. Названия колонок (должны совпадать с ожидаемыми)
3. Типы данных (числа должны быть числами, даты — датами)

### Q: Как добавить новые тестовые сценарии?
**A:** Отредактировать `etalon_sql.py` — добавить новый объект в список `correct`, `ambiguous` или `invalid`. Затем запустить `save_etalon_sql()`.

---

## 10. Контакты и поддержка

Если возникли вопросы по модулю данных — обращайтесь к Data-инженеру (вы).

**Быстрые ссылки:**
- Инициализация: `python generate_data.py`
- Тестирование SQL: см. раздел 6 (Product)
- Использование словаря: см. раздел 6 (LLM-инженер)