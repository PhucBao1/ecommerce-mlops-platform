#!/usr/bin/env python3
"""Đo độ trễ tìm kiếm với truy vấn không trùng nhau, tức không ăn cache kết quả (US-1.1 AC4).

    docker compose … exec -T search python - < tools/loadtest/search.py
"""

import itertools
import statistics
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

URL, REQUESTS, WORKERS = "http://localhost:8000/v1/search", 1000, 8
WHAT = ["tai nghe chống ồn", "noi chien khong dau", "wireless mouse", "đèn bàn", "coffee maker", "loa bluetooth", "áo gối",
        "usb c cable", "máy hút bụi", "monitor stand"]
WHICH = ["đen", "trắng", "black", "small", "for travel", "mini", "blue", "cho bé", "waterproof", "portable"]
PRICE = [f"dưới {n} đô" for n in range(15, 65, 5)]


def one(query: str) -> float:
    start = time.perf_counter()
    with urllib.request.urlopen(f"{URL}?{urllib.parse.urlencode({'q': query})}", timeout=10) as response:
        response.read()
    return (time.perf_counter() - start) * 1000


def main() -> None:
    queries = [" ".join(parts) for parts in itertools.product(WHAT, WHICH, PRICE)][:REQUESTS]
    for q in queries[:3]:
        one(f"{q} warm")
    with ThreadPoolExecutor(WORKERS) as pool:
        times = sorted(pool.map(one, queries))
    print({"requests": len(times), "concurrency": WORKERS, "p50_ms": round(statistics.median(times)),
           "p95_ms": round(times[int(len(times) * .95)]), "p99_ms": round(times[int(len(times) * .99)]),
           "max_ms": round(times[-1])})


if __name__ == "__main__":
    main()
