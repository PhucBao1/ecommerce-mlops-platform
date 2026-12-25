# CLAUDE.md — hướng dẫn cho Claude Code trong repo này

Dự án: sàn TMĐT mô phỏng (storefront / seller / ops) + nền tảng MLOps (recsys, search, agent, forecast, fraud). Mục tiêu: portfolio MLE/MLOps/AI Engineer, luận văn, sản phẩm chạy thật. Tài liệu viết bằng **tiếng Việt**; code, tên bảng, API, event bằng **tiếng Anh** theo `docs/architecture/GLOSSARY.md`.

## Trạng thái hiện tại (25/12/2026)
- Lát 0: code xong, nằm ở các PR #13–#18 vào `dev` (chưa merge). Còn hoãn: US-0.10 AC2 (điểm eval), REFACTOR_PLAN GĐ3 và phần còn lại của GĐ4.
- Lát 1: code xong trên nhánh tích hợp `slice-1/integration` (chứa lát 0), chưa merge vào `dev`. AC đạt/chưa đạt và số đo: `docs/operations/launches/slice-1.md`.
- Lát 2: code xong trên `slice-2/integration` (chứa lát 0 và 1), chưa merge vào `dev`. AC, số đo, việc còn lại: `docs/operations/launches/slice-2.md`. LLM chỉ dùng OpenAI `gpt-6-luna` qua gateway.
- Đã gỡ `services/recsys`, `streamlit_app`, `stream_producer`, `stream_consumer`, Qdrant.
- Chỉ chạy local, chưa có EC2. Model cũ (dữ liệu Tiki) không còn; test dùng artifact giả của `tools/scripts/make_fake_artifacts.py`.

## Đọc gì trước khi làm
1. `docs/README.md` — mục lục.
2. `docs/product/ROADMAP.md` — lát cắt nào, service nào, design doc nào.
3. PRD của lát (`docs/product/prd/slice-<n>.md`) — user story `US-<n>.<k>` kèm tiêu chí Given/When/Then: **đây là định nghĩa "xong"**; viết test theo từng AC và ghi mã story (ví dụ `# US-1.8 AC1`) trong tên/docstring test.
4. Design doc của việc đang làm trong `docs/design/` (mỗi doc có mục "Liên quan" trỏ tới PRD và doc phụ thuộc).
5. Luôn tuân theo: `docs/architecture/API_GUIDELINES.md`, `docs/architecture/EVENT_GUIDELINES.md`, `docs/architecture/GLOSSARY.md`.
6. Quyết định kiến trúc: `docs/architecture/adr/README.md`. ADR **Accepted** không sửa; muốn đổi thì viết ADR mới.

