import hashlib
import json
import os
import time
from functools import lru_cache

CACHE_DIR = "data/cache"
os.makedirs(CACHE_DIR, exist_ok=True)

class QueryCache:
    def __init__(self, cache_dir: str = CACHE_DIR, ttl_hours: int = 24):
        self.cache_dir = cache_dir
        self.ttl = ttl_hours * 3600
        self.hits = 0
        self.misses = 0

    def _get_key(self, question: str) -> str:
        normalized = question.lower().strip()
        return hashlib.md5(normalized.encode()).hexdigest()

    def _get_path(self, key: str) -> str:
        return os.path.join(self.cache_dir, f"{key}.json")

    def get(self, question: str):
        key = self._get_key(question)
        path = self._get_path(key)

        if not os.path.exists(path):
            self.misses += 1
            return None

        with open(path) as f:
            entry = json.load(f)

        if time.time() - entry['timestamp'] > self.ttl:
            os.remove(path)
            self.misses += 1
            return None

        self.hits += 1
        return entry['answer']

    def set(self, question: str, answer: str):
        key = self._get_key(question)
        path = self._get_path(key)

        with open(path, 'w') as f:
            json.dump({'question': question, 'answer': answer, 'timestamp': time.time()}, f, indent=2)

    def stats(self):
        total = self.hits + self.misses
        rate = (self.hits / total * 100) if total > 0 else 0
        print(f"Cache hits: {self.hits}, Misses: {self.misses}, Hit rate: {rate:.0f}%")

    def clear(self):
        for f in os.listdir(self.cache_dir):
            os.remove(os.path.join(self.cache_dir, f))
        print("Cache cleared")
