import time
import os
import re
from dotenv import load_dotenv
from langchain_ollama import OllamaLLM
from langchain_community.utilities import SQLDatabase
from cache import QueryCache
from logger import logger, log_query, get_query_stats

load_dotenv()

OLLAMA_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
DB_URL = (
    f"postgresql+psycopg2://"
    f"{os.getenv('DB_USER')}:"
    f"@{os.getenv('DB_HOST')}:"
    f"{os.getenv('DB_PORT')}/"
    f"{os.getenv('DB_NAME')}"
)

SCHEMA = """
Table: proteins. Columns: entry_name, protein_name, gene_names, organism, length,
function_cc, subcellular_location, ec_number, catalytic_activity, pathway, cofactor, dna_binding.
Gene search: (gene_names = 'X' OR gene_names ILIKE 'X %' OR gene_names ILIKE '% X %' OR gene_names ILIKE '% X')
Never use SPLIT_TO_ARRAY. Always LIMIT 10. Return plain SQL only, no backticks.
"""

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
        return "\n".join([f"Q: {q}\nA: {a[:200]}" for q, a in self.history])

    def clear(self):
        self.history = []


class ResearchTool:

    def __init__(self):
        logger.info("Initialization")

        self.cache = QueryCache(ttl_hours=24)
        self.memory = SimpleMemory(k=3)

        logger.info("Loading LLM")
        self.llm = OllamaLLM(
            # model="mistral",
            model="protein-assistant",
            base_url=OLLAMA_URL,
            temperature=0.1,
            num_ctx=4096,
            num_predict=512
        )

        logger.info("Connecting DB")
        self.db = SQLDatabase.from_uri(
            DB_URL,
            include_tables=["proteins"],
            sample_rows_in_table_info=1,
            max_string_length=100
        )

        logger.info("Ready")

    def extract_sql(self, text: str) -> str:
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

    def generate_sql(self, question: str) -> str:
        prompt = f"""Given this schema:
{SCHEMA}

Generate a PostgreSQL SELECT query to answer:
{question}

Return ONLY plain SQL. No explanation. No backticks."""
        return self.extract_sql(self.llm.invoke(prompt))

    def ask(self, question: str) -> str:
        start = time.time()

        cached = self.cache.get(question)
        if cached:
            logger.info(f"Cache hit: {question[:50]}")
            log_query(question, cached, time.time() - start, cache_hit=True)
            return f"[Cached] {cached}"

        sql = self.generate_sql(question)
        logger.info(f"SQL: {sql}")

        try:
            result = self.db.run(sql)
        except Exception as e:
            result = f"Query failed: {str(e)}"

        history = self.memory.get_context()
        try:
            answer = self.llm.invoke(
                f"You are a protein biology expert.\n"
                f"{f'Previous context:{chr(10)}{history}' if history else ''}\n"
                f"Question: {question}\n"
                f"DB result: {str(result)[:2000]}\n"
                f"Answer concisely and scientifically:"
            )
        except Exception as e:
            answer = f"Error: {str(e)}"

        self.cache.set(question, answer)
        self.memory.add(question, answer)
        latency = time.time() - start
        log_query(question, answer, latency, cache_hit=False)
        logger.info(f"Answered in {latency:.1f}s")

        return answer

    def run(self):
        print("Offline GenAI Research Tool")
        print("\n")
        print("Commands: 'quit' | 'clear' | 'cache' | 'stats'\n")

        while True:
            try:
                question = input("Ask: ").strip()
            except (KeyboardInterrupt, EOFError):
                print("\nBye!")
                break

            if not question:
                continue
            elif question.lower() == 'quit':
                print("Goodbye!")
                break
            elif question.lower() == 'clear':
                self.memory.clear()
                print("Memory cleared\n")
            elif question.lower() == 'cache':
                self.cache.stats()
            elif question.lower() == 'stats':
                get_query_stats()
            else:
                print(f"\n{question}")
                print("-" * 50)
                answer = self.ask(question)
                print(f"\n{answer}\n")


if __name__ == "__main__":
    tool = ResearchTool()
    tool.run()