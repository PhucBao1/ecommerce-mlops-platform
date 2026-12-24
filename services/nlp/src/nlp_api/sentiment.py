"""Điểm cảm xúc của review, từ -1 (tiêu cực) tới 1 (tích cực).

Tiếng Việt: `wonrax/phobert-base-vietnamese-sentiment` (MIT), PhoBERT học trên 30.000 đánh giá mua sắm.
Tiếng Anh (chưa chọn model, design doc review mục 5) và tiếng Việt không dấu (model chỉ đúng chiều
10/18 câu thử, có dấu là 18/18): suy từ số sao, ghi rõ là `rating`.
"""

import os
import unicodedata
from functools import lru_cache
from pathlib import Path

import torch

PHOBERT = "phobert-base-vietnamese-sentiment@9076a589"
RATING = "rating"
MAX_TOKENS = 256
NEGATIVE, POSITIVE = 0, 1


class PhoBert:
    def __init__(self, directory: Path):
        from pyvi import ViTokenizer
        from transformers import AutoConfig, AutoModelForSequenceClassification, AutoTokenizer

        self._segment = ViTokenizer.tokenize  # PhoBERT học trên văn bản đã tách từ ("chất_lượng")
        self._tokenizer = AutoTokenizer.from_pretrained(directory, local_files_only=True)
        self._model = AutoModelForSequenceClassification.from_config(AutoConfig.from_pretrained(directory))
        # weights_only: file .bin là pickle từ bên ngoài, không cho chạy code khi nạp
        state = torch.load(directory / "pytorch_model.bin", map_location="cpu", weights_only=True)
        missing = self._model.load_state_dict(state, strict=False).missing_keys
        if missing:
            raise RuntimeError(f"Model thiếu trọng số: {missing[:3]}")
        self._model.eval()

    def score(self, text: str) -> float:
        inputs = self._tokenizer(self._segment(text), return_tensors="pt", truncation=True, max_length=MAX_TOKENS)
        with torch.inference_mode():
            p = self._model(**inputs).logits.softmax(-1)[0]
        return round(float(p[POSITIVE] - p[NEGATIVE]), 4)


@lru_cache(maxsize=1)
def get_phobert() -> PhoBert:
    return PhoBert(Path(os.getenv("SENTIMENT_MODEL_DIR", "/app/model")))


def has_accents(text: str) -> bool:
    return any(unicodedata.combining(c) for c in unicodedata.normalize("NFD", text)) or "đ" in text.lower()


def review_sentiment(content: str, language: str, rating: int) -> tuple[float, str]:
    if language == "vi" and has_accents(content):
        return get_phobert().score(content), PHOBERT
    return (rating - 3) / 2, RATING
