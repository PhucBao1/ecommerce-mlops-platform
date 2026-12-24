# Chi phí (Cost / FinOps)

> Trạng thái: Draft · Ngày: 12/12/2026
> Chính sách của chủ dự án: chỉ bật cloud khi chạy demo; gọi API LLM để thử trước, chuyển local sau; lát 2 chỉ dùng GPT-6 Luna. **Các con số dưới là ngân sách tự đặt, không phải báo giá** — giá thực tế lấy từ trang giá nhà cung cấp lúc dùng.

## 1. Nguyên tắc
- Mọi tài nguyên cloud có tag `project=ecom-mlops`, `slice=<n>`; bật AWS Budgets cảnh báo.
- Môi trường cloud dựng/hạ bằng Terraform; mặc định **tắt**.
- GPU (vLLM) chỉ spot, chỉ bật khi đo/so sánh model local.
- Mọi lời gọi LLM qua gateway để có số liệu chi phí theo virtual key.

## 2. Ngân sách LLM theo virtual key (ADR-0007)
| Virtual key | `max_budget` | `budget_duration` | Ghi chú |
|---|---|---|---|
| agent-buyer | 5 USD | 1mo | Thử nghiệm + demo |
| agent-seller | 3 USD | 1mo | |
| data-agent | 3 USD | 1mo | |
| enrichment-jobs | 5 USD | 1mo | Chạy batch nhỏ, mẫu trước |
| eval | 5 USD | 1mo | Chạy đủ bộ tác vụ agent tốn khoảng 0,2 USD với GPT-6 Luna (đo 25/12/2026) |

## 3. Đo
- Chi phí LLM mỗi phiên agent, mỗi tác vụ eval, mỗi 1.000 sản phẩm enrichment → dashboard Grafana.
- Chi phí cloud mỗi lần demo (giờ chạy × loại máy) ghi vào `launches/slice-<n>.md`.

## 3b. Dữ liệu
- Dữ liệu đầy đủ đặt trên S3, xử lý trên EC2 spot cùng region ([ADR-0014](../architecture/adr/0014-data-platform-on-aws.md)): tải S3 → EC2 cùng region không mất phí truyền dữ liệu; **không** kéo dữ liệu đầy đủ về máy dev (phí egress), máy dev chỉ dùng mẫu.
- Bronze Amazon (3 danh mục) chiếm một phần của 750 GB toàn bộ bộ dữ liệu → đo dung lượng thật ở lần nạp đầu; xóa file tải tạm sau khi vào Bronze.
- Bucket lakehouse bật versioning → thêm lifecycle rule xóa phiên bản cũ (noncurrent) của Bronze/Silver, nếu không ghi đè sẽ nhân đôi dung lượng.
- Thêm S3 gateway endpoint để máy ở subnet riêng không đi qua NAT.
- Ghi mỗi lần chạy: GB lưu S3, giờ EC2 spot theo loại máy, giờ GPU dịch → `launches/slice-<n>.md`.
- Bước 2 (EMR Serverless, ADR-0014): so chi phí một lần chạy pipeline với bước 1 trước khi chuyển hẳn.

## 4. Khi nào chuyển sang model local
Khi bộ eval cho thấy model local đạt ngưỡng chất lượng của tác vụ (`EVAL_PLAN.md`) — lưu ý research về lượng tử hóa làm giảm chất lượng tiếng Việt (PRODUCT_RESEARCH mục G), nên phải đo trên tiếng Việt chứ không dựa vào benchmark tiếng Anh.
