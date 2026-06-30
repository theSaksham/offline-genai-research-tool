# Project Journey: Building an Offline GenAI Research Tool

This is not a polished engineering report. It's closer to a lab notebook, the actual sequence of decisions, dead ends, and corrections that happened while building this tool. The goal in writing it this way is honesty: most "finished" GitHub projects hide the 40 failed attempts behind the one that worked. This document keeps them in.

---

## 1. Why Build This At All

The starting motivation was simple: In a platform or facility there is a lot of unpublished, sensitive data or simply not meant to leave the network. At the same time, the value of a "chat with your data" interface, the kind everyone now expects from ChatGPT, was obvious for researchers who don't want to write SQL by hand.

The tension between those two facts is exactly the gap this project fills: can you get the convenience of a conversational AI interface without ever sending a single byte to an external API?

---

## 2. Choosing the Stack and Why "No Sudo" Mattered More Than Expected

### Decision: Conda over system packages

The very first real constraint surfaced immediately: I don't have sudo access on this machine. That single fact shaped almost every infrastructure decision afterward.

- PostgreSQL: instead of `apt install postgresql` (needs root), I used `conda install -c conda-forge postgresql`. Conda packages live entirely under `~/miniconda3/envs/`, so this was a clean, zero-permission install.
- Ollama: this one fought back. The "obvious" install method 
  ```bash
  curl -fsSL https://ollama.com/install.sh | sh
  ```
  explicitly requires sudo on Linux. I confirmed this by checking the install script's behavior rather than just trying it and hoping. That single check saved a wasted attempt.

**Why it was the right call:** any solution that depended on root access would have been a dead end on this specific machine, and probably on a lot of other shared research servers too. Building "as if I had sudo" and discovering the problem later would have meant re-architecting everything.

### The Ollama binary chase (a real debugging story)

This deserves its own subsection because it took four attempts and taught me something about not trusting a download just because curl exits with code 0.

**Attempt 1:**
```bash
curl -L https://ollama.com/download/ollama-linux-amd64 -o ~/.local/bin/ollama
```
This "succeeded", curl printed progress, exited cleanly. But:
```bash
ls -lah ~/.local/bin/ollama
# -rwxrwxr-x 1 saksham saksham 9 May 29 11:37 ollama
```
9 bytes. Running `cat` on it revealed the file literally contained the text `Not Found`. The URL had silently 404'd, and curl happily wrote the error page's body into the output file because I didn't pass `-f` (fail on HTTP errors) or check the response.

Lesson reinforced: always check file size after a download, especially when something is "supposed" to be tens of megabytes. A 9-byte binary is the most informative 9 bytes in this whole project, it's what taught me to verify, not just trust.

**Attempt 2:** Tried the GitHub releases URL directly, same 9-byte `Not Found` problem, but for a different reason: GitHub's redirect chain was being silently dropped over the institute's network/proxy.

**Attempt 3:** Used `curl -I` (headers only) against the `ollama.com` download URL to see the redirect without downloading the body:
```
HTTP/2 307
location: https://github.com/ollama/ollama/releases/latest/download/ollama-linux-amd64.tgz
```
This confirmed the URL itself was valid but the problem was specifically how curl was following (or failing to follow) that redirect in earlier attempts, and that the actual filename had changed from a bare binary to a `.tgz`, and then again to `.tar.zst` (Ollama had changed their packaging format between versions).

**Attempt 4 (the one that worked):**
```bash
curl -L https://ollama.com/download/ollama-linux-amd64.tar.zst -o ollama-linux-amd64.tar.zst
```
This time the download took 27 minutes and 48 seconds and produced a proper 1.2GB file. The institute's network was simply slow for large transfers, not broken - something the earlier instant "failures" had masked, because a 9-byte error response returns instantly while a 1.2GB real file does not.

```bash
conda install -c conda-forge zstd -y
tar -C ~/opt/ollama --use-compress-program=unzstd -xf ollama-linux-amd64.tar.zst
```
`ollama --version` finally returned `0.6.8`.

