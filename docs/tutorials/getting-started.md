# Bắt đầu (Getting started)

> Trạng thái: Draft · Ngày: 12/12/2026 · Kiểu Diátaxis: tutorial
> ⚠️ Mô tả trạng thái **sau lát cắt 0**. Trước khi refactor xong, làm theo `README.md` gốc.

## Yêu cầu
- Docker + Docker Compose v2, RAM ≥ 16 GB (profile `core,commerce`), ≥ 24 GB nếu bật `ai,data`.
- Python 3.10 (giữ theo REFACTOR_PLAN quyết định #8) + `uv`; Node LTS + `pnpm`.

## 1. Cấu hình
```bash
cp .env.example .env          # điền khóa API LLM nếu muốn gọi model API
```

## 2. Chạy nền tảng tối thiểu
```bash
docker compose --profile core --profile commerce up -d
# core: Traefik, Postgres app, Redis, Kafka, Schema Registry, Keycloak, identity, llm-gateway
uv run python tools/seed.py --sample   # 20 sản phẩm, 5 user mẫu
```

## 3. Chạy frontend
```bash
cd frontend && pnpm install && pnpm dev
```
Mở `http://shop.localhost`, `http://seller.localhost`, `http://ops.localhost` (Chrome/Firefox tự phân giải `*.localhost`; **Safari trên macOS** cần thêm vào `/etc/hosts`: `127.0.0.1 shop.localhost seller.localhost ops.localhost api.localhost auth.localhost`). Tài khoản mẫu trong `deploy/idp/README.md`.

## 4. Bật AI và dữ liệu (tùy chọn)
```bash
docker compose --profile ai --profile obs up -d     # recsys, agent, nlp, Prometheus, Grafana, Jaeger
docker compose --profile data up -d                 # Spark, Airflow, MinIO
```

## 5. Kiểm tra
```bash
uv run pytest -m "not e2e"
uv run python scripts/check_docs.py
```

## Tiếp theo
- Kiến trúc: `docs/architecture/ARCHITECTURE_V2.md`
- Quyết định: `docs/architecture/adr/README.md`
- Lộ trình: `docs/product/ROADMAP.md`
