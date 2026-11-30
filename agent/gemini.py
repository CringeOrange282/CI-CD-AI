import json
import os
import shlex
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from .contracts import (
    Clarification, ConversationTurn, FinalAnswer, ModelAction, ModelError, ModelReply,
    ModelUsage, ReportSpec, ToolCall, ToolMessage, ToolSpec,
)


DEFAULT_MODEL = "gemini-3.5-flash-lite"
API_URL = "https://generativelanguage.googleapis.com/v1beta/models"
SETTINGS = {"GEMINI_API_KEY", "API_KEY_2", "GEMINI_MODEL"}
INSTRUCTIONS = (
    "Ты аналитик учебной базы SQLite. Используй conversation для понимания ссылок на предыдущие "
    "вопросы и ответы. В history находятся результаты инструментов для текущего вопроса. "
    "Для нового расчёта сначала вызови get_data_dictionary, затем передай один SQL-запрос чтения "
    "в query_data. При уточнении сохрани относящиеся к вопросу условия предыдущего расчёта. "
    "После успешного расчёта ответь кратко на языке вопроса, используя значения из таблицы результата. "
    "Перед расчётом задай короткий уточняющий вопрос через clarification, если метрика, период "
    "или разрез существенно неоднозначны. При дефекте данных попроси исправить источник. "
    "Считай числа через SQL. Указывай неподтверждённые объяснения как гипотезы. "
    "Сравнивай денежные суммы в одной валюте или группируй по валюте. Если результат обрезан, "
    "учти это в ответе. Для таблицы добавь report с заголовком, фактическим периодом и фильтрами, "
    "единицей, формулой и подходящим chart. Для x и y используй точные имена колонок из SQL. "
    "Для вызова инструмента укажи purpose — короткую цель действия. "
    "На каждом шаге верни один вызов инструмента, уточнение или финальный ответ."
)


