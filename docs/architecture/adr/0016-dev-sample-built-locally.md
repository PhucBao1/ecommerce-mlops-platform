# ADR-0016: Tạo mẫu dev trực tiếp trên máy local khi chưa có AWS

Trạng thái: **Accepted** · Ngày chấp nhận: 24/12/2026 · Phiên bản: 1 · Người quyết định: chủ dự án
Liên quan: bổ sung [ADR-0014](0014-data-platform-on-aws.md) (không thay); [data-foundation](../../design/data-foundation.md)

## Bối cảnh
- ADR-0014 quy định job `make_dev_sample` chạy trên AWS rồi tải mẫu về một lần. Hiện chưa có EC2 và chủ dự án chỉ chạy local.
- Đo 24/12/2026 trên Hugging Face: file metadata của 3 danh mục tổng 21,06 GB, file review tổng 63,37 GB; tốc độ tải thử khoảng 65 MB/s; máy dev còn 187 GB đĩa.

## Các phương án
| Phương án | Ưu | Nhược |
|---|---|---|
| Chờ AWS | Đúng ADR-0014 | Chặn cả lát 1 |
| Tải hết file thô rồi lọc | Chạy lại nhanh | Tốn hơn 80 GB đĩa |
| **Đọc luồng, lọc ngay, chỉ ghi phần giữ lại** | Không cần AWS, tốn ít đĩa | Chạy lại phải tải lại |

## Quyết định
- `make_dev_sample` đọc luồng HTTP từ Hugging Face, lọc từng dòng và chỉ ghi Parquet của tập con.
- Đầu ra cùng layout với bản chạy trên AWS (`DATA_ENV=dev`), nên job Bronze/Silver/Gold phía sau không biết mẫu được tạo ở đâu.
- Tầng dữ liệu đầy đủ (3 danh mục trên S3) vẫn theo ADR-0014, làm khi có AWS.

## Hệ quả
- Ở lát 1, mô hình gợi ý train trên tương tác của tập con, chưa phải toàn bộ 3 danh mục: báo cáo phải ghi rõ.
- Job phải chạy lại được sau khi đứt mạng: mỗi file nguồn là một phân vùng đầu ra, xong mới đánh dấu.
