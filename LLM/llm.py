from dotenv import load_dotenv
import os
import json 
import datetime

load_dotenv()

api_key = os.getenv("API_KEY_2")


#пользователь передал task
TASK = "Напиши SQL запрос для создания таблицы"



from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

os.environ["GEMINI_API_KEY"] = api_key

llm = ChatGoogleGenerativeAI(
    model="gemini-3.5-flash-lite", # быстрая актуальная модель
    timeout=30,               # ограничение ожидания в секундах
    max_retries=2             # количество повторных попыток при сбое сети
)


with open("test.json") as j:
   data = json.load(j)

prompt = ChatPromptTemplate.from_messages([
    ("system", "Ты аналитик. Отвечай строго на основе переданного JSON-контекста. Не придумывай факты, которых нет в данных.На ответ пользователь ожидает только кокнретный SQL запрос на языке sql,ничего больше"),
    ("user", "Контекст (JSON):\n{context}\n\nЗадача: {task}")
])

chain = prompt | llm | StrOutputParser()

result = chain.invoke({
    "context": json.dumps(data["message"][-5::], ensure_ascii=False, indent=2),
    "task": TASK
})

print(result)

new_context = {
   "number":data["message"][-1]["number"]+1,
   "create_at": datetime.now() ,
   "text_request" : TASK,
   "answer_llm": result.content
}


data["message"].append(new_context)
with open("test.json",mode="w") as j:
   json.dump(data,j)