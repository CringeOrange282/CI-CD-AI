import json
import os
import shlex
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from .contracts import ConversationTurn, FinalAnswer, ModelError, ToolCall, ToolMessage, ToolSpec


DEFAULT_MODEL = "gemini-3.5-flash-lite"
API_URL = "https://generativelanguage.googleapis.com/v1beta/models"
SETTINGS = {"GEMINI_API_KEY", "API_KEY_2", "GEMINI_MODEL"}
INSTRUCTIONS = (
    "Ты аналитик учебной базы SQLite. Используй conversation для понимания ссылок на предыдущие "
    "вопросы и ответы. В history находятся результаты инструментов для текущего вопроса. "
    "Для нового расчёта сначала вызови get_data_dictionary, затем передай один SQL-запрос чтения "
    "в query_data. При уточнении сохрани относящиеся к вопросу условия предыдущего расчёта. "
    "После успешного расчёта ответь кратко на языке вопроса, используя значения из таблицы результата. "
    "Если результат обрезан, учти это в ответе. При ошибке исправь вызов или объясни причину. "
    "На каждом шаге верни один вызов инструмента или финальный текст."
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
    ) -> ToolCall | FinalAnswer:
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

        return _read_action(result)


def _action_schema(tools: Sequence[ToolSpec]) -> dict:
    actions = [{
        "type": "object",
        "properties": {"text": {"type": "string", "description": "Финальный ответ пользователю."}},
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
    return {"anyOf": actions}


def _read_action(result: dict) -> ToolCall | FinalAnswer:
    try:
        parts = result["candidates"][0]["content"]["parts"]
        text = "".join(part["text"] for part in parts if "text" in part and not part.get("thought"))
        action = json.loads(text)
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise ModelError("Gemini вернул неполный ответ или неверный JSON действия.") from error

    if isinstance(action, dict):
        if action.keys() == {"name", "arguments"} and (
            isinstance(action["name"], str) and isinstance(action["arguments"], dict)
        ):
            return ToolCall(action["name"], action["arguments"])
        if action.keys() == {"text"} and isinstance(action["text"], str) and action["text"].strip():
            return FinalAnswer(action["text"])
    raise ModelError("Gemini вернул действие с неверными полями.")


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
