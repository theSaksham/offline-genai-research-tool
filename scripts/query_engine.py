from langchain_ollama import OllamaLLM
from langchain_community.utilities import SQLDatabase
from dotenv import load_dotenv
import os
import re

load_dotenv()

llm = OllamaLLM(
    # model="mistral",
    model="protein-assistant",
    base_url="http://localhost:11434",
    temperature=0.1
)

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
    sample_rows_in_table_info=1
)

SCHEMA = """
Table: proteins
Columns:
- entry_name VARCHAR   : Unique protein ID e.g. TP53_HUMAN
- protein_name TEXT    : Full protein name
- gene_names TEXT      : Gene names e.g. 'TP53', 'BRCA1 FANCS', 'EGFR ERBB ERBB1'
- organism VARCHAR     : e.g. 'Homo sapiens (Human)'
- length INTEGER       : Amino acid count
- function_cc TEXT     : Functional description
- subcellular_location TEXT : Where in the cell
- ec_number VARCHAR    : Enzyme Commission number
- catalytic_activity TEXT
- pathway TEXT
- cofactor TEXT
- dna_binding TEXT

IMPORTANT RULES:
- gene_names contains space-separated genes e.g. 'BRCA1 FANCS' or 'EGFR ERBB1'
- NEVER use SPLIT_TO_ARRAY or any array functions — they do not exist
- To match a gene name in any position always use ALL FOUR conditions combined with OR:
  (gene_names = 'GENENAME' OR gene_names ILIKE 'GENENAME %' OR gene_names ILIKE '% GENENAME %' OR gene_names ILIKE '% GENENAME')
- Always use LIMIT 10
- Use ILIKE for text searches
- Return ONLY the SQL query, no explanation, no backticks, no markdown

"""

def extract_sql(text: str) -> str:
    text = text.replace('`', '').strip()
    text = re.sub(r'^sql\s*', '', text, flags=re.IGNORECASE)
    # Fix semicolon before LIMIT
    text = re.sub(r';\s*LIMIT', ' LIMIT', text, flags=re.IGNORECASE)
    lines = [l.strip() for l in text.split('\n') if l.strip()]
    sql_lines = []
    for line in lines:
        if line.upper().startswith(('SELECT', 'WITH')) or sql_lines:
            sql_lines.append(line)
            if line.rstrip().endswith(';'):
                break
    result = ' '.join(sql_lines).strip()
    if not result.endswith(';'):
        result += ';'
    return result

def generate_sql(question: str) -> str:
    prompt = f"""Given this database schema:
{SCHEMA}

Generate a PostgreSQL SELECT query to answer this question:
{question}

CRITICAL: 
- Never use SPLIT_TO_ARRAY or array functions
- For gene searches always use all 4 ILIKE patterns combined with OR
- No backticks, no markdown, just plain SQL

Return ONLY the SQL query."""
    
    response = llm.invoke(prompt)
    return extract_sql(response)

def generate_answer(question: str, sql: str, result: str) -> str:
    prompt = f"""You are a protein biology expert.

Question asked: {question}
SQL executed: {sql}
Database result: {result[:2000]}

Give a clear, scientific answer based on the database result.
If result is empty, say the data is not available.
Be concise."""
    
    return llm.invoke(prompt)

def ask(question: str):
    print(f"\nQuestion: {question}")
    print("-" * 50)
    
    sql = generate_sql(question)
    print(f"SQL: {sql}")
    
    try:
        result = db.run(sql)
        print(f"Result: {str(result)[:200]}...")
    except Exception as e:
        result = f"Query failed: {str(e)}"
        print(f"Error: {result}")
    
    answer = generate_answer(question, sql, str(result))
    print(f"\nAnswer: {answer}")
    return answer

if __name__ == "__main__":
    questions = [
        "What is the function of TP53?",
        "What proteins are associated with the BRCA1 gene?",
        "What is the subcellular location of EGFR?",
    ]

    for q in questions:
        ask(q)
        print("\n" + "-"*20 + "\n")
