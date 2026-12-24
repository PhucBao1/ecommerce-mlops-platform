# ADR-0017: Service gợi ý mới `recommendation`, tách khỏi `recsys` cũ

Trạng thái: **Proposed** · Ngày đề xuất: 24/12/2026 · Phiên bản: 1 · Người quyết định: chủ dự án (chưa duyệt)
Liên quan: [recsys-v2](../../design/recsys-v2.md), [ADR-0008](0008-postgres-single-instance-db-per-service.md), [ADR-0012](0012-data-sources-amazon-rees46-vispam.md)

## Bối cảnh
- `services/recsys` nạp PyTorch, FAISS/Qdrant, Feast và artifact train trên dữ liệu Tiki. Artifact đó không còn, và dữ liệu Tiki đã bỏ (ADR-0012).
- `/recommend` cũ phải giữ tới hết lát 2 cho Streamlit và agent cũ (recsys-v2 mục 4.1).
- Tập đang bán có 20.000 sản phẩm: nhân một ma trận 20.000 dòng bằng NumPy là đủ, không cần chỉ mục vector.

## Các phương án
| Phương án | Ưu | Nhược |
|---|---|---|
| Thêm API mới vào `services/recsys` | Không thêm container | Image nặng; `/ready` phụ thuộc artifact không còn; lát 2 lại phải gỡ phần cũ ra |
| **Service mới, nhẹ, có DB riêng** | Image nhỏ, chỉ NumPy; cùng khuôn với các service lát 1; gỡ `recsys` cũ chỉ là xóa thư mục | Thêm hai container; hai service gợi ý cùng tồn tại tới hết lát 2 |

## Quyết định
- `services/recommendation` phục vụ `POST /v1/recommendations`, dữ liệu ở `recsys_db`, dựng từ event.
- Train nằm ở `ml/recsys/src/recsys/history` và chỉ xuất mảng NumPy, nên service không cần PyTorch.
- `services/recsys` không sửa thêm, gỡ cuối lát 2. Tên event giữ `recsys.recommendation.served.v1`.

## Hệ quả
- Khi tập sản phẩm lớn hơn nhiều (hàng trăm nghìn), phải đo lại và cân nhắc chỉ mục vector.
- Agent v2 (lát 2) gọi service mới, không gọi `/recommend`.
