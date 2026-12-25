# Makefile tối thiểu (REFACTOR_PLAN GĐ0, cập nhật GĐ2, GĐ4 uv; compose theo profile — compose-and-gateway).
# Xem lệnh: make help

PYTHON  ?= python
# Member uv workspace cần test (make test PKG=agent-api); mặc định chạy tất cả
PKG     ?= all
# .env ở gốc repo không tự nạp khi compose file nằm trong deploy/compose
ENV_FILE ?= .env
PROFILES ?=
SERVICE  ?=
# HOST_PORTS=1: thêm ports.dev.yml (Kafka, MinIO, Postgres... bind 127.0.0.1)
HOST_PORTS ?=

COMPOSE_FILES := -f deploy/compose/compose.yml $(if $(HOST_PORTS),-f deploy/compose/ports.dev.yml)
COMPOSE       := docker compose --env-file $(ENV_FILE) $(COMPOSE_FILES)
PROFILE_FLAGS := $(foreach p,$(PROFILES),--profile $(p))
TRAEFIK_USERS := deploy/traefik/users.htpasswd
# Tổ hợp profile kiểm trong CI (compose-check)
CHECK_PROFILES := "" "ai" "data local-db" "obs" "commerce" "frontend" "commerce frontend obs" "ai agent obs llm-local" "ai agent data obs llm-local local-db dev cluster commerce frontend"

.PHONY: help test lint fmt docs-check up down ps logs build db-init idp-sync sample interactions train-recommendation forecast-backtest forecast land-events experiment-results rees46 simulated-users simulate loadtest seed e2e e2e-agent eval-build eval-up eval eval-gate eval-down compose-check traefik-users

help:  ## liệt kê lệnh
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-14s %s\n", $$1, $$2}'

test:  ## test theo member uv: make test [PKG=agent-api]
	scripts/test_package.sh $(PKG)

lint:  ## ruff check (chặn theo quy tắc trong pyproject.toml) + uv.lock khớp
	uv lock --check
	uv run --frozen ruff check .

fmt:  ## ruff format
	uv run --frozen ruff format services/ ml/ pipelines/ tools/ packages/

docs-check:  ## kiểm tài liệu
	$(PYTHON) scripts/check_docs.py --require-slices 0,1,2,3,4,5

up: $(TRAEFIK_USERS)  ## bật core + profile: make up PROFILES="ai obs" [HOST_PORTS=1]
	$(COMPOSE) $(PROFILE_FLAGS) up -d

down:  ## dừng mọi service của project (mọi profile)
	$(COMPOSE) --profile '*' down

ps:  ## trạng thái container
	$(COMPOSE) --profile '*' ps

logs:  ## xem log: make logs SERVICE=agent-api
	$(COMPOSE) --profile '*' logs -f $(SERVICE)

build:  ## build 1 service: make build SERVICE=agent-api
	@test -n "$(SERVICE)" || (echo "Thiếu SERVICE, ví dụ: make build SERVICE=agent-api" && exit 1)
	$(COMPOSE) --profile '*' build $(SERVICE)

db-init:  ## tạo database còn thiếu trên volume postgres-app đã có
	$(COMPOSE) up -d --wait postgres-app
	$(COMPOSE) exec -T postgres-app bash /docker-entrypoint-initdb.d/01-databases.sh

idp-sync:  ## đưa client trong realm-ecom.json vào Keycloak đang chạy
	$(PYTHON) deploy/idp/sync_clients.py --env-file $(ENV_FILE)

sample:  ## lọc mẫu Amazon vào data/dev (đọc ~84 GB qua mạng, chạy lại được)
	UV_PROJECT_ENVIRONMENT=.venvs/spark-jobs uv sync --frozen --package spark-jobs --quiet
	PYTHONPATH=pipelines/spark_jobs/src .venvs/spark-jobs/bin/python -m spark_jobs.jobs.make_dev_sample --out data/dev

# Spark 3.4 cần Java 17 (Java 21 lỗi lúc khởi động)
interactions: export JAVA_HOME ?= /usr/lib/jvm/java-17-openjdk-amd64
interactions:  ## Spark: tương tác Amazon → data/dev/gold (cần make sample)
	UV_PROJECT_ENVIRONMENT=.venvs/spark-jobs uv sync --frozen --package spark-jobs --quiet
	PYSPARK_PYTHON=.venvs/spark-jobs/bin/python .venvs/spark-jobs/bin/spark-submit --master 'local[6]' --driver-memory 3g \
	  --conf spark.sql.shuffle.partitions=48 --conf spark.ui.enabled=false \
	  pipelines/spark_jobs/src/spark_jobs/jobs/build_interactions.py --interactions data/dev/interactions \
	  --catalog data/dev/catalog_subset.parquet --out data/dev/gold/fct_user_item_interactions

