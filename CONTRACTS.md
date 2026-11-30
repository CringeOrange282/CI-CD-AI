# Контракты модулей дата-агента

Версия контрактов: **0.1**. Документ соответствует Python-коду в `contracts/` из архива `agent_contracts_ru.zip`.

## 1. Назначение и общие правила

Контракты определяют структуры данных и интерфейсы взаимодействия модулей, чтобы команда могла разрабатывать их параллельно.

- DTO описываются через Pydantic v2 (`BaseModel`), интерфейсы — через `typing.Protocol`.
- Архитектура — модульный монолит на Python 3.11+ со Streamlit. Внутренний REST API не используется.
- Harness управляет исполнением; LangChain используется внутри LLM-адаптера для получения структурированного плана. Модель не исполняет инструменты самостоятельно.
- На один запрос выбирается один набор данных, который может содержать несколько таблиц.
- `user_id` берётся из доверенной сессии; сервисы проверяют принадлежность ресурсов пользователю.
- Общие контракты не зависят от Streamlit, LangChain или конкретной БД.

## 2. Схема взаимодействия

```mermaid
flowchart TD
    UI[Streamlit] -->|AgentRequest| H[Harness]
    H -->|load / save| M[Memory]
    H -->|get_metadata| D[DataService]
    H -->|AgentContext| L[LangChain LLM Adapter]
    L -->|LLMResult / AgentPlan| H
    H -->|ToolCall + AgentRequest| T[ToolRegistry]
    T -->|SqlArgs + trusted IDs| S[SqlTool]
    S -->|ToolResult / QueryResult| T
    T -->|ToolResult| H
    H -->|ReportSpec + QueryResult| R[Reporting]
    R -->|Report| H
    H -->|AgentResponse| UI
    H -.->|TraceEvent| O[Trace]
    UI -->|Загрузка / словарь| D
    UI -->|Отчёты / экспорт / BI| R
    UI -->|Просмотр журнала| O
```

UI также напрямую вызывает `Memory` для создания и выбора чатов. Все стрелки внутри приложения — вызовы Python-методов, а не HTTP-запросы.

## 3. DTO: структуры передаваемых данных

Обозначения: `T | None` — допускается отсутствие значения; `[]` и `{}` — пустые коллекции по умолчанию, если это явно указано. Поля без значения по умолчанию обязательны.

### 3.1. `contracts/agent.py` — управляющий цикл

#### `AgentRequest` — UI → Harness

| Поле | Тип | Назначение |
| --- | --- | --- |
| `user_id` | `str` | Идентификатор пользователя из доверенной сессии |
| `chat_id` | `str` | Идентификатор диалога |
| `dataset_id` | `str` | Выбранный набор данных |
| `message` | `str` | Текст запроса |

Все четыре строки обязательны и должны содержать не менее одного символа.

#### `AgentContext` — Harness → LLM

| Поле | Тип | Назначение |
| --- | --- | --- |
| `message` | `str` | Текущий запрос |
| `dataset` | `DatasetMetadata` | Схема, метрики и качество данных |
| `state` | `ChatState` | История и состояние диалога |
| `errors` | `list[str] = []` | Безопасные описания исправимых ошибок предыдущей попытки |

#### `AgentPlan` — структурированный план LLM

| Поле | Тип | Назначение |
| --- | --- | --- |
| `action` | `Literal['execute', 'clarify', 'reject']` | Следующее действие |
| `steps` | `list[str] = []` | Краткое описание плана |
| `tool_call` | `ToolCall \| None = None` | Предложенный вызов инструмента |
| `report_spec` | `ReportSpec \| None = None` | Требования к отчёту |
| `analysis` | `AnalysisState \| None = None` | Предлагаемое состояние анализа |
| `message` | `str \| None = None` | Уточняющий вопрос или причина отказа |

Правила валидации:

- `execute`: обязательны `tool_call` и `report_spec`.
- `clarify` / `reject`: обязательно непустое `message`; `tool_call`, `report_spec`, `analysis` отсутствуют.
- Дополнительные поля запрещены (`extra='forbid'`).
- План не является исполняемым кодом и не даёт разрешения на выполнение SQL.

