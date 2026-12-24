"""Sinh artifact GIẢ, rất nhỏ, để kiểm đường nạp model (US-0.10 AC1).

Trọng số ngẫu nhiên theo seed cố định: chỉ chứng minh service nạp được đúng file và trả lời
được, KHÔNG nói gì về chất lượng. Mỗi thư mục có file đánh dấu FAKE_ARTIFACTS; workflow deploy
(docker_build.yml) dừng nếu gặp file này.

Chạy trong venv của member tương ứng (mỗi member pin torch/transformers riêng):
    python tools/scripts/make_fake_artifacts.py recsys    --out /tmp/fake
    python tools/scripts/make_fake_artifacts.py nlp       --out /tmp/fake
    python tools/scripts/make_fake_artifacts.py embedding --out /tmp/fake
"""

import argparse
from pathlib import Path

MARKER = "FAKE_ARTIFACTS"
SEED = 7
N_ITEMS, N_USERS, N_CATEGORIES = 40, 12, 4


def _mark(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / MARKER).write_text("Artifact giả sinh bởi make_fake_artifacts.py — không deploy.\n")


def make_recsys(out: Path) -> Path:
    """artifacts/recsys_models đúng layout của recsys_api/loaders.py."""
    import joblib
    import numpy as np
    import pandas as pd
    import torch
    from recsys_api.model import TwoTowerModel
    from sklearn.preprocessing import LabelEncoder, StandardScaler

    rng = np.random.default_rng(SEED)
    torch.manual_seed(SEED)
    root = out / "artifacts/recsys_models"
    _mark(root)
    for sub in ("encoders", "scalers", "data_menu", "model"):
        (root / sub).mkdir(parents=True, exist_ok=True)

    categories = [str(100 + i) for i in range(N_CATEGORIES)]
    items = pd.DataFrame({
        "product_id": [f"fake{i:04d}" for i in range(N_ITEMS)],
        "category_id": [categories[i % N_CATEGORIES] for i in range(N_ITEMS)],
        "category_name": [f"Fake category {i % N_CATEGORIES}" for i in range(N_ITEMS)],
        "brand_name": [f"Fake brand {i % 5}" for i in range(N_ITEMS)],
        "product_name": [f"Fake product {i}" for i in range(N_ITEMS)],
        "thumbnail_url": "",
        "price": rng.uniform(5, 200, N_ITEMS).round(2),
        "avg_item_sentiment": rng.uniform(0, 1, N_ITEMS).round(3),
        "item_review_count": rng.integers(1, 50, N_ITEMS),
    })
    now = pd.Timestamp("2026-12-01")
    history = pd.DataFrame([
        {
            "customer_id": str(1000 + u),
            "product_id": items.product_id[int(rng.integers(N_ITEMS))],
            "purchased_at": now - pd.Timedelta(days=int(rng.integers(1, 300))),
            "total_reviews_so_far": n + 1,
            "avg_price_preference": float(rng.uniform(10, 150)),
            "positive_review_ratio": float(rng.uniform(0, 1)),
        }
        for u in range(N_USERS) for n in range(5)
    ])
    items.to_parquet(root / "data_menu/item_lookup.parquet", index=False)
    history.to_parquet(root / "data_menu/user_history.parquet", index=False)

    encoders = {
        "user_encoder": LabelEncoder().fit(history.customer_id.unique()),
        "item_encoder": LabelEncoder().fit(items.product_id),
        "cat_encoder": LabelEncoder().fit(categories),
    }
    for name, enc in encoders.items():
        joblib.dump(enc, root / f"encoders/{name}.pkl")

    columns = ["total_reviews_so_far", "avg_price_preference", "positive_review_ratio",
               "price", "avg_item_sentiment"]
    joblib.dump(
        StandardScaler().fit(pd.DataFrame(rng.uniform(0, 100, (50, 5)), columns=columns)),
        root / "scalers/scaler.pkl",
    )
    # +1 mỗi bảng: chỗ cho ID chưa thấy lúc train (loaders.py)
    model = TwoTowerModel(N_USERS + 1, N_ITEMS + 1, N_CATEGORIES + 1, embedding_dim=32)
    torch.save(model.state_dict(), root / "model/best_two_tower.pt")
    return root


def make_nlp(out: Path) -> Path:
    """Model phân loại 3 lớp cùng kiến trúc/tokenizer với PhoBERT (RoBERTa + BPE)."""
    import torch
    from transformers import PhobertTokenizer, RobertaConfig, RobertaForSequenceClassification

    torch.manual_seed(SEED)
    root = out / "artifacts/nlp_models/phobert/version_001"
    _mark(root)
    words = ["hàng", "tốt", "xấu", "giao", "nhanh", "chậm", "rất", "không", "sản", "phẩm"]
    vocab = root / "vocab.txt"
    merges = root / "bpe.codes"
    vocab.write_text("".join(f"{w} 1\n" for w in words), encoding="utf-8")
    merges.write_text("t ố 1\n", encoding="utf-8")
    tokenizer = PhobertTokenizer(str(vocab), str(merges))
    config = RobertaConfig(
        vocab_size=len(tokenizer), hidden_size=16, num_hidden_layers=1, num_attention_heads=2,
        intermediate_size=32, max_position_embeddings=258, num_labels=3, type_vocab_size=1,
    )
    RobertaForSequenceClassification(config).save_pretrained(root)
    tokenizer.save_pretrained(root)
    return root


def make_embedding(out: Path) -> Path:
    """Model câu tí hon để RAG của agent khởi tạo mà không tải model thật."""
    import torch
    from transformers import BertConfig, BertModel, BertTokenizer

    torch.manual_seed(SEED)
    root = out / "artifacts/embedding"
    _mark(root)
    vocab = root / "vocab.txt"
    letters = "abcdefghijklmnopqrstuvwxyz0123456789"
    tokens = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]", *letters, *(f"##{c}" for c in letters)]
    vocab.write_text("\n".join(tokens), encoding="utf-8")
    BertTokenizer(str(vocab)).save_pretrained(root)
    BertModel(BertConfig(
        vocab_size=len(tokens), hidden_size=16, num_hidden_layers=1, num_attention_heads=2,
        intermediate_size=32, max_position_embeddings=512,
    )).save_pretrained(root)
    return root


MAKERS = {"recsys": make_recsys, "nlp": make_nlp, "embedding": make_embedding}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("kind", choices=sorted(MAKERS))
    parser.add_argument("--out", type=Path, required=True, help="thư mục gốc (tương đương /app)")
    args = parser.parse_args()
    # Không ghi đè artifact thật: chỉ ghi vào thư mục trống hoặc thư mục giả đã đánh dấu
    for existing in args.out.glob("artifacts/**/*.p[kt]*"):
        if not any((p / MARKER).exists() for p in existing.parents):
            parser.error(f"{existing} không phải artifact giả — chọn --out khác")
    print(MAKERS[args.kind](args.out))


if __name__ == "__main__":
    main()
