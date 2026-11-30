from dotenv import load_dotenv
import os
import json 
from datetime import datetime
# from data_module.sql_validator import validate_sql
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

load_dotenv()
api_key = os.getenv("API_KEY_2")
os.environ["GEMINI_API_KEY"] = api_key
prompt = ChatPromptTemplate.from_messages([
    ("system", "Ты аналитик. Отвечай на основе переданного JSON-контекста. Не придумывай факты, которых нет в данных.На ответ пользователь ожидает SQL запрос на языке sql,основанный на нашей таблице или если запрос не имеет отношение к sql,то данные,которые просит пользователь"),
    ("user", "Контекст (JSON):\n{context}\n\nЗадача: {task}\n\nНаша таблица описана здесь:{table}")
])
llm = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite",timeout=30,max_retries=2)


class LLM:
   def processing(self,task:str):
      with open("LLM/test.json",mode='r',encoding="utf-8") as j:
         data = json.load(j)
      with open("data_module/data_dictionary.json",mode='r',encoding="utf-8") as j:
         data_table = json.load(j)

      chain = prompt | llm | StrOutputParser()

      result = chain.invoke({
         "context": json.dumps(data["message"][-5::], ensure_ascii=False, indent=2),
         "task": task,
         "table": json.dumps(data_table,ensure_ascii=False,indent=2)
      })

      new_context = {
         "number":int(data["message"][-1]["number"])+1,
         "create_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S") ,
         "text_request" : task,
         "answer_llm": str(result)
      }
      data["message"].append(new_context)
      with open("LLM/test.json",mode="w",encoding="utf-8") as j:
         json.dump(data,j)

      return str(result)


# ai = LLM()
# res = ai.processing("Какой курс доллара былна 13.10.26")
# print(res)
