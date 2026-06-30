import time
# from langchain_community.llms import Ollama
from langchain_ollama import OllamaLLM
from langchain_community.utilities import SQLDatabase
from langchain_community.agent_toolkits.sql.toolkit import SQLDatabaseToolkit
from dotenv import load_dotenv
import os

load_dotenv()

db_url = (
    f"postgresql+psycopg2://"
    f"{os.getenv('DB_USER')}:"
    f"@{os.getenv('DB_HOST')}:"
    f"{os.getenv('DB_PORT')}/"
    f"{os.getenv('DB_NAME')}"
)

timings = {}

t = time.time()
# llm = Ollama(model="mistral-protein", base_url="http://localhost:11434", temperature=0.1)
# llm = OllamaLLM(model="mistral", base_url="http://localhost:11434", temperature=0.1)
llm = OllamaLLM(model="protein-assistant", base_url="http://localhost:11434", temperature=0.1)

timings['llm_load'] = time.time() - t

t = time.time()
db = SQLDatabase.from_uri(db_url, include_tables=["proteins"])
timings['db_connect'] = time.time() - t

t = time.time()
result = db.run("SELECT entry_name FROM proteins LIMIT 1")
timings['db_first_query'] = time.time() - t

t = time.time()
result = db.run("SELECT entry_name FROM proteins LIMIT 1")
timings['db_second_query'] = time.time() - t

t = time.time()
llm.invoke("What is TP53?")
timings['llm_first_inference'] = time.time() - t

t = time.time()
llm.invoke("What is TP53?")
timings['llm_second_inference'] = time.time() - t

print("\nTIMING BREAKDOWN")
for key, val in timings.items():
    print(f"{key:<25} {val:.2f}s")

print(f"\nTotal cold start: {sum(timings.values()):.2f}s")
