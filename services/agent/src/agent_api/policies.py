"""Tra chính sách của sàn: `kb-docs/policies/*.md`, mỗi mục `##` là một đoạn.

Chỉ vài chục đoạn và đi cùng image, nên giữ vector trong bộ nhớ thay vì một bảng pgvector phải nạp lại mỗi
lần sửa tài liệu.
"""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from ecom_common.embedding import Embedder

from agent_api.settings import get_settings


@dataclass(frozen=True)
class Passage:
    id: str
    title: str
    heading: str
    body: str


def load(directory: Path) -> list[Passage]:
    passages = []
    for path in sorted(directory.glob("*.md")):
        first, *sections = path.read_text(encoding="utf-8").split("\n## ")
        title = first.splitlines()[0].removeprefix("# ").strip()
        for i, section in enumerate(sections, 1):
            heading, _, body = section.partition("\n")
            passages.append(Passage(f"{path.stem}#{i}", title, heading.strip(), body.strip()))
    return passages


class PolicyIndex:
    def __init__(self, passages: list[Passage], embedder):
        if not passages:
            raise RuntimeError("Không có tài liệu chính sách nào (POLICY_DIR)")
        self._passages = passages
        self._embedder = embedder
        self._vectors = embedder.passages([f"{p.title}. {p.heading}. {p.body}" for p in passages])

    def search(self, question: str, k: int = 3) -> list[Passage]:
        scores = self._vectors @ self._embedder.query(question)
        return [self._passages[i] for i in np.argsort(-scores)[:k]]


@lru_cache(maxsize=1)
def get_policies() -> PolicyIndex:
    s = get_settings()
    return PolicyIndex(load(Path(s.policy_dir)), Embedder(Path(s.embedding_model_dir), s.embedding_threads))
