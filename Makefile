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

.PHONY: help test lint fmt docs-check up down ps logs build compose-check traefik-users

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

logs:  ## xem log: make logs SERVICE=recsys-api
	$(COMPOSE) --profile '*' logs -f $(SERVICE)

build:  ## build 1 service: make build SERVICE=recsys-api
	@test -n "$(SERVICE)" || (echo "Thiếu SERVICE, ví dụ: make build SERVICE=recsys-api" && exit 1)
	$(COMPOSE) --profile '*' build $(SERVICE)

compose-check:  ## docker compose config cho từng tổ hợp profile chính
	@for p in $(CHECK_PROFILES); do \
	  flags=$$(for x in $$p; do printf -- "--profile %s " $$x; done); \
	  printf "%-45s " "core $$p"; \
	  $(COMPOSE) $$flags config -q && echo ok || exit 1; \
	done
	@docker compose --env-file $(ENV_FILE) -f deploy/compose/compose.yml -f deploy/compose/ports.dev.yml --profile '*' config -q && echo "ports.dev.yml ok"
	@docker compose --env-file $(ENV_FILE) -f deploy/compose/compose.yml -f deploy/compose/ports.aws.yml --profile ai config -q && echo "ports.aws.yml ok"

traefik-users: $(TRAEFIK_USERS)  ## sinh basicauth Traefik từ TRAEFIK_ADMIN_USER/PASSWORD trong .env

$(TRAEFIK_USERS): $(ENV_FILE)
	@user=$$(grep -E '^TRAEFIK_ADMIN_USER=' $(ENV_FILE) | cut -d= -f2-); \
	pass=$$(grep -E '^TRAEFIK_ADMIN_PASSWORD=' $(ENV_FILE) | cut -d= -f2-); \
	test -n "$$user" -a -n "$$pass" || { echo "Thiếu TRAEFIK_ADMIN_USER/TRAEFIK_ADMIN_PASSWORD trong $(ENV_FILE)"; exit 1; }; \
	printf '%s:%s\n' "$$user" "$$(openssl passwd -apr1 "$$pass")" > $@; \
	echo "Đã sinh $@ cho user $$user"
