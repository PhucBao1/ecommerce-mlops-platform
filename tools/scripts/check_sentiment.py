"""Kiểm nhanh PhoBERT thật trên câu tự soạn (nhãn máy, không thay cho tập đánh giá).

    SENTIMENT_MODEL_DIR=data/models/phobert-sentiment PYTHONPATH=services/nlp/src \\
        .venvs/nlp-api/bin/python tools/scripts/check_sentiment.py
"""

import unicodedata

from nlp_api.sentiment import get_phobert

# 1 tích cực, -1 tiêu cực, 0 trung tính
CASES = [
    ("Hàng đẹp, giao nhanh, đóng gói cẩn thận", 1), ("Tai nghe nghe hay, pin dùng cả tuần", 1),
    ("Rất hài lòng, sẽ ủng hộ shop tiếp", 1), ("Chất lượng tốt so với giá tiền", 1),
    ("Mình mua lần thứ ba rồi, vẫn ưng", 1), ("Không có gì để chê", 1),
    ("Ốp vừa khít máy, cầm chắc tay", 1), ("Đèn sáng dịu, bé nhà mình thích lắm", 1),
    ("Dùng được hai ngày thì hỏng", -1), ("Chất lượng kém, không đáng tiền", -1),
    ("Giao sai màu, nhắn shop không trả lời", -1), ("Pin tụt nhanh, sạc mãi không đầy", -1),
    ("Hàng không giống hình, thất vọng", -1), ("Vải mỏng, giặt một lần đã xù lông", -1),
    ("Đừng mua, phí tiền", -1), ("Âm thanh rè, đeo đau tai", -1),
    ("Không tốt như mình nghĩ", -1), ("Hộp móp, sản phẩm trầy xước", -1),
    ("Tạm được, không có gì nổi bật", 0), ("Bình thường, đúng với giá", 0),
    ("Mới nhận hàng, chưa dùng thử", 0), ("Màu hơi khác hình nhưng dùng ổn", 0),
]


def plain(text: str) -> str:
    text = unicodedata.normalize("NFD", text).replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in text if not unicodedata.combining(c))


def main() -> None:
    model = get_phobert()
    segment = model._segment
    for name, change, segmented in (("có dấu, tách từ", str, True), ("có dấu, không tách từ", str, False),
                                    ("không dấu, tách từ", plain, True)):
        model._segment = segment if segmented else str
        scores = [(text, label, model.score(change(text))) for text, label in CASES]
        polar = [(t, y, s) for t, y, s in scores if y]
        wrong = [f"{t} → {s:+.2f}" for t, y, s in polar if y * s <= 0]
        print(f"{name}: đúng chiều {len(polar) - len(wrong)}/{len(polar)}", *wrong, sep="\n    ")
        if segmented and change is str:
            print("  trung tính:", *(f"{t} → {s:+.2f}" for t, y, s in scores if not y), sep="\n    ")


if __name__ == "__main__":
    main()
