import psycopg2
import os
from dotenv import load_dotenv

load_dotenv()

conn = psycopg2.connect(
    dbname=os.getenv("DB_NAME"),
    user=os.getenv("DB_USER"),
    host=os.getenv("DB_HOST"),
    port=os.getenv("DB_PORT")
)
print("PostgreSQL connected")
conn.close()

# Test Ollama
import requests
response = requests.get("http://localhost:11434")
print("Ollama running")

print("\nSystem Ready")
