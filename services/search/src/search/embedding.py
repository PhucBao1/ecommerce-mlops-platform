"""Model embedding của service (`ecom_common.embedding`), nạp một lần."""

from functools import lru_cache
from pathlib import Path

from ecom_common.embedding import Embedder

from search.settings import get_settings


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    s = get_settings()
    return Embedder(Path(s.embedding_model_dir), s.embedding_threads)
