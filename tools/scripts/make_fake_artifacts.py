"""Sinh artifact GIẢ, rất nhỏ, để kiểm đường nạp model (US-0.10 AC1).

Trọng số ngẫu nhiên theo seed cố định: chỉ chứng minh service nạp được đúng file và trả lời
được, KHÔNG nói gì về chất lượng. Mỗi thư mục có file đánh dấu FAKE_ARTIFACTS; workflow deploy
(docker_build.yml) dừng nếu gặp file này.

Chạy trong venv của member tương ứng (mỗi member pin torch/transformers riêng):
    python tools/scripts/make_fake_artifacts.py nlp       --out /tmp/fake
"""

import argparse
from pathlib import Path

MARKER = "FAKE_ARTIFACTS"
SEED = 7


def _mark(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / MARKER).write_text("Artifact giả sinh bởi make_fake_artifacts.py — không deploy.\n")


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


MAKERS = {"nlp": make_nlp}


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
