"""Model embedding nội dung, cùng bản với lúc train và với search. Chỉ nạp khi có hàng mới."""

from functools import lru_cache
from pathlib import Path

from ecom_common.embedding import Embedder

from recommendation.settings import get_settings


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    s = get_settings()
    return Embedder(Path(s.embedding_model_dir), s.embedding_threads)
