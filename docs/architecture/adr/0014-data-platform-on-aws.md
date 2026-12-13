# ADR-0014: Dữ liệu đầy đủ trên S3; xử lý trên EC2 spot trước, dịch vụ quản lý của AWS sau

Trạng thái: **Accepted** · Ngày chấp nhận: 13/12/2026 · Phiên bản: 1 · Người quyết định: chủ dự án
Liên quan: [ADR-0012](0012-data-sources-amazon-rees46-vispam.md); [ADR-0003](0003-compose-first-k8s-later.md); design doc [data-foundation](../../design/data-foundation.md); [COST](../../operations/COST.md); ARCHITECTURE_V2 mục 16.3

## Bối cảnh
- Toàn bộ Amazon Reviews 2023 là 750 GB. Ba danh mục dự án dùng chỉ là một phần, nhưng có thể không vừa đĩa máy dev.
- Repo đã có hạ tầng AWS ở region `ap-southeast-1`: bucket `${project_name}-lakehouse` có bật versioning, RDS (đang làm Iceberg JDBC catalog), EC2, ECR, GPU spot cho vLLM. VPC có subnet công khai và subnet riêng, chưa có NAT (`terraform/phase1`).
- Chính sách chi phí: cloud chỉ bật khi cần (COST.md).
- Tải từ S3 xuống một EC2 cùng region không tốn phí truyền dữ liệu. Tải ra Internet thì có phí ([S3 — billing](https://docs.aws.amazon.com/AmazonS3/latest/userguide/aws-billing-reports.html) 📗).
- Chủ dự án muốn làm theo hai bước: đầu tiên là phương án A (S3 + EC2 spot), sau đó chuyển sang phương án C (dịch vụ quản lý).

## Các phương án
| Phương án | Ưu | Nhược |
|---|---|---|
| **A. S3 + job trên EC2 spot cùng region; máy dev dùng mẫu nhỏ trên MinIO** | Rẻ; dùng lại Spark/Docker đang có; không tốn phí tải dữ liệu ra | Tự lo máy, tự xử lý khi spot bị thu hồi |
| B. S3 lưu, xử lý ở máy local | Đơn giản nhất | Mỗi lần đọc dữ liệu đầy đủ về máy đều tốn phí egress |
| **C. Dịch vụ quản lý: EMR Serverless (Spark), Glue, SageMaker** | Không quản lý máy; hợp để ghi CV | Đắt hơn; thêm IAM và cấu hình; catalog Iceberg có thể phải đổi |

## Quyết định
**Bước 1 — phương án A (lát 1–3):**
- Bronze, Silver, Gold đầy đủ nằm ở S3 (`s3://${project_name}-lakehouse/`). Iceberg giữ JDBC catalog trên RDS như hiện tại.
- Job nặng (nạp Amazon, Silver/Gold đầy đủ, train trên dữ liệu đầy đủ, dịch catalog) chạy trong container trên EC2 spot cùng region. Script bật máy, chạy, rồi tắt.
- Spot có thể bị thu hồi. EC2 báo trước hai phút ([EC2 — Spot interruption notices](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/spot-instance-termination-notices.html) 📗), nên job phải chạy lại được: ghi theo phân vùng hoặc lô, có checkpoint, và mỗi lần ghi Iceberg là một commit nguyên tử.
- Thêm **S3 gateway endpoint** vào VPC, để máy ở subnet riêng đọc S3 không phải qua NAT. Có trang hướng dẫn cộng đồng cảnh báo đi qua NAT gateway bị tính thêm phí xử lý theo GB ([AWS Builder Center](https://builder.aws.com/content/3Jq0TTMWeD5JuwSCuR7symXaPy5/aws-data-transfer-cheat-sheet) 📙).
- Máy dev chạy **mẫu dev** trên MinIO: tập con 20.000 sản phẩm cùng review của chúng, cộng 1% user chọn bằng hàm băm. Mọi pipeline chạy được trên cả hai môi trường chỉ bằng đổi cấu hình (`DATA_ENV=dev|aws`).

**Bước 2 — phương án C (sau khi pipeline bước 1 ổn định, dự kiến lát 4–5):**
- Chuyển job Spark sang **EMR Serverless**. EMR Serverless hỗ trợ Iceberg, với metastore là Glue Data Catalog hoặc một metastore ngoài ([EMR Serverless — Iceberg](https://docs.aws.amazon.com/emr/latest/EMR-Serverless-UserGuide/using-iceberg.html) 📗).
- Training có thể chuyển sang SageMaker. Đây là tùy chọn, chỉ làm khi có lý do đo được.
- Điều kiện để chuyển dễ: ngay từ bước 1, mỗi job là một script `spark-submit` độc lập. Đường dẫn, catalog và tài nguyên lấy từ tham số, không dựa vào trạng thái của máy.

## Hệ quả
- Terraform thêm: S3 gateway endpoint; launch template EC2 spot cho job dữ liệu (dùng lại cách làm của `phase2`); IAM role chỉ đọc/ghi đúng prefix của bucket.
- Airflow ở bước 1 gọi job qua SSM hoặc Docker trên EC2. Ở bước 2 đổi sang operator của EMR Serverless, logic job giữ nguyên.
- **Câu hỏi để ở bước 2:** giữ JDBC catalog trên RDS hay chuyển sang Glue Data Catalog. Theo tài liệu trên, EMR Serverless hỗ trợ cả hai kiểu, nhưng cần kiểm Iceberg JDBC catalog chạy được với cấu hình mạng của EMR Serverless (phải truy cập được RDS trong VPC).
- Chi phí S3 và giờ EC2 ghi vào COST.md mục 3b. Bucket đã bật versioning, nên dữ liệu ghi đè vẫn giữ bản cũ và tốn dung lượng: cần lifecycle rule xóa phiên bản cũ của Bronze.
- Đo dung lượng thật của ba danh mục ngay lần nạp đầu, rồi ghi vào data-foundation.
