# Báo cáo đối chiếu — Đợt 2, lát cắt 0

> Trạng thái: Final · Ngày: 12/12/2026 · Phạm vi: 6 design doc lát 0 + ADR-0011 + các tài liệu đợt 1 bị ảnh hưởng (52 file)

## 1. Đã làm trước khi viết
| Design doc | Code đọc lại | Nguồn chính thức đọc |
|---|---|---|
| repo-restructure | `pyproject.toml`, `.pre-commit-config.yaml`, `scripts/deploy_ec2.sh`, `k8s/recsys-api/*`, REFACTOR_PLAN | — |
| compose-and-gateway | `docker-compose.app.yml`, `nginx/recsys.conf`, `nginx/vllm.conf` | Traefik Docker provider |
| identity-and-auth | `agent_api` (đã đọc ở đợt trước) | Keycloak token exchange (đọc trọn), blog Keycloak 26.2 |
| llm-gateway | `docker-compose.app.yml`, `nginx/vllm.conf` | LiteLLM load balancing (đọc trọn) |
| frontend-foundation | Streamlit app | Auth.js/Better Auth (thông báo + bài cộng đồng), Phase Two, LogRocket |
| events-and-outbox | `avro_producer.py`, `stream.py`, `feedback_processor.py`, `new_reviews.avsc` | microservices.io (đã đọc ở đợt trước) |

## 2. Phát hiện làm thay đổi tài liệu đợt 1
| # | Phát hiện | Tài liệu bị sửa |
|---|---|---|
| F1 | Token exchange chuẩn (V2) của Keycloak **không** thêm claim `act`; ủy quyền có `act` chỉ là preview. Thiết kế cũ giả định token agent có `act`, `delegation_id`, `mode` | API_GUIDELINES mục 6, ARCHITECTURE_V2 mục 8/10/24 (R3), ADR-0005 → nhận diện agent bằng `azp`, chế độ ủy quyền tra ở `identity` |
| F2 | Token đổi được hết hạn cùng token user, không dùng được offline session → agent không thể tự mua định kỳ khi user không đăng nhập | identity-and-auth mục 4.6: mua định kỳ dời sang lát 5 |
| F3 | LiteLLM tự cân tải các deployment cùng `model_name` và thử theo `order` → thay được `nginx-vllm` (đang gán cứng IP) | RUNBOOKS RB-06, repo-restructure (đánh dấu xóa `deploy/nginx`) |
| F4 | Auth.js đã chuyển cho Better Auth duy trì, chỉ còn nhận vá bảo mật; v5 vẫn beta | ADR-0011 mới: next-auth v4 sau lớp bọc `packages/auth` |
| F5 | `avro_producer.py` tự chuyển sang JSON khi Schema Registry lỗi → trộn định dạng trên cùng topic | events-and-outbox: bỏ fallback với event nghiệp vụ |
| F6 | Consumer hiện tại không khử trùng và dùng `auto.offset.reset=latest` | events-and-outbox mục 4.3 |

## 3. Mâu thuẫn tìm được khi đọc chéo
| # | Mâu thuẫn | Giữa | Quyết định |
|---|---|---|---|
| M8 | SLO: ARCHITECTURE_V2 mục 17 ghi checkout ≥ 99%, token đầu < 2 s; SLO.md ghi 99,5% và < 3 s; SLO.md thiếu trang sản phẩm | ARCHITECTURE_V2 ↔ SLO.md | SLO.md là nguồn sự thật; mục 17 trỏ về SLO.md; thêm SLO trang sản phẩm. **Lỗi này đã có từ đợt 1 nhưng lần đọc chéo trước bỏ sót.** |
| M9 | Python 3.11 (getting-started) vs giữ 3.10 (REFACTOR_PLAN #8, `pyproject.toml`) | getting-started ↔ REFACTOR_PLAN | Giữ 3.10 |
| M10 | Gộp compose theo profile (ADR-0003) vs giữ 5 file (REFACTOR_PLAN #3) | ADR-0003 ↔ REFACTOR_PLAN | Không mâu thuẫn về đích; tách thời điểm: GĐ2 chỉ dời file, gộp ở `compose-and-gateway` |
| M11 | SECRETS_AND_ACCESS ghi "thêm gitleaks" — thực tế pre-commit đã có | SECRETS ↔ `.pre-commit-config.yaml` | Sửa: đã có ở pre-commit, thiếu ở CI |
| M12 | SECRETS_AND_ACCESS "chỉ SSM, không SSH" vs `scripts/deploy_ec2.sh` dùng SSH + copy `.env` | SECRETS ↔ code | Xóa script (repo-restructure) |
| M13 | identity-and-auth nhắc RB-08 chưa có | design ↔ RUNBOOKS | Thêm RB-08 |

## 4. Kiểm tra tự động
Script được mở rộng thêm 2 nhóm kiểm (tổng 8):
- **design**: đủ 10 mục theo mẫu; mọi file trong `docs/design/` có tên trong ROADMAP; đủ doc cho các lát chỉ định bằng `--require-slices`.
- **runbook**: mọi `RB-NN` được nhắc đều có trong RUNBOOKS.

| Lần chạy | Kết quả |
|---|---|
| Sau khi viết và sửa | 52 file · **0 lỗi** |
| Thử ngược (bản sao bị cài lỗi: xóa một doc, bỏ một mục, thêm doc lạ, nhắc RB-99) | Bắt đủ cả 5 lỗi cài vào |
| `--require-slices 0,1` | Báo thiếu 9 design doc lát 1 — đúng, chưa viết |

## 5. Còn chưa kiểm được
- Mọi chỗ ghi *"kiểm khi làm"* trong design doc: cấu hình ngân sách theo end-user của LiteLLM, tên cấu hình callback Prometheus/OTel của LiteLLM, công cụ sinh client OpenAPI, endpoint kiểm tương thích Schema Registry, `*.localhost` tự phân giải, phiên bản Compose trên EC2.
- Spike chạy thật cho token exchange và đăng nhập Next.js trong Docker — ADR-0005 và ADR-0011 giữ trạng thái Proposed tới khi có spike.
- Nguồn về tình trạng thư viện auth phần lớn là bài cộng đồng (📙).