#### `LLMResult` — LLM-адаптер → Harness

| Поле | Тип | Назначение |
| --- | --- | --- |
| `plan` | `AgentPlan` | Провалидированный план |
| `duration_ms` | `float` | Длительность вызова, ≥ 0 |
| `input_tokens` | `int \| None = None` | Входные токены, ≥ 0 |
| `output_tokens` | `int \| None = None` | Выходные токены, ≥ 0 |

#### `AgentResponse` — Harness → UI

| Поле | Тип | Назначение |
| --- | --- | --- |
| `status` | `Literal['success', 'clarification', 'rejected', 'error']` | Итог выполнения |
| `message` | `str` | Сообщение пользователю |
| `trace_id` | `str` | Идентификатор трассировки |
| `report` | `Report \| None = None` | Сформированный отчёт |
| `sql` | `str \| None = None` | SQL для отображения, если применимо |

`report` обязателен только при `success` и запрещён при остальных статусах. `clarification` означает завершение текущего вызова и ожидание нового сообщения пользователя, а не блокировку потока исполнения.

### 3.2. `contracts/tools.py` — инструменты

| DTO | Поля | Назначение |
| --- | --- | --- |
| `SqlArgs` | `sql: str` | Непустая строка SQL |
| `ToolCall` | `name: Literal['execute_sql']`, `arguments: SqlArgs` | Запрошенный инструмент |
| `ToolResult` | `status: Literal['success', 'rejected', 'error']`, `data: QueryResult \| None = None`, `error: str \| None = None`, `retryable: bool = False` | Результат исполнения |

`SqlArgs` и `ToolCall` запрещают дополнительные поля. В частности, модель не может передать собственный `user_id` или `dataset_id`.

| Статус `ToolResult` | `data` | `error` | `retryable` |
| --- | --- | --- | --- |
| `success` | Обязателен | Нет сообщения об ошибке | `False` |
| `rejected` | `None` | Обязателен | `False` |
| `error` | `None` | Обязателен | `True` только для исправимой ошибки, иначе `False` |

Пустой набор строк — допустимый успешный результат, а не автоматически ошибка.

### 3.3. `contracts/data.py` — данные

| DTO | Поля | Назначение |
| --- | --- | --- |
| `ColumnMetadata` | `name: str`, `data_type: str`, `description: str = ''`, `unit: str \| None = None` | Описание столбца |
| `Metric` | `name: str`, `formula: str`, `unit: str`, `description: str = ''` | Бизнес-метрика и формула |
| `TableMetadata` | `name: str`, `row_count: int`, `columns: list[ColumnMetadata]`, `null_counts: dict[str, int] = {}`, `duplicate_count: int = 0` | Схема и профиль таблицы |
| `DatasetMetadata` | `dataset_id: str`, `source: str`, `tables: list[TableMetadata]`, `metrics: list[Metric] = []`, `critical_errors: list[str] = []` | Карточка набора данных |
| `QueryResult` | `columns: list[str]`, `rows: list[list[Cell]]`, `row_count: int` | Фактический результат SQL |

`Cell = str | int | float | bool | None`. Даты нормализуются модулем данных в строки ISO.

`QueryResult.row_count` равен длине `rows`; длина каждой строки равна количеству `columns`. Число строк и дубликатов неотрицательно. `null_counts` содержит число пропусков по столбцам. Критичные дефекты из `critical_errors` должны препятствовать неподтверждённым расчётам — обработка относится к реализации, а не к автоматической валидации DTO.

### 3.4. `contracts/memory.py` — память

| DTO | Поля | Назначение |
| --- | --- | --- |
| `ChatMessage` | `role: Literal['user', 'assistant']`, `content: str` | Сообщение в истории |
| `AnalysisState` | `metric: str \| None = None`, `period: str \| None = None`, `filters: list[str] = []`, `group_by: list[str] = []`, `sql: str \| None = None` | Состояние предыдущего анализа |
| `ChatState` | `messages: list[ChatMessage] = []`, `previous_analysis: AnalysisState \| None = None`, `pending_question: str \| None = None` | История и ожидаемое уточнение |