class GeminiAdapter:
    def __init__(self, api_key: str, model: str = DEFAULT_MODEL):
        self._api_key = api_key
        self._model = model

    @classmethod
    def from_env(cls, dotenv_path: Path = Path(".env")) -> "GeminiAdapter":
        settings = _read_dotenv(dotenv_path)
        api_key = (
            os.getenv("GEMINI_API_KEY") or os.getenv("API_KEY_2")
            or settings.get("GEMINI_API_KEY") or settings.get("API_KEY_2")
        )
        if not api_key:
            raise ModelError("Укажи GEMINI_API_KEY или API_KEY_2 для запуска с Gemini.")
        model = os.getenv("GEMINI_MODEL") or settings.get("GEMINI_MODEL") or DEFAULT_MODEL
        return cls(api_key, model)

    def respond(
        self,
        question: str,
        history: Sequence[ToolMessage],
        tools: Sequence[ToolSpec],
        *,
        conversation: Sequence[ConversationTurn] = (),
    ) -> ModelReply:
        context = {
            "question": question,
            "history": [asdict(message) for message in history],
            "conversation": [
                {
                    "question": turn.question,
                    "answer": turn.result.text,
                    "status": turn.result.status,
                    "sql": [
                        entry.call.arguments["sql"]
                        for entry in turn.result.trace
                        if entry.call.name == "query_data" and entry.error is None
                    ],
                }
                for turn in conversation
            ],
        }
        payload = {
            "systemInstruction": {"parts": [{"text": INSTRUCTIONS}]},
            "contents": [{"role": "user", "parts": [{"text": json.dumps(context, ensure_ascii=False)}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": _action_schema(tools),
            },
        }
        request = Request(
            f"{API_URL}/{quote(self._model, safe='')}:generateContent",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        request.add_unredirected_header("X-Goog-Api-Key", self._api_key)

        try:
            with urlopen(request, timeout=30) as response:
                result = json.load(response)
        except HTTPError as error:
            error.close()
            raise ModelError(f"Gemini API вернул HTTP {error.code}.") from error
        except OSError as error:
            raise ModelError("Не удалось связаться с Gemini API.") from error
        except ValueError as error:
            raise ModelError("Gemini API вернул некорректный JSON.") from error

        action = _read_action(result)
        metadata = result.get("usageMetadata") or {}
        return ModelReply(action, ModelUsage(
            input_tokens=metadata.get("promptTokenCount"), output_tokens=metadata.get("candidatesTokenCount"),
            total_tokens=metadata.get("totalTokenCount"),
        ))


def _action_schema(tools: Sequence[ToolSpec]) -> dict:
    report_schema = {
        "type": "object",
        "properties": {
            **{key: {"type": "string"} for key in ("title", "period", "filters", "unit", "formula", "x", "y")},
            "chart": {"type": "string", "enum": ["auto", "bar", "line", "scatter", "table"]},
        },
        "additionalProperties": False,
    }
    actions = [{
        "type": "object",
        "properties": {"text": {"type": "string", "description": "Финальный ответ пользователю."},
                       "report": report_schema},
        "required": ["text"],
        "additionalProperties": False,
    }]
    for tool in tools:
        parameters = {
            name: {"type": "string", "description": description}
            for name, description in tool.string_arguments.items()
        }
        actions.append({
            "type": "object",
            "properties": {
                "name": {"type": "string", "enum": [tool.name], "description": tool.description},
                "purpose": {"type": "string", "description": "Цель вызова инструмента."},
                "arguments": {
                    "type": "object",
                    "properties": parameters,
                    "required": list(parameters),
                    "additionalProperties": False,
                },
            },
            "required": ["name", "arguments"],
            "additionalProperties": False,
        })
    actions.append({"type": "object", "properties": {"clarification": {"type": "string"}},
                    "required": ["clarification"], "additionalProperties": False})
    return {"anyOf": actions}


def _read_action(result: dict) -> ModelAction:
    try:
        parts = result["candidates"][0]["content"]["parts"]
        text = "".join(part["text"] for part in parts if "text" in part and not part.get("thought"))
        action = json.loads(text)
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise ModelError("Gemini вернул неполный ответ или неверный JSON действия.") from error

    if isinstance(action, dict):
        if action.keys() in ({"name", "arguments"}, {"name", "arguments", "purpose"}) and (
            isinstance(action["name"], str) and isinstance(action["arguments"], dict)
            and isinstance(action.get("purpose", ""), str)
        ):
            return ToolCall(action["name"], action["arguments"], action.get("purpose", ""))
        if action.keys() in ({"text"}, {"text", "report"}) and _has_text(action["text"]):
            report = action.get("report")
            if report is None:
                return FinalAnswer(action["text"])
            if (isinstance(report, dict) and report.keys() <= ReportSpec.__dataclass_fields__.keys()
                and all(isinstance(value, str) for value in report.values())
                and report.get("chart", "auto") in {"auto", "bar", "line", "scatter", "table"}):
                return FinalAnswer(action["text"], ReportSpec(**report))
        if action.keys() == {"clarification"} and _has_text(action["clarification"]):
            return Clarification(action["clarification"])
    raise ModelError("Gemini вернул действие с неверными полями.")


def _has_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _read_dotenv(path: Path) -> dict[str, str]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeError) as error:
        raise ModelError("Не удалось прочитать настройки Gemini из .env.") from error

    settings = {}
    for line in lines:
        name, separator, value = line.strip().removeprefix("export ").partition("=")
        name = name.strip()
        if separator and name in SETTINGS:
            try:
                tokens = shlex.split(value, comments=True)
            except ValueError as error:
                raise ModelError(f"Некорректное значение {name} в .env.") from error
            if len(tokens) > 1:
                raise ModelError(f"Некорректное значение {name} в .env.")
            settings[name] = tokens[0] if tokens else ""
    return settings