**Why this matters as a decision-making story, not just a bug fix:** the real failure mode here wasn't technical, it was epistemic, assuming "curl exited successfully" meant "I have the file I wanted." Each retry added one more verification step (check size --> check headers --> check redirect target --> check actual extension) until the failure became impossible to miss.

---

## 3. Choosing the Data - UniProt, and Which Columns to Keep

### Why UniProt

UniProt is the canonical, freely-licensed protein knowledge base, with a clean REST API that returns TSV directly, no scraping, no auth, no rate-limit headaches for this volume of data. It was also the same data family used in earlier offline GenAI work, so the domain knowledge transferred directly.

### Why human-only, reviewed-only proteins

The full UniProt reviewed set is ~570,000 entries (1–2GB). Filtering to `organism_id:9606` (human) and `reviewed:true` brought this to 20,431 rows (~18.5MB),  small enough to iterate on quickly, large enough to be a genuinely useful dataset, and avoiding the noise of unreviewed/automatically-annotated entries.

**Why this was the right tradeoff:** development speed mattered more than dataset completeness at this stage. A 20K-row dataset lets you run a full ingestion + test cycle in seconds; a 570K-row one would make every schema iteration painful. The architecture doesn't care about row count, so scaling up later (if ever needed) is just re-running the same script with a different query filter.

### Choosing which "Function" sub-fields to download

UniProt exposes ~17 different function-related fields (Active site, Cofactor, Catalytic activity, Kinetics, pH dependence, Redox potential, etc.). I went through them deliberately and split them into two buckets:

**Kept** (text-rich, good for natural language Q&A):
`Function [CC]`, `Catalytic activity`, `Pathway`, `Active site`, `Cofactor`, `DNA binding`, `EC number`

**Dropped** (too numeric/narrow for conversational queries):
`Absorption`, `Kinetics`, `pH dependence`, `Redox potential`, `Temperature dependence`, `Rhea ID`, `Activity regulation`, `Site`

**Why this was the right call:** the tool's whole value proposition is natural language Q&A. A field like "Redox potential" is almost always a single number with a unit which is useful for a structured lookup table, nearly useless as conversational context for an LLM to reason over. Prioritizing descriptive, sentence-shaped fields meant the LLM had actual prose to summarize rather than disconnected numeric facts.

**What I'd do differently:** in practice, the final TSV download (done via the simpler `cc_function` + `cc_subcellular_location` query) only included two of those seven planned fields. Pathway, cofactor, catalytic activity, active site, and DNA binding ended up NULL for almost every row in the actual database. This wasn't caught until Phase 4, when a question like "What cofactors does hemoglobin use?" returned empty results that looked like a bug but were actually just missing input data. The honest lesson: validate that your downloaded columns actually got populated before building five phases of tooling on top of them.

---

## 4. Schema Design -- Why These Types, Why These Indexes

### Column types

| Column | Type chosen | Reasoning |
|---------|---|---|
| `entry_name`                   | `VARCHAR(50)` + `UNIQUE` | Short, fixed-format identifier (e.g. `TP53_HUMAN`), never needs more than 50 chars, and uniqueness gives us a natural upsert key      |
| `function_cc`, `pathway`, etc. | `TEXT`                   | Some entries (esp. multi-citation function descriptions) run past 1000+ characters; `VARCHAR` with a length cap would silently truncate |
| `length`                       | `INTEGER`                | Pure numeric, used in range queries (`> 1000 amino acids`)             |
| `search_vector`                | `TSVECTOR`               | PostgreSQL's native full-text search type, needed for the GIN index    |

### Indexes and why each one specifically

```sql
CREATE INDEX idx_entry_name ON proteins(entry_name);
CREATE INDEX idx_organism ON proteins(organism);
CREATE INDEX idx_ec_number ON proteins(ec_number);
CREATE INDEX idx_search_vector ON proteins USING GIN(search_vector);
```