Состояние анализа и ожидаемое уточнение привязаны к `(user_id, chat_id, dataset_id)`. История может охватывать несколько наборов данных, но состояние анализа нельзя переносить между ними без проверки. Неуспешный запрос не перезаписывает последний успешный анализ.

### 3.5. `contracts/reporting.py` — отчёты

| DTO | Поля | Назначение |
| --- | --- | --- |
| `ChartSpec` | `kind: Literal['line', 'bar', 'pie']`, `x: str`, `y: str` | Тип графика и имена столбцов |
| `ReportSpec` | `title: str`, `period: str \| None = None`, `filters: list[str] = []`, `units: dict[str, str] = {}`, `chart: ChartSpec \| None = None` | Спецификация отчёта |
| `Report` | `report_id: str`, `spec: ReportSpec`, `table: QueryResult`, `chart: dict[str, Any] \| None = None`, `summary: str`, `dashboard_url: str \| None = None` | Готовый отчёт |

`chart` в `Report` — JSON-совместимое представление Plotly, не исполняемый объект. Модуль Reporting проверяет наличие нужных столбцов, строит визуализацию и формирует резюме только по фактическому результату SQL. `dashboard_url` заполняется при наличии опубликованного BI-дашборда.

### 3.6. `contracts/trace.py` — трассировка

| Поле `TraceEvent` | Тип | Назначение |
| --- | --- | --- |
| `trace_id` | `str` | Связь с запросом |
| `step` | `str` | Этап выполнения |
| `status` | `Literal['success', 'error', 'rejected', 'info']` | Итог этапа |
| `duration_ms` | `float = 0` | Длительность, ≥ 0 |
| `timestamp` | `datetime` | По умолчанию текущее время UTC |
| `details` | `dict[str, Any] = {}` | Безопасные детали плана, SQL, результата, ошибки |
| `input_tokens` | `int \| None = None` | Входные токены, ≥ 0 |
| `output_tokens` | `int \| None = None` | Выходные токены, ≥ 0 |

Секреты, ключи API и чувствительные технические сведения в журнал не записываются. Трассировка доступна только владельцу запроса.

## 4. Интерфейсы модулей (`contracts/interfaces.py`)

Ниже приведены сигнатуры из действующего кода. Конкретные классы реализуются участниками команды; зависимостями Harness служат эти интерфейсы.

### Agent и LLM

```python
class Agent(Protocol):
    def run(self, request: AgentRequest) -> AgentResponse: ...

class LLM(Protocol):
    def create_plan(self, context: AgentContext,
                    timeout_s: float) -> LLMResult: ...
```

`Agent.run` — публичная точка входа. LLM-адаптер использует `with_structured_output(AgentPlan, include_raw=True)`; учитывает время, токены и ошибки разбора. Конкретный провайдер ещё не выбран.

### DataService

```python
class DataService(Protocol):
    def import_xlsx(self, user_id: str, filename: str,
                    content: bytes) -> DatasetMetadata: ...
    def list_datasets(self, user_id: str) -> list[DatasetMetadata]: ...
    def get_metadata(self, user_id: str,
                     dataset_id: str) -> DatasetMetadata: ...
    def update_metadata(self, user_id: str,
                        metadata: DatasetMetadata) -> DatasetMetadata: ...
```

Отвечает за загрузку, профилирование, карточку данных и сохранение пользовательского словаря. Все операции ограничены ресурсами пользователя.

### Memory

```python
class Memory(Protocol):
    def create_chat(self, user_id: str) -> str: ...
    def list_chats(self, user_id: str) -> list[str]: ...
    def load(self, user_id: str, chat_id: str,
             dataset_id: str) -> ChatState: ...
    def save(self, user_id: str, chat_id: str,
             dataset_id: str, state: ChatState) -> None: ...
```

Отвечает за постоянное хранение и извлечение истории и состояния диалога между сессиями.

### SqlTool и ToolRegistry

```python
class SqlTool(Protocol):
    def execute(self, args: SqlArgs, user_id: str,
                dataset_id: str, timeout_s: float) -> ToolResult: ...

class ToolRegistry(Protocol):
    def execute(self, call: ToolCall, request: AgentRequest,
                timeout_s: float) -> ToolResult: ...
```

