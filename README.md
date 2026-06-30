# Offline GenAI Research Tool

A fully offline, privacy-first research assistant that lets scientists query a structured protein database using natural language - no internet connection, no external API calls, and no data ever leaving the local machine.

Built as part of independent research tooling work at IISER Pune, this project demonstrates an end-to-end local GenAI stack: local LLM inference (Ollama), retrieval over structured data (PostgreSQL), LoRA/QLoRA fine-tuning, and production-style optimizations (caching, logging, conversational memory).

---

## Table of Contents

- [Why This Exists](#why-this-exists)
- [Architecture](#architecture)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Setup](#setup)
- [Data](#data)
- [Usage](#usage)
- [Fine-Tuning (LoRA/QLoRA)](#fine-tuning-loraqlora)
- [Performance & Optimization](#performance--optimization)
- [Known Limitations](#known-limitations)
- [Future Work](#future-work)

---

## Why This Exists

Research institutions frequently work with sensitive or unpublished biological data. Sending that data to a third-party LLM API (OpenAI, Anthropic, etc.) is often not an option, for compliance, cost, or simply because the institute's network has no reliable external access.

This project shows that a fully local, offline GenAI pipeline can still provide a ChatGPT-like natural language interface over structured scientific data, with zero external dependency and zero per-query cost.

The protein domain (UniProt human protein data) was chosen because it mirrors the real dataset this approach was originally built for, but the same pipeline generalizes to any structured/tabular research dataset.

---

## Architecture

```
                    ┌──────────────────────────┐
                    │   Researcher's Question  │
                    │ "What is the function    │
                    │      of TP53?"           │
                    └────────────┬─────────────┘
                                 │
                                 ▼
                    ┌──────────────────────────┐
                    │   SQL Generation Layer   │
                    │   (Local LLM via Ollama) │
                    │   Schema-aware prompting │
                    └────────────┬─────────────┘
                                 │  generates SQL
                                 ▼
                    ┌──────────────────────────┐
                    │   PostgreSQL Database    │
                    │   20,431 human proteins  │
                    │   (UniProt reviewed set) │
                    └────────────┬─────────────┘
                                 │  raw result rows
                                 ▼
                    ┌──────────────────────────┐
                    │  Answer Generation Layer │
                    │  (Local LLM via Ollama)  │
                    │ Converts rows --> natural│
                    │  language, scientific    │
                    │  tone, cites entry names │
                    └────────────┬─────────────┘
                                 │
                  ┌──────────────┼──────────────┐
                  ▼              ▼              ▼
            ┌──────────┐  ┌────────────┐  ┌──────────┐
            │  Cache   │  │  Memory    │  │  Logger  │
            │ (24h TTL)│  │ (last 3 Q) │  │ (JSONL)  │
            └──────────┘  └────────────┘  └──────────┘
                                 │
                                 ▼
                    ┌──────────────────────────┐
                    │   Natural Language Answer│
                    └──────────────────────────┘
```

Design principle: instead of relying on a LangChain SQL Agent (which repeatedly broke on this model, see [PROJECT_JOURNEY.md](./PROJECT_JOURNEY.md)), the pipeline uses a two-call, deterministic architecture: one LLM call to generate SQL, one LLM call to interpret the result. This trades a little flexibility for a lot of reliability on a small, CPU-bound local model.

---

## Tech Stack

| Layer         | Technology                                            | Why                                               |
|---------------|-------------------------------------------------------|---------------------------------------------------|
| LLM Runtime   |  Ollama (Mistral 7B)                                  | Fully offline, no API key, runs on CPU            |
| Orchestration | LangChain (`langchain-ollama`, `langchain-community`) | SQL utilities, schema introspection               |
| Database      | PostgreSQL (via Conda, no sudo)                       | Free-text + structured search, full-text indexing |
| Fine-tuning   | PEFT (LoRA/QLoRA), TRL, Transformers                  | Parameter-efficient domain adaptation             |
| Data Source   | UniProtKB REST AP                                   I | Authoritative protein knowledge base              |
| Environment   | Conda (user-space, no root)                           | Works on shared servers without sudo              |
| Language      | Python 3.10                                           | Ecosystem maturity for ML/data tooling            |

---

## Project Structure

```
offline-genai-tool/
├── data/
│   ├── cache/                    # cached Q&A responses (gitignored)
│   ├── training/                 # fine-tuning data (sample only in repo)
│   └── research_questions.txt    # the 10 target questions this tool answers
├── raw_data/
│   └── human_proteins.tsv        # UniProt export (gitignored, see Data section)
├── notebooks/
│   └── 01_data_exploration.ipynb
├── scripts/
│   ├── ingest_data.py            # TSV --> PostgreSQL loader
│   ├── query_engine.py           # core SQL-generation + answer pipeline
│   ├── optimized_engine.py       # + memory, query routing
│   ├── cache.py                  # MD5-keyed disk cache, 24h TTL
│   ├── prompt_optimizer.py       # schema-aware SQL prompt builder
│   ├── logger.py                 # structured logging + query analytics
│   ├── prepare_training_data.py  # PostgreSQL --> instruction/response pairs
│   ├── format_training_data.py   # Alpaca-style formatting
│   ├── profiler.py               # latency breakdown tool
│   └── app.py                    # final packaged CLI application
├── colab/
│   └── finetune_tinyllama.ipynb
├── models/
│   └── Modelfile
├── logs/
├── .env.example
├── .gitignore
├── requirements.txt
├── README.md
└── PROJECT_JOURNEY.md
```

---

## Setup

This project was built without sudo access on a shared research server - every step works in user space.

### 1. Conda Environment

```bash
conda create -n genai-tool python=3.10 -y
conda activate genai-tool
```

### 2. PostgreSQL (no sudo required)

```bash
conda install -c conda-forge postgresql -y
initdb -D ~/offline-genai-tool/pgdata
pg_ctl -D ~/offline-genai-tool/pgdata -l ~/offline-genai-tool/logs/postgres.log start
createdb genai_research_db
```

### 3. Ollama

If Ollama isn't already installed system-wide:

```bash
curl -L https://ollama.com/download/ollama-linux-amd64.tar.zst -o ollama.tar.zst
conda install -c conda-forge zstd -y
mkdir -p ~/opt/ollama
tar -C ~/opt/ollama --use-compress-program=unzstd -xf ollama.tar.zst
echo 'export PATH=$PATH:~/opt/ollama/bin' >> ~/.bashrc
source ~/.bashrc
```

Pull the base model:
```bash
ollama serve &
ollama pull mistral
```

### 4. Python Dependencies

```bash
pip install -r requirements.txt
```

### 5. Environment Variables

```bash
cp .env.example .env
```

```
DB_NAME=genai_research_db
DB_USER=<your_linux_username>
DB_HOST=localhost
DB_PORT=5432
OLLAMA_BASE_URL=http://localhost:11434
```

---

## Daily Startup (Run This Every New Terminal Session)

Ollama runs as a system service and stays alive across reboots, no action needed there. PostgreSQL, however, was started manually and does **not** persist across terminal sessions, so it needs a manual check every time:

```bash
# 1. Activate environment
conda activate genai-tool

# 2. Check PostgreSQL
pg_ctl -D ~/offline-genai-tool/pgdata status

# 3. If - "no server running", start it
pg_ctl -D ~/offline-genai-tool/pgdata -l ~/offline-genai-tool/logs/postgres.log start

# 4. Confirm Ollama has the model available
ollama list   # should list protein-assistant (and/or mistral)

# 5. Run the app
cd ~/offline-genai-tool
python scripts/app.py
```

**Shutting down cleanly** (recommended before closing your terminal for the day, to avoid stale lock-file warnings on next start):
```bash
pg_ctl -D ~/offline-genai-tool/pgdata stop
```

---

## Data

Source: [UniProtKB](https://www.uniprot.org) reviewed human proteome.

```bash
cd raw_data
wget "https://rest.uniprot.org/uniprotkb/stream?compressed=false&fields=id%2Cprotein_name%2Cgene_names%2Corganism_name%2Clength%2Ccc_function%2Ccc_subcellular_location&format=tsv&query=%28reviewed%3Atrue%29+AND+%28model_organism%3A9606%29" -O human_proteins.tsv
```

This pulls **20,431 reviewed human protein entries** with function, gene names, organism, length, and subcellular location.

Load into PostgreSQL:
```bash
python scripts/ingest_data.py
```

This creates a `proteins` table with a GIN-indexed `tsvector` column for full-text search alongside standard B-tree indexes on `entry_name`, `organism`, and `ec_number`.

---

## Usage

### Interactive CLI

```bash
python scripts/app.py
```

```
Ask: What is the function of TP53?
TP53_HUMAN acts as a tumor suppressor, inducing cell cycle arrest, 
   DNA repair, or apoptosis upon binding to its target DNA sequence...

Ask: What about its subcellular location?
TP53 is primarily located in the nucleus...   ← remembers context

Ask: cache     --> shows cache hit rate
Ask: stats     --> shows query latency statistics
Ask: clear     --> resets conversational memory
Ask: quit
```

### Programmatic Use

```python
from app import ResearchTool

tool = ResearchTool()
answer = tool.ask("Which proteins are located in the nucleus?")
print(answer)
```

---

## Fine-Tuning (LoRA/QLoRA)

The base Mistral/TinyLlama model has general biology knowledge but no specialization in this exact dataset's phrasing, entry-naming conventions, or UniProt-specific terminology. To close that gap, the project includes a LoRA fine-tuning pipeline:

1. **`prepare_training_data.py`** - generates ~15,000 instruction/response pairs directly from the PostgreSQL `proteins` table (function, location, pathway, catalytic activity, and summary templates)
2. **`format_training_data.py`** - converts pairs into Alpaca-style `### Instruction / ### Response` format
3. **`colab/finetune_tinyllama.ipynb`** - runs QLoRA fine-tuning on a free Colab T4 GPU (CPU-only fine-tuning was attempted locally and found impractical, see journey doc)
4. Merged model is loaded back into Ollama via a `Modelfile` and used as a drop-in replacement model name

```bash
ollama create protein-assistant -f models/Modelfile
```

Then in any script, swap:
```python
model="mistral"

model="protein-assistant"
```

Training results (TinyLlama-1.1B, 3 epochs, 13,500 examples):

| Step | Train Loss | Val Loss | Token Accuracy |
|------|------------|----------|----------------|
| 200  | 1.008      | 0.967    | 75.2%          |
| 1200 | 0.808      | 0.832    | 78.2%          |
| 2400 | 0.754      | 0.805    | 78.8%          |

Loss decreased steadily across all 3 epochs with validation loss tracking training loss closely, no overfitting observed.

---

## Performance & Optimization

| Optimization                                                     | Effect                                                              |
|------------------------------------------------------------------|---------------------------------------------------------------------|
| Response caching (MD5-keyed, 24h TTL)                            | Repeated questions return instantly instead of re-running inference |
| Reduced schema context (1 sample row instead of full table dump) | Smaller prompt --> faster first token                               |
| Query routing (counting/listing/location heuristics)             | Steers SQL generation toward the right query shape                  |
| Conversational memory (last 3 turns)                             | Enables natural follow-up questions                                 |
| Structured JSONL query logging                                   | Latency and cache-hit-rate analysis without extra tooling           |

On CPU-only inference (no GPU), a typical query takes 60–110 seconds end-to-end (two LLM calls). This is the single biggest constraint of the project and is discussed in depth in [PROJECT_JOURNEY.md](./PROJECT_JOURNEY.md).

---

## Known Limitations

- **CPU-bound latency.** Without a GPU, each question requires 60–110s. A GPU would bring this under 5s.
- **SQL generation is occasionally imperfect.** Small 7B/1B models sometimes generate SQL with subtly wrong WHERE clauses (e.g., searching `protein_name` instead of `gene_names`). The answer-generation layer is robust enough to often produce a correct answer from its own knowledge even when the DB result is empty, but this means answers aren't always traceable to a database row.
- **Limited schema coverage.** The current dataset only includes `function_cc` and `subcellular_location` as rich text fields. Pathway, cofactor, and catalytic activity fields are present in the schema but mostly NULL because they weren't included in the original UniProt export.
- **No multi-table joins.** The schema is intentionally a single flat table; this works well for this dataset's scale (20K rows) but wouldn't generalize to a normalized multi-table schema without further agent work.

---

## Future Work

- Re-attempt the LangChain SQL Agent approach with a model that handles ReAct-style tool calling more reliably (e.g., a larger instruction-tuned model)
- Add hybrid retrieval (BM25 + embeddings) over the `function_cc` text for fuzzier biological queries
- Expand the UniProt export to include pathway, cofactor, and catalytic activity data
- Quantify the fine-tuned model's accuracy improvement with a held-out Q&A benchmark (not just training loss)
- Package as a lightweight Flask/FastAPI service with a simple web UI

---

## License

This project was built for internal research tooling exploration. Adapt freely for your own offline GenAI experiments.
