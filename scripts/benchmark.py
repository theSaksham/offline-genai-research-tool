import time
from query_engine import ask as ask_old
from optimized_engine import ask as ask_new

questions = [
    "What is the function of TP53?",
    "Which proteins are located in the nucleus?",
    "How many proteins are longer than 1000 amino acids?",
]

print("BENCHMARK\n")
for q in questions:
    print(f"Question: {q}")

    t1 = time.time()
    ask_old(q)
    old_time = time.time() - t1

    t2 = time.time()
    ask_new(q)
    new_time = time.time() - t2

    improvement = ((old_time - new_time) / old_time) * 100
    print(f"Old: {old_time:.1f}s | New: {new_time:.1f}s | Improvement: {improvement:.0f}%\n")
    