This wasn't arbitrary, each index maps directly to one of the 10 research questions defined before writing any SQL (see Section 5). `entry_name` and `organism` are exact-match lookups researchers would do constantly; `ec_number` supports enzyme classification queries; the GIN index on `search_vector` is the only way to make `ILIKE '%dna repair%'`-style free text search fast across 20K+ long text fields instead of a full table scan every time.

**Why deciding the questions before the schema was the right order of operations:** if I'd designed the schema first and then thought about what researchers would ask, I'd almost certainly have indexed the wrong columns, or missed that full-text search was even needed. Writing down "List all proteins involved in DNA repair" before writing a single `CREATE INDEX` statement is what made the GIN index an obvious requirement rather than an afterthought.

---

## 5. The "Write the Questions First" Decision

Before touching PostgreSQL, I wrote down 10 concrete researcher questions:

```
1. What is the function of TP53?
2. Which proteins are located in the nucleus?
3. How many human proteins are in the database?
4. What proteins are associated with the BRCA1 gene?
5. List all proteins involved in DNA repair.
6. What is the subcellular location of EGFR?
7. Which proteins are found in the mitochondrial outer membrane?
8. What proteins have an EC number starting with 1.14?
9. Which proteins are involved in insulin signaling pathway?
10. What is the function of the MOTS-c peptide?
```

This is a small decision that had an outsized effect on everything downstream. It turned an abstract goal ("build a tool that answers questions about proteins") into ten concrete, testable acceptance criteria. Every later phase be it schema design, prompt engineering, even the eventual fine-tuning data generation repeatedly referenced this list as the ground truth for "is this actually working?"

**Why it was the right process:** without it, "is the tool good?" has no answer. With it, the answer is literally a checklist.

---

## 6. The Big Pivot: Abandoning the LangChain SQL Agent

This is the most important engineering decision in the whole project, and it came from repeated, very visible failure, not from reading a best-practices article in advance.

### What I tried first

The "standard" LangChain pattern for talking to a SQL database is `create_sql_agent()`, a ReAct-style agent that reasons in a loop: Thought --> Action --> Action Input --> Observation, calling tools like `sql_db_schema`, `sql_db_query`, etc., until it has an answer.

This is the textbook approach, and it's what most tutorials show. I built it exactly as documented.

### What kept happening

Mistral 7B, run locally through Ollama, has a strong, consistent habit of wrapping its tool calls in backticks:

```
Action: `sql_db_query`
Action Input: `SELECT ... `
```

LangChain's ReAct parser does exact string matching on tool names. The moment the model wrote `` `sql_db_query` `` instead of `sql_db_query`, the framework responded:

```
`sql_db_query`, is not a valid tool, try one of [sql_db_query, sql_db_schema, ...]
```