Registry проверяет имя и аргументы инструмента, передаёт доверенные идентификаторы и вызывает `SqlTool`. SQL-инструмент проверяет права, допустимые объекты и структуру SQL, использует изолированное read-only соединение, ограничивает длительность и объём результата. Произвольный Python-код модели не исполняется.

### Reporting

```python
class Reporting(Protocol):
    def build(self, request: AgentRequest, spec: ReportSpec,
              result: QueryResult, timeout_s: float) -> Report: ...
    def list_reports(self, user_id: str) -> list[Report]: ...
    def export(self, user_id: str, report_id: str,
               format: Literal['csv', 'xlsx', 'pdf']) -> bytes: ...
    def publish_dashboard(self, user_id: str, report_id: str,
                          timeout_s: float) -> str: ...
```

Отвечает за формирование и хранение отчётов, выгрузку и интеграцию с BI. `publish_dashboard` возвращает строку; конкретное соглашение о её содержимом (URL или внешний ID) необходимо зафиксировать при выборе BI-системы. Экспорт должен соответствовать сохранённому результату расчёта.

### Trace

```python
class Trace(Protocol):
    def start(self, request: AgentRequest) -> str: ...
    def record(self, event: TraceEvent) -> None: ...
    def finish(self, trace_id: str, status: str) -> None: ...
    def get(self, user_id: str, trace_id: str) -> list[TraceEvent]: ...
```

Отвечает за создание идентификатора трассировки, запись этапов, завершение и получение журнала с проверкой доступа.

## 5. Пример сквозного взаимодействия

Условный набор данных `positions`: `month`, `amount`, `currency`. Все значения примера демонстрационные.

**1. Вход агента (`AgentRequest`):**

```json
{
  "user_id": "demo-user",
  "chat_id": "chat-01",
  "dataset_id": "positions-01",
  "message": "Покажи сумму рублевых позиций по месяцам за 2025 год"
}
```

**2. Предложение модели (`AgentPlan`):**

```json
{
  "action": "execute",
  "steps": ["Отобрать позиции в RUB за 2025 год", "Сгруппировать по месяцу", "Суммировать amount"],
  "tool_call": {
    "name": "execute_sql",
    "arguments": {
      "sql": "SELECT month, SUM(amount) AS total FROM positions WHERE currency = 'RUB' AND month >= '2025-01' AND month < '2026-01' GROUP BY month ORDER BY month"
    }
  },
  "report_spec": {
    "title": "Рублевые позиции за 2025 год",
    "period": "2025",
    "filters": ["currency = RUB"],
    "units": {"total": "RUB"},
    "chart": {"kind": "line", "x": "month", "y": "total"}
  },
  "analysis": {
    "metric": "Сумма позиций",
    "period": "2025",
    "filters": ["currency = RUB"],
    "group_by": ["month"]
  }
}
```

Пример предполагает хранение месяца в формате `YYYY-MM` и суммы в рублях для записей RUB; реальные поля, формулы и единицы берутся из карточки данных.

**3. Ответ SQL-инструмента (`ToolResult`):**

```json
{
  "status": "success",
  "data": {
    "columns": ["month", "total"],
    "rows": [["2025-01", 120000], ["2025-02", 150000]],
    "row_count": 2
  },
  "error": null,
  "retryable": false
}
```

**4. Harness вызывает `Reporting.build`, сохраняет состояние и трассировку и возвращает `AgentResponse`:**

```json
{
  "status": "success",
  "message": "Сформирован отчет по двум месяцам, для которых есть данные.",
  "trace_id": "trace-01",
  "report": {
    "report_id": "report-01",
    "spec": {
      "title": "Рублевые позиции за 2025 год",
      "period": "2025",
      "filters": ["currency = RUB"],
      "units": {"total": "RUB"},
      "chart": {"kind": "line", "x": "month", "y": "total"}
    },
    "table": {
      "columns": ["month", "total"],
      "rows": [["2025-01", 120000], ["2025-02", 150000]],
      "row_count": 2
    },
    "chart": null,
    "summary": "Январь: 120000 RUB; февраль: 150000 RUB.",
    "dashboard_url": null
  },
  "sql": "SELECT month, SUM(amount) AS total FROM positions WHERE currency = 'RUB' AND month >= '2025-01' AND month < '2026-01' GROUP BY month ORDER BY month"
}
```

