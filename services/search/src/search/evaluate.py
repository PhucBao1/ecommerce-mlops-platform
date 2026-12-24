"""Đo NDCG@10, tỉ lệ trùng top 10 có dấu/không dấu, cho 3 ranker (design doc search mục 5).

    python -m search.evaluate --queries configs/eval/search_queries.yaml --out report.json
"""

import argparse
import json
import math
import random
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from search.db import db
from search.models import SearchDocument as Doc
from search.ranking import RANKERS, Filters, rank
from search.understanding import parse, strip_diacritics

K = 10


def grade(intent: dict, title: str, category: str, attrs: str) -> int:
    def has(pattern: str | None, text: str) -> bool:
        return bool(pattern) and re.search(pattern, text, re.IGNORECASE) is not None

    if has(intent.get("not"), title):
        return 0
    if has(intent["type"], title):
        return 3 if all(has(a, f"{title} {attrs}") for a in intent.get("attrs") or []) else 2
    return 1 if has(intent.get("related"), category) else 0


def ndcg(grades: list[int], ideal: list[int], k: int = K) -> float:
    def dcg(values: list[int]) -> float:
        return sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(values[:k]))

    best = dcg(sorted(ideal, reverse=True))
    return dcg(grades) / best if best else 0.0


def bootstrap_ci(diffs: list[float], rounds: int = 5000, seed: int = 7) -> list[float]:
    """Khoảng tin cậy 95% của chênh lệch trung bình, lấy mẫu lại theo ý định (3 cách gõ đi cùng nhau)."""
    rng = random.Random(seed)
    means = sorted(mean(rng.choices(diffs, k=len(diffs))) for _ in range(rounds))
    return [round(means[int(rounds * q)], 4) for q in (0.025, 0.975)]


def evaluate(session: Session, intents: list[dict]) -> dict:
    docs = session.execute(select(Doc.product_id, Doc.title, Doc.category_path, Doc.attrs_text)
                           .where(Doc.status == "ACTIVE")).all()
    scores: dict = defaultdict(lambda: defaultdict(list))
    overlap, skipped, worst = defaultdict(list), [], []
    held_out = []
    for index, intent in enumerate(intents):
        labels = {d.product_id: g for d in docs if (g := grade(intent, d.title, d.category_path, d.attrs_text))}
        # Cần ít nhất 3 sản phẩm đúng ý; ít hơn thì điểm chỉ phản ánh catalog nhỏ
        if sum(g == 3 for g in labels.values()) < 3:
            skipped.append(intent["en"])
            continue
        held_out.append(index % 2 == 1)  # nửa chẵn đã dùng để chọn trọng số của hybrid
        queries = {"vi": intent["vi"], "vi_no_accent": strip_diacritics(intent["vi"]), "en": intent["en"]}
        for ranker in RANKERS:
            top = {}
            for group, q in queries.items():
                top[group] = rank(session, parse(q), Filters(), ranker)[:K]
                score = ndcg([labels.get(p, 0) for p in top[group]], list(labels.values()))
                scores[ranker][group].append(score)
                if ranker == "hybrid-v1":
                    worst.append((round(score, 3), group, q))
            overlap[ranker].append(len(set(top["vi"]) & set(top["vi_no_accent"])) / max(len(top["vi"]), 1))
    def held_out_scores(ranker: str) -> list[float]:
        per_intent = [mean(x) for x in zip(*scores[ranker].values())]
        return [x for x, keep in zip(per_intent, held_out) if keep]

    held = {r: held_out_scores(r) for r in RANKERS}
    diffs = [h - k for h, k in zip(held["hybrid-v1"], held["keyword-v1"])]
    return {
        "labeler": "machine", "products": len(docs), "queries": 3 * (len(intents) - len(skipped)),
        "ndcg@10": {r: {**{g: round(mean(v), 4) for g, v in groups.items()},
                        "all": round(mean(x for v in groups.values() for x in v), 4)}
                    for r, groups in scores.items()},
        "held_out": {"intents": sum(held_out), "ndcg@10": {r: round(mean(v), 4) for r, v in held.items()},
                     "hybrid_minus_keyword": round(mean(diffs), 4), "ci95": bootstrap_ci(diffs)} if diffs else None,
        "accent_overlap@10": {r: round(mean(v), 4) for r, v in overlap.items()},
        "accent_overlap_below_80pct": {r: sum(x < 0.8 for x in v) for r, v in overlap.items()},
        "skipped_too_few_products": skipped, "worst_hybrid": sorted(worst)[:15],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--queries", type=Path, default=Path("configs/eval/search_queries.yaml"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    config = yaml.safe_load(args.queries.read_text(encoding="utf-8"))
    with db.factory() as session:
        report = evaluate(session, config["intents"])
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
