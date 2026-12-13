# Makefile tối thiểu (REFACTOR_PLAN GĐ0, cập nhật GĐ2).
# Xem lệnh: make help

PYTHON  ?= python
# .env ở gốc repo không tự nạp khi compose file nằm trong deploy/compose
COMPOSE ?= docker compose --env-file .env
SERVICE ?=

INFRA_FILE   := deploy/compose/infra.yml
APP_FILE     := deploy/compose/app.yml
BATCH_FILE   := deploy/compose/batch.dev.yml
MONITOR_FILE := deploy/compose/monitor.yml
ALL_FILES    := -f $(INFRA_FILE) -f $(APP_FILE) -f $(BATCH_FILE) -f $(MONITOR_FILE)

.PHONY: help test lint fmt docs-check up-infra up-app up-batch up-monitor build down

help:  ## liệt kê lệnh
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

test:  ## chạy unit test
	$(PYTHON) -m pytest

lint:  ## ruff check (chỉ báo)
	ruff check services/ ml/ pipelines/ tools/ packages/ --exit-zero

fmt:  ## ruff format
	ruff format services/ ml/ pipelines/ tools/ packages/

docs-check:  ## kiểm tài liệu
	$(PYTHON) scripts/check_docs.py --require-slices 0,1,2,3,4,5

up-infra:  ## compose infra (Kafka, Spark, Postgres, Redis, MinIO)
	$(COMPOSE) -f $(INFRA_FILE) up -d

up-app:  ## compose app (API services)
	$(COMPOSE) -f $(APP_FILE) up -d

up-batch:  ## compose Airflow (dev)
	$(COMPOSE) -f $(BATCH_FILE) up -d

up-monitor:  ## compose Prometheus + Grafana
	$(COMPOSE) -f $(MONITOR_FILE) up -d

build:  ## build 1 service: make build SERVICE=recsys-api
	@test -n "$(SERVICE)" || (echo "Thiếu SERVICE, ví dụ: make build SERVICE=recsys-api" && exit 1)
	$(COMPOSE) -f $(APP_FILE) build $(SERVICE)

down:  ## dừng mọi compose
	$(COMPOSE) $(ALL_FILES) down
