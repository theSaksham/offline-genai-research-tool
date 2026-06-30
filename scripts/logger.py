import logging
import json
import os
from datetime import datetime

LOG_DIR = "logs"
os.makedirs(LOG_DIR, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(message)s',
    handlers=[
        logging.FileHandler(f"{LOG_DIR}/app.log"),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger("genai-tool")

QUERY_LOG = f"{LOG_DIR}/queries.jsonl"

def log_query(question: str, answer: str, latency: float, cache_hit: bool):
    entry = {
        "timestamp": datetime.now().isoformat(),
        "question": question,
        "answer": answer[:500],
        "latency_seconds": round(latency, 2),
        "cache_hit": cache_hit
    }

    with open(QUERY_LOG, 'a') as f:
        f.write(json.dumps(entry) + '\n')

def get_query_stats():
    if not os.path.exists(QUERY_LOG):
        print("No queries logged yet")
        return

    entries = []
    with open(QUERY_LOG) as f:
        for line in f:
            entries.append(json.loads(line))

    if not entries:
        return

    latencies = [e['latency_seconds'] for e in entries]
    cache_hits = sum(1 for e in entries if e['cache_hit'])

    print(f"\nQUERY STATS")
    print(f"Total queries:    {len(entries)}")
    print(f"Cache hits:       {cache_hits} ({cache_hits/len(entries)*100:.0f}%)")
    print(f"Avg latency:      {sum(latencies)/len(latencies):.1f}s")
    print(f"Min latency:      {min(latencies):.1f}s")
    print(f"Max latency:      {max(latencies):.1f}s")
    print(f"Fastest query:    {entries[latencies.index(min(latencies))]['question']}")