The model would then apologize, try again, sometimes fix it, sometimes not, sometimes switch to double-quoting SQL strings (which PostgreSQL doesn't accept for string literals, `psycopg2.errors.SyntaxError`), sometimes invent table names that didn't exist (`'proteins'` with the quotes, which LangChain's `sql_db_schema` tool treats as a literal, different table name than `proteins`).

I tried fixing this with increasingly explicit prompt instructions:
- "NEVER wrap tool names in backticks"
- "sql_db_schema Action Input must be exactly: proteins (no quotes, no spaces)"
- "Always use single quotes in SQL, never double quotes"

This helped partially, some questions started succeeding, but the failure mode never fully went away. Out of 10 test questions, 3–4 would still hit the iteration limit and return "Agent stopped due to iteration limit or time limit."

### Why I didn't just keep tuning the prompt

At some point, after the third round of prompt patches still left BRCA1 and EGFR failing with the same backtick problem, I recognized this wasn't a prompt-engineering problem, it was a model capability mismatch. A 7B model running on CPU with no fine-tuning for tool-calling formats is simply not reliable at the exact-syntax discipline that a ReAct loop demands. No amount of "please don't do X" in the system prompt fixes a formatting habit that's baked into how the base model was trained to respond to code-like contexts.

### The pivot: a deterministic two-call pipeline

Instead of letting the model freely decide when and how to call tools, I removed that decision from the model entirely:

```
Step 1: LLM call #1, "Given this schema, write ONE SQL query for this question. Return only SQL."
Step 2: Run the SQL myself, in plain Python, with try/except.
Step 3: LLM call #2, "Here is the question and the database result. Answer in natural language."
```

No agent loop. No tool-calling format for the model to get wrong. No backticks to parse, because I extract and clean the SQL in Python (`extract_sql()` strips backticks, strips markdown fences, fixes stray semicolons before `LIMIT`) rather than asking the model to format a tool call correctly.

**Why this was more accurate, not just more reliable:** reliability and accuracy turned out to be the same axis here. Every "agent stopped due to iteration limit" was a non-answer; every successful agent run was, at best, equally accurate to the simple two-call version. The agent's only theoretical advantage  multi-step reasoning, e.g. "check the schema, then decide which column, then query" - wasn't something this 7B model was using productively anyway; it mostly just spent its loop budget on syntax confusion. Removing the agent didn't cost any real reasoning capability in practice; it only removed a failure mode.

**Where the agent approach would still be the right choice:** with a model that's specifically fine-tuned for tool/function calling (e.g. larger instruction-tuned models, or models explicitly trained on ReAct-style traces), the agent pattern would likely outperform the fixed two-call pipeline on genuinely multi-step questions ("find proteins similar to X, then check which of those are also enzymes"). This is noted as future work rather than abandoned forever, the limitation was specific to this model size run on CPU, not to the agent pattern in general.

---

## 7. Fixing Gene-Name Matching - A Smaller but Important Correctness Bug

Early SQL the model generated for gene lookups looked like:
```sql
SELECT function_cc FROM proteins WHERE gene_names ILIKE '%TP53%';
```

This worked, but it was subtly wrong: `gene_names` is a space-separated list (e.g. `'BRCA1 RNF53'`), so `%TP53%` also matches any gene name that merely contains "TP53" as a substring of a longer token, or any row whose `function_cc` text happens to mention TP53 in passing (since some of my early debugging queries searched the wrong column entirely, mixing this up further). The TP53 test question returned 13 different proteins, most of them not actually TP53, they were genes that reference TP53 in their description.

The fix was to make exact-token matching explicit in the schema instructions given to the model:
```sql
(gene_names = 'TP53' OR gene_names ILIKE 'TP53 %' OR gene_names ILIKE '% TP53 %' OR gene_names ILIKE '% TP53')
```

These four conditions cover every position a token can occupy in a space-separated string: alone, first, middle, last. This is a classic "tokens-in-a-flat-string" problem, and the four-pattern OR is the standard (if slightly ugly) way to solve it without a proper join table.

**Why I didn't normalize `gene_names` into a separate join table instead:** that would have been the "more correct" relational design, but it would have meant rewriting the ingestion script, the schema, and every downstream prompt that describes the schema to the LLM, for a dataset where most proteins have 1–3 gene aliases. The ILIKE-pattern approach is a deliberate scope-appropriate shortcut: the right amount of correctness for a 20K-row research tool, not over-engineering for a hypothetical future scale.

---

## 8. The Many Small LangChain Version Breaks - and Why They're Worth Mentioning

Across this build, nearly every script broke at least once purely from library API drift, independent of any logic bug:

- `Ollama` class deprecated --> `OllamaLLM` from `langchain_ollama`
- `from langchain.agents.agent_types import AgentType` --> moved, then removed entirely in LangChain 1.3.2
- `from langchain.memory import ConversationBufferWindowMemory` --> moved to `langchain_community`, eventually replaced with a custom 15-line `SimpleMemory` class instead of chasing the import path further
- `evaluation_strategy` (Trainer) --> renamed `eval_strategy`
- `dataset_text_field` / `max_seq_length` in `SFTTrainer` --> moved into `SFTConfig`, then `max_seq_length` itself renamed to `max_length`
- `tokenizer=` argument in `SFTTrainer` --> renamed `processing_class=`
- `torch_dtype=` --> renamed `dtype=`

**Why this is worth documenting rather than hiding:** none of these were design mistakes, they were the predictable cost of building on a fast-moving open-source ecosystem (LangChain in particular ships breaking changes frequently). The actual skill being exercised here wasn't "write code that doesn't break," it was fast root-cause isolation: every traceback was read for the exact missing/renamed symbol, the installed version was checked (`pip show langchain`, `import trl; print(trl.__version__)`), and the fix was scoped to that one symbol rather than rewriting working code out of panic. This is a more realistic and more valuable skill to show than a codebase that never had a single dependency conflict.

**Eventual decision: stop chasing memory imports entirely.** After the second time `langchain.memory` moved, I replaced it with a 15-line custom class (`SimpleMemory`, holding the last k (question, answer) pairs in a Python list). It does exactly what was needed, feed the last 3 exchanges into the next prompt as context, without depending on an external API surface that kept shifting underneath the project. This is a recurring theme: prefer the smallest tool that solves the actual problem over the "official" abstraction, especially when the official abstraction has unstable APIs and the actual requirement is genuinely simple.

---

## 9. Performance - Why Caching, and Why Not "Just Get a GPU"

### The numbers that forced the decision

Profiling (`profiler.py`) gave hard data instead of guesses:

```
llm_load                  0.02s
db_connect                0.24s
db_first_query            0.00s
db_second_query           0.00s
llm_first_inference      81.06s   ← bottleneck
llm_second_inference     35.94s   ← bottleneck
```

PostgreSQL and connection overhead are noise (under 1 second combined). 100% of the user-facing latency is CPU-bound LLM inference - and because the pipeline makes two LLM calls per question (SQL generation + answer generation), that cost is paid twice.

### Why caching, specifically, was the first optimization (not prompt shortening, not smaller models)

Caching has the best cost/benefit ratio of any optimization available without new hardware:
- Implementation cost: ~50 lines (MD5 hash of the normalized question --> JSON file with TTL)
- Effect: a repeated question goes from 80–150 seconds to effectively 0 seconds
- No accuracy tradeoff, a cached answer is the same answer, just stored

Schema-context reduction (1 sample row instead of 2, `max_string_length=100` to truncate long sample values) was the second optimization, it shrinks the prompt the model has to process, which has a smaller but still real effect on time-to-first-token.

**Why I didn't pursue quantizing down to a 1-bit or 2-bit model for speed:** accuracy degrades fast below 4-bit quantization, and the project already runs in 4-bit. Trading correctness for speed when the actual identified bottleneck (CPU inference) wasn't going away with smaller quantization felt like solving the wrong problem. Caching solves the repeat-query case completely and the first-query case isn't solvable without a GPU, so caching was the highest-leverage move available.

### Why fine-tuning was attempted on Colab, not locally

`nvidia-smi` confirmed there's no GPU on the local machine. The first fine-tuning attempt was still run locally just to see what would happen, it loaded the base model in 4-bit, which alone took 15 minutes and made the machine briefly unresponsive, before a `TrainingArguments` API error stopped it anyway. That was enough evidence: CPU fine-tuning of even a "small" 7B model is not just slow, it's borderline unusable on this hardware. Free Colab (T4 GPU, 15GB VRAM) was the obvious next step rather than persisting with CPU.

---

## 10. The Fine-Tuning Detour: Mistral 7B --> TinyLlama 1.1B

### What happened on the first Colab attempt

Loading Mistral-7B-v0.1 in 4-bit on a T4 (15GB VRAM) hit:
```
OutOfMemoryError: CUDA out of memory. Tried to allocate 112.00 MiB. 
GPU 0 has a total capacity of 14.56 GiB ... 14.45 GiB memory in use.
```

The model in 4-bit plus activations plus optimizer states for the LoRA adapter together needed just slightly more than what a free T4 offers. Two paths were available: fight for the remaining ~100MB with more aggressive memory settings (`expandable_segments`, `low_cpu_mem_usage`), or switch to a model that comfortably fits.

### Why TinyLlama, and why that's a defensible choice (not a downgrade)

TinyLlama-1.1B-Chat is roughly 1/7th the parameter count of Mistral-7B. The honest tradeoff:

|                                          | Mistral 7B             | TinyLlama 1.1B           |
|------------------------------------------|------------------------|--------------------------|
| Fits on free T4 in 4-bit                 | No (OOM)               | Yes, comfortably         |
| Demonstrates LoRA/QLoRA mechanics        | Yes                    | Yes, identical code path |
| Training time (3 epochs, 13.5K examples) | ~4–6h (needs paid GPU) | ~2h on free T4           |
| Resume/portfolio value of the technique  | Same                   | Same                     |

**Why this was the right call for this project's actual goal:** the goal was never "have the single most powerful possible fine-tuned model." The goal was to demonstrate, end-to-end, the LoRA/QLoRA fine-tuning workflow, data preparation from a real database, Alpaca-style formatting, 4-bit quantized loading, PEFT adapter training, merging, and deployment via Ollama. Every one of those steps is identical in code regardless of whether the base model has 1.1B or 7B parameters. Choosing the model that actually completes training on free infrastructure, rather than one that requires a paid GPU tier, was the decision that let the project finish instead of stall indefinitely waiting for budget for Colab Pro. The Mistral 7B notebook was still written and kept in the repo as a documented "run this if you have an A100" path, the work wasn't thrown away, just deferred to whoever has the hardware.

### The TRL/PEFT version-chasing inside Colab

Even after solving the OOM problem, Colab's pre-installed `trl` version was new enough that several of my original script's arguments had already been renamed or removed:
- `TrainingArguments` + manually calling `get_peft_model()` before the trainer --> conflicted with `SFTTrainer`'s own internal LoRA application:
  ```
  ValueError: You passed a `PeftModel` instance together with a `peft_config` 
  to the trainer. Please first merge and unload the existing adapter...
  ```
  The fix here was conceptual, not just syntactic: in this version of TRL, `SFTTrainer` wants the un-wrapped base model plus a `peft_config`, and it applies LoRA internally. Passing an already-PEFT-wrapped model was double-applying the pattern. Removing the manual `get_peft_model()` / `prepare_model_for_kbit_training()` calls and letting `SFTTrainer` own that step fixed it.
- `dataset_text_field` and `max_seq_length` moved from `TrainingArguments` into a dedicated `SFTConfig`, and `max_seq_length` was later renamed to `max_length`.
- `tokenizer=` parameter renamed to `processing_class=`.
- A `BFloat16` vs `Float16` dtype mismatch (`NotImplementedError: "_amp_foreach_non_finite_check_and_unscale_cuda" not implemented for 'BFloat16'`) was traced to `GradScaler`'s fp16 mixed-precision path not supporting bf16 tensors, the fix was to make the dtype consistent everywhere (`fp16=False, bf16=False`, full precision training) rather than trying to mix scaler strategies.

**Why solving each error one at a time, in order, was the right process** rather than rewriting the whole script from scratch on each failure: each error message was specific and actionable, and most fixes were one-line changes. Rewriting from scratch on every error would have thrown away the parts that were already correct (data loading, tokenization, the LoRA config itself) just because one unrelated argument name had changed.

### The Drive-save lesson (a process mistake, not a technical one)

Training completed successfully, 3 epochs, loss dropping from 1.008 to 0.753, validation accuracy reaching 78.8%, and then Colab disconnected before the `cp -r ... /content/drive/MyDrive/` line had been added to the script. `/content/` is ephemeral; everything in it vanishes on disconnect. Two hours and eleven minutes of training were lost, and had to be re-run.

This was purely a process gap, not a bug: the script saved the adapter to `/content/` correctly, it just never copied it to persistent storage (Drive) before the session could disconnect. The fix -- add the `cp` command as the literal last line of the training cell, immediately after `save_pretrained()`, is now baked into every Colab cell in this project from that point forward.

**Why this is worth writing down:** it's a reminder that in any ephemeral compute environment (Colab, spot instances, CI runners), "the job finished successfully" and "the output is safe" are two different facts, and only the second one matters. Saving to persistent storage isn't an optional last step, it's part of the job.

---

## 11. Merging the Adapter -- and a Second Round of Dependency Hell

Merging the LoRA adapter back into the base model (`PeftModel.from_pretrained(...).merge_and_unload()`) hit:
```
ImportError: Found an incompatible version of torchao. Found version 0.10.0, 
but only versions above 0.16.0 are supported
```
`pip install torchao --upgrade` alone didn't fix it, PEFT had already imported and cached the old version check in the running Python process. The fix required a **full Colab runtime restart** (not just re-running the cell) so the upgraded package would actually be the one loaded into memory.

This is a useful, generalizable lesson: `pip install --upgrade` changes what's on disk, not what's already imported into a running process. When a version-check error persists after an apparently successful upgrade, the next move should be "restart the interpreter," not "upgrade harder."

After the restart, the adapter (re-copied from Drive, since restart also wipes `/content/`) merged cleanly in under a minute.

---

## 12. Reading the Test Output Honestly Instead of Declaring Victory

After merging, a quick generation test produced answers like:
```
Q: What is the function of TP53?
A: TP53_HUMAN (Tumor protein p53 (TP53) (p53 protein) (p53-like protein 1) 
   (p53-like protein 2) (p53-like protein 3) ... (p53-like protein 15) (p53-like
```

The model got stuck repeating a parenthetical-alias pattern instead of reaching an actual function description within the 200-token budget. The honest read on this: the training data genuinely contains many real UniProt protein names with long bracketed alias lists (e.g. Cytochrome P450 2D7 has multiple `(EC ...)` and alternate-name parentheticals), so the small model latched onto "parenthetical aliases are a high-probability continuation after a protein name" as a learned pattern, and over-applies it.

This isn't a training failure (loss and validation accuracy both genuinely improved), it's a generation-time issue , partially fixable with `repetition_penalty` and a larger `max_new_tokens` budget, and worth being upfront about as a limitation rather than cropping the bad part out of the demo output. A README that says "it's perfect" the first time someone tests it themselves is worse for credibility than one that says "here's the exact failure mode, here's why it happens, here's the partial mitigation."

---

## 13. The Decision to Document the Journey Itself

The last decision worth recording is this document existing at all. It would have been faster to write a README that only shows the final, working commands, and most projects do exactly that. The case for writing this instead:

- It's a more accurate signal of actual skill. Anyone can copy a working LangChain SQL agent tutorial. Recognizing in real time that the tutorial's pattern doesn't work reliably with a small local model, and redesigning around that constraint, is the part that's actually hard and actually worth showing.
- Debugging process is the transferable skill. The specific bug (`AgentType` removed from `langchain.agents`) will be irrelevant in six months when the library has moved on again. The process, read the traceback for the exact symbol, check the installed version, scope the fix to that one symbol, is not.
- It models intellectual honesty about tradeoffs. TinyLlama instead of Mistral, a two-call pipeline instead of an agent, ILIKE patterns instead of a normalized join table, every one of these was a deliberate, justified scope decision under real constraints (no GPU, no sudo, a small local model with a formatting quirk), not an accident or a shortcut taken out of laziness. Writing down why turns a list of compromises into a list of engineering judgment calls.

That's the project, end to end, not just what it does, but why it ended up doing it this way.
