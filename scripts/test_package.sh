#!/usr/bin/env bash
# Chạy test của một member uv workspace trong môi trường riêng của nó (REFACTOR_PLAN GĐ4).
#   scripts/test_package.sh agent-api [-- tham số pytest]
#   scripts/test_package.sh all
# Mỗi member pin phiên bản riêng (khai báo conflicts trong pyproject.toml gốc) nên không có
# một môi trường chung cho mọi test như trước: mỗi member một venv `.venvs/<member>` (đặt
# UV_PROJECT_ENVIRONMENT để đổi chỗ), chuyển member không phải cài lại.
set -euo pipefail
cd "$(dirname "$0")/.."

declare -A TESTS=(
  [ecom-common]="packages/ecom_common/tests"
  [ecom-events]="packages/ecom_events/tests"
  [agent-api]="services/agent/tests"
  [nlp-api]="services/nlp/tests"
  [catalog]="services/catalog/tests"
  [search]="services/search/tests"
  [payment-sim]="services/payment_sim/tests"
  [cart-order]="services/cart_order/tests"
  [review]="services/review/tests"
  [notification]="services/notification/tests"
  [recommendation]="services/recommendation/tests"
  [simulator]="tools/simulator/tests"
  [experiment]="services/experiment/tests"
  [identity]="services/identity/tests"
  [tracking-ingest]="services/tracking_ingest/tests"
  [recsys-api]="services/recsys/tests"
  [stream-consumer]="services/stream_consumer/tests"
  [recsys-ml]="ml/recsys/tests"
  [agent-eval]="ml/agent_eval/tests"
  [spark-jobs]="pipelines/spark_jobs/tests"
)

pkg="${1:?Dùng: scripts/test_package.sh <member>|all [-- tham số pytest]}"
shift
[[ "${1:-}" == "--" ]] && shift

if [[ "$pkg" == "all" ]]; then
  # Chạy hết mọi member rồi mới báo, không dừng ở member lỗi đầu tiên
  failed=()
  for p in "${!TESTS[@]}"; do UV_PROJECT_ENVIRONMENT= "$0" "$p" -- "$@" || failed+=("$p"); done
  [[ ${#failed[@]} -eq 0 ]] || { echo "Lỗi: ${failed[*]}"; exit 1; }
  exit 0
fi
paths="${TESTS[$pkg]:-}"
[[ -n "$paths" ]] || { echo "Member '$pkg' chưa có test (xem bảng TESTS)"; exit 0; }

# Không có Jaeger lúc test: exporter chờ retry tới cả phút khi pytest thoát
export OTEL_TRACES_EXPORTER="${OTEL_TRACES_EXPORTER:-none}"
export UV_PROJECT_ENVIRONMENT="${UV_PROJECT_ENVIRONMENT:-.venvs/$pkg}"
echo "== $pkg: $paths (venv $UV_PROJECT_ENVIRONMENT)"
# --frozen: dùng đúng uv.lock, không tự sửa lock (CI fail nếu lock cũ)
uv sync --frozen --package "$pkg" --quiet
# shellcheck disable=SC2086
uv run --frozen --no-sync --package "$pkg" pytest $paths "$@"
