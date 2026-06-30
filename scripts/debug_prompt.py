from langchain_community.llms import Ollama
from langchain_community.utilities import SQLDatabase
from langchain_community.agent_toolkits.sql.toolkit import SQLDatabaseToolkit
from dotenv import load_dotenv
import os

load_dotenv()

# llm = Ollama(model="mistral", base_url="http://localhost:11434")
llm = Ollama(model="protein-assistant", base_url="http://localhost:11434")

db_url = (
    f"postgresql+psycopg2://"
    f"{os.getenv('DB_USER')}:"
    f"@{os.getenv('DB_HOST')}:"
    f"{os.getenv('DB_PORT')}/"
    f"{os.getenv('DB_NAME')}"
)

db = SQLDatabase.from_uri(
    db_url,
    include_tables=["proteins"],
    sample_rows_in_table_info=2
)

toolkit = SQLDatabaseToolkit(db=db, llm=llm)

print("SCHEMA INFO SENT TO LLM")
print(db.table_info)
print(f"\nCHARACTER COUNT: {len(db.table_info)}")
