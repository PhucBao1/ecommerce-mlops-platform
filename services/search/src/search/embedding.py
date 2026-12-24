"""Embedding câu đa ngôn ngữ bằng ONNX Runtime (không cần PyTorch).

`intfloat/multilingual-e5-small` (MIT), bản int8. Đo trên máy dev: cosine với bản fp32 ≥ 0,994,
file 118 MB thay vì 470 MB. Model yêu cầu tiền tố `query: ` / `passage: `.
"""

from functools import lru_cache
from pathlib import Path

import numpy as np

from search.settings import get_settings

MODEL_ID = "multilingual-e5-small-int8@614241f6"
MODEL_FILE = "model_qint8_avx512_vnni.onnx"
MAX_TOKENS = 128


class Embedder:
    def __init__(self, directory: Path, threads: int):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        self._session = ort.InferenceSession(str(directory / MODEL_FILE), options,
                                             providers=["CPUExecutionProvider"])
        self._tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self._tokenizer.enable_truncation(MAX_TOKENS)
        self._tokenizer.enable_padding(pad_id=1, pad_token="<pad>")

    def _embed(self, texts: list[str]) -> np.ndarray:
        encoded = self._tokenizer.encode_batch(texts)
        ids = np.array([e.ids for e in encoded], dtype=np.int64)
        mask = np.array([e.attention_mask for e in encoded], dtype=np.int64)
        hidden = self._session.run(None, {"input_ids": ids, "attention_mask": mask,
                                          "token_type_ids": np.zeros_like(ids)})[0]
        pooled = (hidden * mask[..., None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
        return pooled / np.linalg.norm(pooled, axis=1, keepdims=True)

    def query(self, text: str) -> np.ndarray:
        return self._embed([f"query: {text}"])[0]

    def passages(self, texts: list[str]) -> np.ndarray:
        return self._embed([f"passage: {t}" for t in texts])


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    s = get_settings()
    return Embedder(Path(s.embedding_model_dir), s.embedding_threads)
