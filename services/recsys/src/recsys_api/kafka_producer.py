import json
import logging

from ecom_common.kafka import build_producer, flush_on_exit

logger = logging.getLogger(__name__)

producer = build_producer()


def send_prediction_event(event: dict):
    producer.produce(
        topic="recsys_predictions", value=json.dumps(event).encode("utf-8")
    )
    # poll(0) chỉ phục vụ hàng đợi callback nội bộ (không chặn) — KHÔNG dùng
    # flush() ở đây vì flush() chờ broker xác nhận xong mới trả về, biến
    # mỗi prediction event thành 1 round-trip đồng bộ, phá mất batching.
    producer.poll(0)


# Chạy 1 lần lúc process tắt — gửi hết message còn trong hàng đợi.
flush_on_exit(producer, "kafka_producer")
