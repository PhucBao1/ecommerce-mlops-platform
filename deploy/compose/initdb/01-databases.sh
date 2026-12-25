#!/bin/bash
# Tạo database + user riêng cho từng service (ADR-0008). Tự chạy khi volume postgres-app
# còn trống (cơ chế /docker-entrypoint-initdb.d); volume đã có thì chạy `make db-init` để tạo
# database còn thiếu — chạy lại được, không đụng database đã có.
# Mật khẩu đọc từ biến <SERVICE>_DB_PASSWORD; bỏ trống thì bỏ qua service đó.
set -euo pipefail

create_db() {
  local db="$1" user="$2" password="$3" extension="${4:-}"
  if [ -z "$password" ]; then
    echo "initdb: bỏ qua ${db} (chưa đặt mật khẩu)"
    return
  fi
  if [ "$(psql -tA --username "$POSTGRES_USER" --dbname postgres \
          -c "SELECT 1 FROM pg_database WHERE datname = '${db}'")" = 1 ]; then
    echo "initdb: ${db} đã có, bỏ qua"
    return
  fi
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
       -v db="$db" -v usr="$user" -v pw="$password" <<'SQL'
CREATE ROLE :"usr" LOGIN PASSWORD :'pw';
CREATE DATABASE :"db" OWNER :"usr";
REVOKE ALL ON DATABASE :"db" FROM PUBLIC;
SQL
  if [ -n "$extension" ]; then
    psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$db" \
         -c "CREATE EXTENSION IF NOT EXISTS ${extension};"
  fi
  echo "initdb: tạo ${db} (user ${user})"
}

create_db identity_db     identity     "${IDENTITY_DB_PASSWORD:-}"
create_db keycloak_db     keycloak     "${KEYCLOAK_DB_PASSWORD:-}"
create_db catalog_db      catalog      "${CATALOG_DB_PASSWORD:-}"
create_db search_db       search       "${SEARCH_DB_PASSWORD:-}" vector
create_db order_db        cart_order   "${ORDER_DB_PASSWORD:-}"
create_db payment_db      payment      "${PAYMENT_DB_PASSWORD:-}"
create_db review_db       review       "${REVIEW_DB_PASSWORD:-}"
create_db recsys_db       recsys       "${RECSYS_DB_PASSWORD:-}"
create_db experiment_db   experiment   "${EXPERIMENT_DB_PASSWORD:-}"
create_db notification_db notification "${NOTIFICATION_DB_PASSWORD:-}"
create_db enrichment_db   enrichment   "${ENRICHMENT_DB_PASSWORD:-}"
create_db agent_db        agent        "${AGENT_DB_PASSWORD:-}"
create_db litellm_db      litellm      "${LITELLM_DB_PASSWORD:-}"