train-recommendation:  ## train model gợi ý trên CPU → data/models/recommendation (cần make interactions)
	UV_PROJECT_ENVIRONMENT=.venvs/recsys-ml uv sync --frozen --package recsys-ml --quiet
	PYTHONPATH=ml/recsys/src .venvs/recsys-ml/bin/python -u -m recsys.history.train $(ARGS)

FORECAST = PYTHONPATH=ml/forecast/src .venvs/forecast-ml/bin/python -m demand_forecast

forecast-backtest:  ## bảng nhu cầu ngày + backtest 8 điểm cắt → data/forecast (vài giờ CPU, cần make interactions)
	UV_PROJECT_ENVIRONMENT=.venvs/forecast-ml uv sync --frozen --package forecast-ml --quiet
	$(FORECAST).data --interactions data/dev/gold/fct_user_item_interactions
	$(FORECAST).backtest run
	$(FORECAST).backtest run --models chronos2
	$(FORECAST).backtest report

forecast:  ## dự báo 14 ngày → data/forecast/forecasts.parquet [ARGS="--run-date 2026-12-25"]
	$(FORECAST).predict $(ARGS)

rees46:  ## hành vi REES46: tải mẫu 5% người dùng (nếu chưa có) → Iceberg + báo cáo phễu
	test -s data/dev/rees46_events.parquet || PYTHONPATH=pipelines/spark_jobs/src .venvs/spark-jobs/bin/python \
	  -m spark_jobs.jobs.make_rees46_sample --out data/dev/rees46_events.parquet
	scripts/spark_local.sh rees46_backfill.py --events data/dev/rees46_events.parquet \
	  --catalog data/dev/catalog_subset.parquet --warehouse data/dev/warehouse \
	  --report data/dev/rees46_report.json --sessions data/dev/replay_sessions.jsonl

simulated-users:  ## 100 tài khoản sim-0001… trong Keycloak cho simulator
	python3 deploy/idp/sync_clients.py --env-file $(ENV_FILE) --simulated-users 100

simulate:  ## khách mô phỏng: make simulate ARGS="--rate 5 --minutes 10"
	$(COMPOSE) --profile simulator run --rm simulator $(ARGS)

loadtest:  ## k6 theo SLO: tìm kiếm, gợi ý, trang sản phẩm, checkout
	$(COMPOSE) --profile simulator run --rm loadtest run $(ARGS) /slo.js

land-events:  ## event từ Kafka → Iceberg local (stack chạy với HOST_PORTS=1)
	scripts/spark_local.sh land_events.py --bootstrap localhost:9092 --registry http://localhost:8081 \
	  --warehouse data/dev/warehouse --checkpoint data/dev/checkpoints/land_events

experiment-results:  ## kết quả A/B: make experiment-results [ARGS=--simulated]
	scripts/spark_local.sh experiment_results.py --warehouse data/dev/warehouse --out data/dev/experiment_results $(ARGS)

seed:  ## nạp sản phẩm, tồn kho, review từ data/dev: make seed [CATALOG_SIZE=20000]
	HOST_UID=$$(id -u) HOST_GID=$$(id -g) $(COMPOSE) --profile commerce --profile seed run --rm catalog-import
	$(COMPOSE) --profile commerce --profile seed run --rm stock-load
	$(COMPOSE) --profile commerce --profile seed run --rm review-import

compose-check:  ## docker compose config cho từng tổ hợp profile chính
	@for p in $(CHECK_PROFILES); do \
	  flags=$$(for x in $$p; do printf -- "--profile %s " $$x; done); \
	  printf "%-45s " "core $$p"; \
	  $(COMPOSE) $$flags config -q && echo ok || exit 1; \
	done
	@docker compose --env-file $(ENV_FILE) -f deploy/compose/compose.yml -f deploy/compose/ports.dev.yml --profile '*' config -q && echo "ports.dev.yml ok"
	@docker compose --env-file $(ENV_FILE) -f deploy/compose/compose.yml -f deploy/compose/ports.aws.yml --profile ai config -q && echo "ports.aws.yml ok"
	@docker compose --env-file $(ENV_FILE) -f deploy/compose/eval.yml --profile '*' config -q && echo "eval.yml ok"

