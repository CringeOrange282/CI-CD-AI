from dotenv import load_dotenv
import os
import json 
from datetime import datetime
from data_module.sql_validator import validate_sql
load_dotenv()

api_key = os.getenv("API_KEY_2")


#пользователь передал task
TASK = "Напиши выборку данных по всем полям"

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

os.environ["GEMINI_API_KEY"] = api_key

llm = ChatGoogleGenerativeAI(
    model="gemini-3.5-flash-lite", # быстрая актуальная модель
    timeout=30,               # ограничение ожидания в секундах
    max_retries=2             # количество повторных попыток при сбое сети
)


with open("test.json",mode='r',encoding="utf-8") as j:
   data = json.load(j)


with open("data_module/data_dictionary.json",mode='r',encoding="utf-8") as j:
   data_table = json.load(j)


prompt = ChatPromptTemplate.from_messages([
    ("system", "Ты аналитик. Отвечай строго на основе переданного JSON-контекста. Не придумывай факты, которых нет в данных.На ответ пользователь ожидает только кокнретный SQL запрос на языке sql,основанный на нашей таблице"),
    ("user", "Контекст (JSON):\n{context}\n\nЗадача: {task}\n\nНаша таблица описана здесь:{table}")
])

chain = prompt | llm | StrOutputParser()

result = chain.invoke({
    "context": json.dumps(data["message"][-5::], ensure_ascii=False, indent=2),
    "task": TASK,
    "table": json.dumps(data_table,ensure_ascii=False,indent=2)
})

print(result)

new_context = {
   "number":int(data["message"][-1]["number"])+1,
   "create_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S") ,
   "text_request" : TASK,
   "answer_llm": str(result)
}


data["message"].append(new_context)
with open("test.json",mode="w",encoding="utf-8") as j:
   json.dump(data,j)

print(validate_sql(str(result)))

