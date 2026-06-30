import time
from app import ResearchTool

tool = ResearchTool()

questions = [
    "What is the function of TP53?",
    "What is the function of TP53?", 
    "Which proteins are in the nucleus?",
    "How many proteins are in the database?",
    "What pathway does BRCA1 involve?",
]

print("\nFINAL BENCHMARK\n")
total_start = time.time()

for q in questions:
    t = time.time()
    answer = tool.ask(q)
    elapsed = time.time() - t
    cached = "[Cached]" in answer
    print(f"{'[CACHE]' if cached else '[LLM]  '} {elapsed:.1f}s | {q[:50]}")

print(f"\nTotal time: {time.time() - total_start:.1f}s")
tool.cache.stats()
