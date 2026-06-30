class PromptOptimizer:
    
    DIRECT_SQL_PATTERNS = {
        "how many proteins": "SELECT COUNT(*) FROM proteins WHERE organism ILIKE '%human%'",
        "how many entries": "SELECT COUNT(*) FROM proteins",
        "list all organisms": "SELECT DISTINCT organism FROM proteins ORDER BY organism",
        "most common pathway": """
            SELECT pathway, COUNT(*) as count 
            FROM proteins 
            WHERE pathway IS NOT NULL 
            GROUP BY pathway 
            ORDER BY count DESC 
            LIMIT 5
        """
    }

    def __init__(self, db):
        self.db = db

    def try_direct_sql(self, question: str):
        q_lower = question.lower().strip()

        for pattern, sql in self.DIRECT_SQL_PATTERNS.items():
            if pattern in q_lower:
                result = self.db.run(sql)
                return result

        return None

    def compress_context(self, question: str, db_result: str) -> str:
        return (
            f"You are a protein biology expert. "
            f"Answer this question using ONLY the data provided.\n\n"
            f"Question: {question}\n"
            f"Database result: {db_result[:1000]}\n"     # cap at 1000 chars
            f"Answer concisely and scientifically:"
        )
    def generate_sql(self, question: str) -> str:
        import re
        from langchain_ollama import OllamaLLM
        
        # llm = OllamaLLM(model="mistral", base_url="http://localhost:11434", temperature=0.1)
        llm = OllamaLLM(model="protein-assistant", base_url="http://localhost:11434", temperature=0.1)
        
        SCHEMA = """
Table: proteins. Columns: entry_name, protein_name, gene_names, organism, length,
function_cc, subcellular_location, ec_number, catalytic_activity, pathway, cofactor, dna_binding.
Gene search pattern: (gene_names = 'X' OR gene_names ILIKE 'X %' OR gene_names ILIKE '% X %' OR gene_names ILIKE '% X')
Never use SPLIT_TO_ARRAY. Always LIMIT 10. Return plain SQL only."""

        prompt = f"Schema:\n{SCHEMA}\n\nQuestion: {question}\n\nSQL only, no backticks:"
        response = llm.invoke(prompt)
        
        response = response.replace('`', '').strip()
        response = re.sub(r';\s*LIMIT', ' LIMIT', response, flags=re.IGNORECASE)
        lines = [l.strip() for l in response.split('\n') if l.strip()]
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
