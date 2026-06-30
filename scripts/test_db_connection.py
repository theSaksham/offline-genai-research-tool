from langchain_community.utilities import SQLDatabase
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

db = SQLDatabase.from_uri(db_url, include_tables=["proteins"], sample_rows_in_table_info=2)

print(db.table_info)