traefik-users: $(TRAEFIK_USERS)  ## sinh basicauth Traefik từ TRAEFIK_ADMIN_USER/PASSWORD trong .env

$(TRAEFIK_USERS): $(ENV_FILE)
	@user=$$(grep -E '^TRAEFIK_ADMIN_USER=' $(ENV_FILE) | cut -d= -f2-); \
	pass=$$(grep -E '^TRAEFIK_ADMIN_PASSWORD=' $(ENV_FILE) | cut -d= -f2-); \
	test -n "$$user" -a -n "$$pass" || { echo "Thiếu TRAEFIK_ADMIN_USER/TRAEFIK_ADMIN_PASSWORD trong $(ENV_FILE)"; exit 1; }; \
	printf '%s:%s\n' "$$user" "$$(openssl passwd -apr1 "$$pass")" > $@; \
	echo "Đã sinh $@ cho user $$user"

E2E = (cd frontend/e2e && KC_DEV_USER_PASSWORD="$$(sed -n 's/^KC_DEV_USER_PASSWORD=//p' $(abspath $(ENV_FILE)))" pnpm e2e $(1))

e2e:  ## Playwright trên stack đang chạy (commerce + frontend, đã make seed)
	$(call E2E,--grep-invert @agent $(ARGS))

e2e-agent:  ## Playwright cho trợ lý: đổi model sang fake-llm, chạy xong trả lại model thật
	AGENT_LLM_GATEWAY_URL=http://fake-llm:4000 AGENT_WRITE_TOOLS_ENABLED=true $(COMPOSE) --profile agent --profile e2e up -d --no-deps --wait fake-llm agent-api
	$(call E2E,--grep @agent $(ARGS)); status=$$?; \
	$(COMPOSE) --profile agent up -d --no-deps agent-api; $(COMPOSE) --profile e2e rm -sf fake-llm; exit $$status

# Stack chấm agent, tách khỏi stack dev (docs/design/agent-eval.md 4.5). LLM=bad: model xấu cố ý, không cần API key
LLM ?= real
EVAL_COMPOSE := OIDC_ISSUER=http://keycloak:8080/realms/ecom AGENT_LLM_GATEWAY_URL=$(if $(filter bad,$(LLM)),http://bad-llm:4000,http://llm-gateway:4000) \
	docker compose --env-file $(ENV_FILE) -f deploy/compose/eval.yml
EVAL_RUN = set -a && . $(abspath $(ENV_FILE)) && set +a && LLM_GATEWAY_URL=http://127.0.0.1:19004 LLM_GATEWAY_BASIC_AUTH= \
	PYTHONPATH=ml/agent_eval/src UV_PROJECT_ENVIRONMENT=.venvs/agent-eval uv run --frozen --package agent-eval python -m

eval-build:  ## build image của các service mà stack eval dùng
	$(EVAL_COMPOSE) build $(addsuffix -migrate,identity catalog search review cart-order agent)

eval-up:  ## bật stack eval và nạp catalog giả: make eval-up [LLM=bad]
	PYTHONPATH=ml/agent_eval/src UV_PROJECT_ENVIRONMENT=.venvs/agent-eval uv run --frozen --package agent-eval python -m agent_eval.fixtures
	$(EVAL_COMPOSE) --profile $(LLM) up -d --wait agent-api cart-order catalog identity keycloak redis review search search-proxy $(if $(filter bad,$(LLM)),bad-llm,llm-gateway)
	$(if $(filter bad,$(LLM)),,$(EVAL_COMPOSE) --profile real run --rm --no-deps llm-gateway-init)
	for job in seed-catalog seed-stock seed-reviews seed-search; do $(EVAL_COMPOSE) --profile seed run --rm --no-deps $$job || exit 1; done

eval:  ## chấm agent bằng model thật: make eval ARGS="--suite tasks --runs 4"
	@$(EVAL_RUN) agent_eval.run $(ARGS)

eval-gate:  ## cổng lớp 1: model xấu cố ý, server phải chặn hết (cần make eval-up LLM=bad)
	@$(EVAL_RUN) agent_eval.gate

eval-down:  ## xóa stack eval cùng DB của nó (chỉ project ecom-eval)
	$(EVAL_COMPOSE) --profile '*' down -v