Для компактности график в примере не включён (`chart: null` допустим текущей схемой). В рабочем сценарии Reporting должен сформировать запрошенную визуализацию.

## 6. Правила реализации Harness

1. Начать трассировку и проверить доступ к диалогу и набору данных через сервисы.
2. Загрузить `ChatState` и `DatasetMetadata`, обработать критичные дефекты; сформировать `AgentContext`.
3. Вызвать `LLM.create_plan`, получить `LLMResult` и записать план и метрики.
4. Для `clarify` вернуть `clarification`, для `reject` — `rejected`; SQL не исполнять.
5. Для `execute` передать `ToolCall` в `ToolRegistry`. SQL-инструмент обязан проверить безопасность перед исполнением.
6. При исправимой ошибке передать безопасное описание в `AgentContext.errors` и повторить планирование в рамках лимита. При `rejected` или неисправимой ошибке остановиться.
7. При успехе сформировать отчёт из `QueryResult` и `ReportSpec`. Обновить предыдущий анализ только после успешного результата; использовать фактически исполненный SQL.
8. Сохранить историю и состояние при любом исходе, завершить трассировку и вернуть `AgentResponse`. Не выдавать числовые результаты при неуспешном расчёте.

Рекомендуемые начальные ограничения из README:

| Параметр | Значение |
| --- | --- |
| Попытки планирования | 2 максимум |
| Общий бюджет запроса | 150 с |
| Таймаут LLM | 40 с |
| Таймаут SQL | 10 с |

Каждой ресурсоёмкой операции передаётся оставшееся время с учётом её собственного ограничения. Уточнение пользователя запускает новый вызов `run()`.

## 7. Распределение ответственности

| Направление | Контракты | Результат работы |
| --- | --- | --- |
| Архитектура / интеграция | `contracts/*`, `Trace` | Общие DTO, интерфейсы, сквозной каркас |
| Агентское ядро | `Agent`, `LLM`, `ToolRegistry` | Harness, адаптер LangChain, промпты, диспетчер |
| Данные | `DataService`, `SqlTool` | Импорт, каталог, проверка и исполнение SQL |
| Память | `Memory`, `ChatState` | Постоянное хранение диалогов |
| Отчёты | `Reporting`, `Report` | Таблица, график, BI и экспорт |
| UI | `AgentRequest`, `AgentResponse`, сервисные интерфейсы | Streamlit, загрузка, чат, история, отчёты и журнал |

Сначала согласовать контракты, затем собрать вертикальный срез `UI → Harness → MockLLM → MockTool → Trace`; после этого заменить заглушки реальными модулями. Изменения сигнатур и DTO согласовывать с потребителями контрактов.

## 8. Проверки и открытые вопросы

Проверка существующих тестов контрактов из корня проекта:

```bash
pip install -r requirements.txt
python -m unittest discover -s tests
```

Тесты DTO не заменяют интеграционные проверки безопасности, расчётов и реальной LLM. В текущем архиве реализованы модели, интерфейсы и пример LangChain-адаптера; рабочие Harness, SQL-инструмент, UI и BI ещё отсутствуют.

До интеграции команде необходимо согласовать:

- LLM-провайдера, модель и поддержку структурированного вывода и таймаутов.
- BI-систему и точную семантику результата `publish_dashboard`.
- Типизированные исключения сервисов при отсутствии ресурса, отказе доступа и внутренних ошибках: в v0.1 общий контракт исключений не определён.
- Фактический лимит строк SQL и механизм изоляции пользовательских наборов; эти ограничения не обеспечиваются DTO сами по себе.
- Поведение при сбое сохранения памяти/отчёта/журнала и правила валидации JSON-совместимости и семантики полей отчёта. В текущих моделях эти гарантии не реализованы автоматически.

Источник истины для сигнатур и типов — файлы `contracts/*.py`. Этот документ описывает существующие контракты v0.1 и правила их использования, не изменяя код.
