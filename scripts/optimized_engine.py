from langchain_ollama import OllamaLLM
from langchain_community.utilities import SQLDatabase
# from langchain.memory import ConversationBufferWindowMemory
from langchain_community.chat_message_histories import ChatMessageHistory
from langchain_core.chat_history import BaseChatMessageHistory
from dotenv import load_dotenv
import os
import re
import time

load_dotenv()

# llm = OllamaLLM(model="mistral", base_url="http://localhost:11434", temperature=0.1, num_ctx=4096, num_predict=512)
llm = OllamaLLM(model="protein-assistant", base_url="http://localhost:11434", temperature=0.1, num_ctx=4096, num_predict=512)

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
    sample_rows_in_table_info=1,
    max_string_length=100
)

# memory = ConversationBufferWindowMemory(k=3, return_messages=True)

class SimpleMemory:
    def __init__(self, k=3):
        self.k = k
        self.history = []

    def add(self, question: str, answer: str):
        self.history.append((question, answer))
        if len(self.history) > self.k:
            self.history.pop(0)

    def get_context(self) -> str:
        if not self.history:
            return ""
        lines = []
        for q, a in self.history:
            lines.append(f"Q: {q}\nA: {a[:200]}")
        return "\n".join(lines)

    def clear(self):
        self.history = []

memory = SimpleMemory(k=3)

SCHEMA = """
Table: proteins
Columns:
- entry_name VARCHAR   : Unique protein ID e.g. TP53_HUMAN
- protein_name TEXT    : Full protein name
- gene_names TEXT      : Space-separated gene names e.g. 'BRCA1 RNF53'
- organism VARCHAR     : e.g. 'Homo sapiens (Human)'
- length INTEGER       : Amino acid count
- function_cc TEXT     : Functional description
- subcellular_location TEXT : Where in the cell
- ec_number VARCHAR    : Enzyme Commission number
- catalytic_activity TEXT
- pathway TEXT
- cofactor TEXT
- dna_binding TEXT

RULES:
- NEVER use SPLIT_TO_ARRAY or array functions
- Gene search: (gene_names = 'X' OR gene_names ILIKE 'X %' OR gene_names ILIKE '% X %' OR gene_names ILIKE '% X')
- Always LIMIT 10
- Return ONLY plain SQL, no backticks, no markdown
"""

def route_query(question: str) -> str:
    q = question.lower()
    if any(w in q for w in ["how many", "count", "total"]):
        return "COUNTING QUERY - use SELECT COUNT(*): " + question
    if any(w in q for w in ["list", "show all", "which proteins"]):
        return "LIST QUERY - return entry_name and protein_name: " + question
    if any(w in q for w in ["located", "location", "where is", "where are"]):
        return "LOCATION QUERY - search subcellular_location column: " + question
    if "pathway" in q:
        return "PATHWAY QUERY - search pathway column: " + question
    return question

def extract_sql(text: str) -> str:
    text = text.replace('`', '').strip()
    text = re.sub(r'^sql\s*', '', text, flags=re.IGNORECASE)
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

Generate a PostgreSQL SELECT query to answer:
{question}

Return ONLY plain SQL. No explanation. No backticks. No markdown."""
    return extract_sql(llm.invoke(prompt))

def generate_answer(question: str, sql: str, result: str) -> str:
    history = memory.get_context()
    prompt = f"""You are a protein biology expert.
{f'Previous context:{chr(10)}{history}' if history else ''}

Question: {question}
SQL executed: {sql}
Database result: {result[:2000]}

Give a clear, scientific answer. If result is empty, say data is not available. Be concise."""
    return llm.invoke(prompt)

def ask(self, question: str) -> str:
    start = time.time()

    cached = self.cache.get(question)
    if cached:
        logger.info(f"Cache hit for: {question[:50]}")
        log_query(question, cached, time.time() - start, cache_hit=True)
        return f"[Cached] {cached}"

    sql = self.optimizer.generate_sql(question)

    try:
        result = self.db.run(sql)
    except Exception as e:
        result = f"Query failed: {str(e)}"

    try:
        answer = self.llm.invoke(
            f"You are a protein biology expert.\n"
            f"Question: {question}\n"
            f"DB result: {str(result)[:2000]}\n"
            f"Answer concisely and scientifically:"
        )
    except Exception as e:
        answer = f"Error: {str(e)}"

    self.cache.set(question, answer)
    latency = time.time() - start
    log_query(question, answer, latency, cache_hit=False)

    return answer

if __name__ == "__main__":
    print("\n" + "-"*20)
    print("Tool Optimized")
    print("-"*20)
    print("Commands: 'quit' | 'clear' (reset memory)\n")

    while True:
        try:
            question = input("Ask: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\Bye!")
            break

        if not question:
            continue
        elif question.lower() == 'quit':
            print("Goodbye!")
            break
        elif question.lower() == 'clear':
            memory.clear()
            print("Memory cleared\n")
        else:
            print(f"\nQuestion: {question}")
            print("-" * 50)
            ask(question)
            print()
