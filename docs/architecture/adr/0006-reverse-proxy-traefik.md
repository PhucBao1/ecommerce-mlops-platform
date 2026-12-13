# ADR-0006: Reverse proxy — Traefik

Trạng thái: **Proposed** · Ngày: 12/12/2026
Liên quan: ARCHITECTURE_V2 mục 16; ADR-0003

## Bối cảnh
- Nhiều service + 3 app frontend chạy trong Compose; xung đột cổng 3000 hiện tại; cần định tuyến theo host (`shop.localhost`, `seller.localhost`, `ops.localhost`, `api.localhost`), TLS khi lên EC2, rate limit cơ bản; sau này chuyển k8s.

## Các phương án
| Phương án | Ưu | Nhược |
|---|---|---|
| **Traefik** | Tự phát hiện container qua label Docker; cùng cách làm trên Kubernetes; ACME tự động; có middleware rate limit | Học cú pháp label/YAML |
| Nginx | Hiệu năng, kiểm soát tối đa | Cấu hình tay, reload khi thêm service, TLS cần Certbot |
| Caddy | Cấu hình ngắn nhất, HTTPS tự động | Không tự phát hiện container như Traefik |
| Kong | API gateway đầy đủ (plugin auth, rate limit) | Nặng hơn nhu cầu; *chưa research* — cân nhắc lại nếu cần API gateway cho agent bên ngoài (lát 5) |

Các bài so sánh 2026 đều nhận định Traefik hợp với nhiều service trong Docker Compose nhờ tự phát hiện qua label, còn Caddy hợp với VPS đơn giản ([ví dụ](https://dev.to/selfhostingsh/traefik-vs-nginx-which-reverse-proxy-to-self-host-2d3i), [ví dụ](https://dev.to/_6638a39c349d7e9c85ee20/nginx-vs-caddy-vs-traefik-2026-web-server-reverse-proxy-face-off-17hp)).

## Quyết định (đề xuất)
Dùng **Traefik** làm điểm vào duy nhất; chỉ Traefik expose cổng ra ngoài.

## Hệ quả
- Mỗi service khai báo route bằng label trong compose.
- Nguồn là blog cộng đồng (độ tin cậy trung bình); xác nhận lại bằng tài liệu chính thức của Traefik trong design doc `compose-and-gateway`.