## Quy tắc bắt buộc
- **Không push thẳng `main`** — `main` tự build và deploy lên EC2 qua `.github/workflows/docker_build.yml`. Nhánh làm việc chung là `dev`: tách nhánh `slice-<n>/<việc>` từ `dev`, mở PR vào `dev`; chỉ mở PR `dev` → `main` khi muốn chạy CI/CD và deploy.
- Commit **không** thêm dòng `Co-Authored-By`.
- Mỗi PR một loại thay đổi (dời file ≠ đổi logic) — xem `REFACTOR_PLAN.md`.
- Danh tính **chỉ** lấy từ JWT (`sub`, `azp`), không bao giờ nhận `user_id`/`customer_id` của người gọi trong body.
- Mọi `POST` tạo/đổi tiền hoặc hàng: bắt buộc `Idempotency-Key`.
- Service có DB nghiệp vụ phát event **qua outbox**; consumer phải idempotent (`docs/design/events-and-outbox.md`).
- Hành động ghi của agent: duyệt lưu ở server (`pending_actions`) hoặc khớp mandate; không tin "đã duyệt" từ client (`docs/design/agent-v2.md`, `delegation-and-mandates.md`).
- Mọi lời gọi LLM qua LLM gateway bằng alias (`chat-default`, `chat-cheap`, `judge`, `embed-default`), không gọi thẳng nhà cung cấp.
- Không đưa PII (tên, email, SĐT, địa chỉ) vào event, log, prompt, bảng Gold.
- **Nguồn dữ liệu (ADR-0012, ADR-0015):** Amazon Reviews 2023 (3 danh mục, full cho ML; tập con tới 20.000 sản phẩm cho storefront), REES46 (hành vi phiên), ViSpamReviews (NLP tiếng Việt). **Không dùng Tiki** — crawler và model dbt Tiki sẽ gỡ. Nội dung sản phẩm giữ **tiếng Anh gốc, không dịch**; giao diện tiếng Việt.
- **Dữ liệu trên AWS (ADR-0014):** dữ liệu đầy đủ ở S3, job nặng chạy trên EC2 spot cùng region; máy dev chạy mẫu nhỏ trên MinIO (`DATA_ENV=dev|aws`). Mỗi job Spark là script `spark-submit` độc lập, chạy lại được, để sau chuyển EMR Serverless không phải sửa logic.
- **Checkout bắt buộc đăng nhập** ở lát 1; guest checkout nằm ở backlog.
- Không commit `.env`, secret; pre-commit có gitleaks.
- Python **3.10** (giữ theo REFACTOR_PLAN); deps khai báo trong `pyproject.toml` của member uv workspace (không còn requirements.txt), sửa xong chạy `uv lock`; tiền là số nguyên cent USD, trường `*_cents` (ADR-0013; chỉ provider VNPay quy đổi sang VND); thời gian ISO-8601 UTC.

## Khi thay đổi thiết kế trong lúc code
- Sửa design doc tương ứng **trong cùng PR**; đổi trạng thái doc `Draft → Implemented` khi xong.
- Đổi hành vi so với tiêu chí chấp nhận trong PRD → sửa PRD trong cùng PR (không để code và PRD lệch nhau).
- Thêm event/endpoint/thuật ngữ mới: cập nhật EVENT_GUIDELINES / OpenAPI (`docs/reference/openapi/`) / GLOSSARY trước.
- Chạy `python scripts/check_docs.py --require-slices 0,1,2,3,4,5` — phải 0 lỗi (kiểm link, ADR, phủ service, tên event, thuật ngữ, khung design doc, runbook).

## Kiểm tra trước khi coi là xong
- `pytest` (unit + integration với Testcontainers theo `docs/quality/TEST_STRATEGY.md`); các ca bắt buộc của checkout ở mục 2.
- Thay đổi agent/prompt/model: chạy bộ eval rút gọn (`docs/design/agent-eval.md` mục 4.6).
- Service mới: `/health`, `/ready`, `/metrics`, trace OTel, theo `docs/operations/LAUNCH_CHECKLIST.md`.

## Những chỗ thiết kế còn ghi "kiểm khi làm"
Tìm cụm `kiểm khi làm` và `chưa research` trong `docs/design/` — đó là chỗ cần xác minh bằng tài liệu chính thức hoặc thử nghiệm trước khi cài đặt, rồi cập nhật lại doc.

## Lệnh hữu ích (sau lát 0)
```bash
make up PROFILES="commerce frontend"     # compose theo profile (compose-and-gateway)
make test PKG=agent-api                # test một member uv (all = tất cả); mỗi member một môi trường
make eval-gate ENV_FILE=data/dev/local.env   # cổng trợ lý lớp 1; stack riêng: make eval-build, eval-up LLM=bad, xong thì eval-down
make forecast-backtest                  # bảng nhu cầu ngày + backtest (vài giờ CPU); make forecast: dự báo 14 ngày
make e2e-agent ENV_FILE=data/dev/local.env   # E2E trợ lý với model giả
uv run python scripts/check_docs.py --require-slices 0,1,2,3,4,5
cd frontend && pnpm dev
```
Trước lát 0, chạy theo `README.md` gốc.
