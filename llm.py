from dotenv import load_dotenv
import os

load_dotenv()

api_key = os.getenv("API_KEY_2")

from langchain_google_genai import ChatGoogleGenerativeAI

os.environ["GEMINI_API_KEY"] = api_key

llm = ChatGoogleGenerativeAI(
    model="gemini-3.5-flash-lite", # быстрая актуальная модель
    timeout=30,               # ограничение ожидания в секундах
    max_retries=2             # количество повторных попыток при сбое сети
)

invoke = llm.invoke("Привет! Объясни, что такое LangChain.")
print(invoke.text())

