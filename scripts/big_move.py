"""REFACTOR_PLAN GĐ2 — dời thư mục sang cấu trúc đích và sửa đường dẫn/import.

Chỉ di chuyển, không tách file (tách file và chia thư mục con `retrieval/`, `ranking/`... là GĐ3).
Mặc định chỉ in kế hoạch; `--apply` mới `git mv` và sửa file. Chạy trên nhánh sạch.

    python scripts/big_move.py            # xem kế hoạch
    python scripts/big_move.py --apply    # thực hiện
    python scripts/big_move.py --check    # sau khi apply: liệt kê chỗ còn trỏ đường dẫn cũ

Xoá script này sau khi GĐ2 merge.
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# (cũ, mới) — theo thứ tự; thư mục dời nguyên khối bằng `git mv`.
# Quyết định đặt tên: thư mục service theo GLOSSARY (`services/recsys`), package Python
# giữ tên cũ (`recsys_api`) để không trùng package `recsys` ở ml/ và import đổi ít nhất.
MOVES: list[tuple[str, str | None]] = [
    # --- services ---
    ("src/serving/recsys_api", "services/recsys/src/recsys_api"),
    ("services/recsys/src/recsys_api/Dockerfile", "services/recsys/Dockerfile"),
    ("services/recsys/src/recsys_api/Dockerfile.gpu", "services/recsys/Dockerfile.gpu"),
    ("services/recsys/src/recsys_api/requirements.txt", "services/recsys/requirements.txt"),
    ("services/recsys/src/recsys_api/requirements-gpu.txt", "services/recsys/requirements-gpu.txt"),
    ("services/recsys/src/recsys_api/README.md", "services/recsys/README.md"),
    ("src/serving/agent_api/eval", "ml/agent_eval/src/agent_eval"),
    ("ml/agent_eval/src/agent_eval/requirements-eval.txt", "ml/agent_eval/requirements.txt"),
    ("src/serving/agent_api", "services/agent/src/agent_api"),
    ("services/agent/src/agent_api/requirements.txt", "services/agent/requirements.txt"),
    ("services/agent/src/agent_api/README.md", "services/agent/README.md"),
    ("docker/Dockerfile.agent_api", "services/agent/Dockerfile"),
    ("docker/entrypoint.agent_api.sh", "services/agent/entrypoint.sh"),
    ("src/serving/nlp_api", "services/nlp/src/nlp_api"),
    ("services/nlp/src/nlp_api/Dockerfile", "services/nlp/Dockerfile"),
    ("services/nlp/src/nlp_api/requirements.txt", "services/nlp/requirements.txt"),
    ("src/serving/streamlit_app", "services/streamlit_app"),
    ("src/data_pipeline/streaming/producer", "services/stream_producer/src/stream_producer"),
    ("services/stream_producer/src/stream_producer/Dockerfile", "services/stream_producer/Dockerfile"),
    ("services/stream_producer/src/stream_producer/requirements.txt", "services/stream_producer/requirements.txt"),
    ("src/data_pipeline/streaming/consumer", "services/stream_consumer/src/stream_consumer"),
    ("services/stream_consumer/src/stream_consumer/Dockerfile", "services/stream_consumer/Dockerfile"),
    ("services/stream_consumer/src/stream_consumer/requirements.txt", "services/stream_consumer/requirements.txt"),
    ("src/data_pipeline/streaming/feedback_processor.py", "services/stream_consumer/src/stream_consumer/feedback_processor.py"),
    ("src/data_pipeline/streaming/prediction_consumer.py", "services/stream_consumer/src/stream_consumer/prediction_consumer.py"),
    ("src/data_pipeline/streaming/README.md", "services/stream_consumer/README.md"),
    ("src/data_pipeline/streaming/schemas", "packages/ecom_common/src/ecom_common/schemas"),
    ("src/data_pipeline/streaming/__init__.py", None),  # None = git rm
    # --- pipelines ---
    ("src/data_pipeline", "pipelines/spark_jobs/src/spark_jobs"),
    ("pipelines/spark_jobs/src/spark_jobs/README.md", "pipelines/spark_jobs/README.md"),
    ("spark/Dockerfile.spark", "pipelines/spark_jobs/Dockerfile"),
    ("spark/conf", "pipelines/spark_jobs/conf"),
    ("spark/entrypoint.sh", "pipelines/spark_jobs/entrypoint.sh"),
    ("spark/requirements.txt", "pipelines/spark_jobs/requirements.txt"),
    ("airflow", "pipelines/airflow"),
    ("docker/Dockerfile.airflow", "pipelines/airflow/Dockerfile"),
    ("dbt_project", "pipelines/dbt"),
    ("docker/Dockerfile.dbt", "pipelines/dbt/Dockerfile"),
    # --- ml ---
    ("src/ml_models/recsys", "ml/recsys/src/recsys"),
    ("ml/recsys/src/recsys/README.md", "ml/recsys/README.md"),
    ("src/ml_models/nlp", "ml/nlp"),
    ("src/feature_store", "ml/feature_store"),
    # --- deploy ---
    ("docker-compose.infra.yml", "deploy/compose/infra.yml"),
    ("docker-compose.app.yml", "deploy/compose/app.yml"),
    ("docker-compose.batch_dev.yml", "deploy/compose/batch.dev.yml"),
    ("docker-compose.batch_prod.yml", "deploy/compose/batch.prod.yml"),
    ("docker-compose.monitor.yml", "deploy/compose/monitor.yml"),
    ("k8s", "deploy/k8s"),
    ("nginx", "deploy/nginx"),
    ("terraform", "deploy/terraform"),  # đổi tên phase1/phase2 hoãn (quyết định #4)
    # --- khác ---
    ("monitoring/prometheus.yml", "monitoring/prometheus/prometheus.yml"),
    ("loadtest_agent.py", "tools/loadtest/agent.py"),
    ("loadtest_recsys.py", "tools/loadtest/recsys.py"),
    ("scripts/generate_fake_data.py", "tools/scripts/generate_fake_data.py"),
    ("scripts/ssm.sh", "tools/scripts/ssm.sh"),
    ("config/dev.env", "configs/env/dev.env"),
    ("config/staging.env", "configs/env/staging.env"),
    ("config/policies", "configs/policies"),
    # --- tests ---
    ("tests/conftest.py", "pipelines/spark_jobs/tests/conftest.py"),
    ("tests/test_spark_jobs.py", "pipelines/spark_jobs/tests/test_spark_jobs.py"),
    ("tests/test_iceberg_writer.py", "pipelines/spark_jobs/tests/test_iceberg_writer.py"),
    ("tests/test_reranker.py", "services/recsys/tests/test_reranker.py"),  # test reranker của recsys
    ("tests/test_recsys_metrics.py", "ml/recsys/tests/test_recsys_metrics.py"),
    ("tests/test_stream_metrics.py", "services/stream_consumer/tests/test_stream_metrics.py"),
    ("tests/test_agent_security.py", "services/agent/tests/test_agent_security.py"),
    ("tests/test_cost_guard.py", "services/agent/tests/test_cost_guard.py"),
    ("tests/test_llm_resilience.py", "services/agent/tests/test_llm_resilience.py"),
    ("tests/test_memory_checkpointer.py", "services/agent/tests/test_memory_checkpointer.py"),
    ("tests/test_tool_args.py", "services/agent/tests/test_tool_args.py"),
]

# Không dời: gỡ ở PR riêng trước GĐ2 (ADR-0012 bỏ Tiki; repo-restructure 4.2 #3, #7).
LEFT_FOR_REMOVAL = [
    "src/crawler",
    "docker/Dockerfile.crawler",
    "scripts/crawl_tiki_policies.py",
    "scripts/extract_policy_links.py",
    "scripts/deploy_ec2.sh",
]

# Import dạng chấm: tiền tố cụ thể trước, chung sau.
DOTTED: list[tuple[str, str]] = [
    ("src.serving.agent_api.eval", "agent_eval"),
    ("src.serving.agent_api", "agent_api"),
    ("src.serving.recsys_api", "recsys_api"),
    ("src.serving.nlp_api", "nlp_api"),
    ("src.data_pipeline.streaming.producer", "stream_producer"),
    ("src.data_pipeline.streaming.consumer", "stream_consumer"),
    ("src.data_pipeline.streaming", "stream_consumer"),
    ("src.data_pipeline", "spark_jobs"),
    ("src.ml_models.recsys", "recsys"),
]

# Đường dẫn dạng gạch chéo trong Dockerfile/compose/DAG/CI/script — cụ thể trước.
SLASHED: list[tuple[str, str]] = [
    ("src/serving/recsys_api/requirements", "services/recsys/requirements"),
    ("src/serving/recsys_api/Dockerfile", "services/recsys/Dockerfile"),
    ("src/serving/recsys_api", "services/recsys/src/recsys_api"),
    ("src/serving/agent_api/eval", "ml/agent_eval/src/agent_eval"),
    ("src/serving/agent_api/requirements", "services/agent/requirements"),
    ("src/serving/agent_api", "services/agent/src/agent_api"),
    ("docker/Dockerfile.agent_api", "services/agent/Dockerfile"),
    ("docker/entrypoint.agent_api.sh", "services/agent/entrypoint.sh"),
    ("src/serving/nlp_api/Dockerfile", "services/nlp/Dockerfile"),
    ("src/serving/nlp_api/requirements", "services/nlp/requirements"),
    ("src/serving/nlp_api", "services/nlp/src/nlp_api"),
    ("src/serving/streamlit_app", "services/streamlit_app"),
    ("src/data_pipeline/streaming/producer/Dockerfile", "services/stream_producer/Dockerfile"),
    ("src/data_pipeline/streaming/producer/requirements", "services/stream_producer/requirements"),
    ("src/data_pipeline/streaming/producer", "services/stream_producer/src/stream_producer"),
    ("src/data_pipeline/streaming/consumer/Dockerfile", "services/stream_consumer/Dockerfile"),
    ("src/data_pipeline/streaming/consumer/requirements", "services/stream_consumer/requirements"),
    ("src/data_pipeline/streaming/consumer", "services/stream_consumer/src/stream_consumer"),
    ("src/data_pipeline/streaming/schemas", "packages/ecom_common/src/ecom_common/schemas"),
    ("src/data_pipeline/streaming", "services/stream_consumer/src/stream_consumer"),
    ("src/data_pipeline", "pipelines/spark_jobs/src/spark_jobs"),
    ("src/ml_models/recsys", "ml/recsys/src/recsys"),
    ("src/ml_models/nlp", "ml/nlp"),
    ("src/feature_store", "ml/feature_store"),
    ("spark/Dockerfile.spark", "pipelines/spark_jobs/Dockerfile"),
    ("spark/conf", "pipelines/spark_jobs/conf"),
    ("spark/entrypoint.sh", "pipelines/spark_jobs/entrypoint.sh"),
    ("spark/requirements.txt", "pipelines/spark_jobs/requirements.txt"),
    ("docker/Dockerfile.airflow", "pipelines/airflow/Dockerfile"),
    ("docker/Dockerfile.dbt", "pipelines/dbt/Dockerfile"),
    ("airflow/dags", "pipelines/airflow/dags"),
    ("dbt_project", "pipelines/dbt"),
    ("docker-compose.infra.yml", "deploy/compose/infra.yml"),
    ("docker-compose.app.yml", "deploy/compose/app.yml"),
    ("docker-compose.batch_dev.yml", "deploy/compose/batch.dev.yml"),
    ("docker-compose.batch_prod.yml", "deploy/compose/batch.prod.yml"),
    ("docker-compose.monitor.yml", "deploy/compose/monitor.yml"),
    ("monitoring/prometheus.yml", "monitoring/prometheus/prometheus.yml"),
    ("loadtest_agent.py", "tools/loadtest/agent.py"),
    ("loadtest_recsys.py", "tools/loadtest/recsys.py"),
    ("config/policies", "configs/policies"),
    ("config/dev.env", "configs/env/dev.env"),
    ("config/staging.env", "configs/env/staging.env"),
]

# Không sửa tài liệu lịch sử/kế hoạch: chúng mô tả đường dẫn cũ có chủ đích.
SKIP_REWRITE = re.compile(
    r"^(docs/|REFACTOR_PLAN\.md$|PRODUCT_RESEARCH|PROBLEM_FRAMING|scripts/big_move\.py$|CLAUDE\.md$)"
)
TEXT_SUFFIXES = {".py", ".yml", ".yaml", ".toml", ".sh", ".cfg", ".ini", ".txt", ".json", ".md", ".env", ".conf"}

# Thư mục package cần có trong PYTHONPATH (pytest, Docker) tới khi có uv workspace (GĐ4).
PYTHONPATH = [
    "packages/ecom_common/src",
    "services/recsys/src",
    "services/agent/src",
    "services/nlp/src",
    "services/stream_producer/src",
    "services/stream_consumer/src",
    "pipelines/spark_jobs/src",
    "ml/recsys/src",
    "ml/agent_eval/src",
]


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True)


def tracked_files() -> list[str]:
    return git("ls-files").split()


def is_text(path: str) -> bool:
    p = Path(path)
    return p.suffix in TEXT_SUFFIXES or p.name.startswith("Dockerfile") or p.name == "Makefile"


def _dotted_re(old: str) -> re.Pattern:
    return re.compile(r"(?<![\w.])" + re.escape(old) + r"(?![\w])")


def rewrite_text(text: str) -> str:
    for old, new in DOTTED:
        text = _dotted_re(old).sub(new, text)
    for old, new in SLASHED:
        # không khớp tiền tố của tên khác: `dbt_project.yml` không phải thư mục `dbt_project`
        text = re.sub(r"(?<![\w/])" + re.escape(old) + r"(?![\w.])", new, text)
    return text


def apply_moves(dry: bool) -> None:
    for old, new in MOVES:
        if not (ROOT / old).exists():
            print(f"  BỎ QUA (không có) {old}")
            continue
        if new is None:
            print(f"  git rm {old}")
            if not dry:
                git("rm", "-q", old)
            continue
        print(f"  git mv {old} -> {new}")
        if not dry and (ROOT / new).exists():
            # git mv vào thư mục có sẵn sẽ lồng vào trong (vd còn __pycache__ từ lần chạy trước)
            sys.exit(f"Đích đã tồn tại: {new} — xoá trước rồi chạy lại.")
        if not dry:
            (ROOT / new).parent.mkdir(parents=True, exist_ok=True)
            git("mv", old, new)


def apply_rewrites(dry: bool) -> list[str]:
    changed = []
    for f in tracked_files():
        if SKIP_REWRITE.match(f) or not is_text(f) or not (ROOT / f).is_file():
            continue
        text = (ROOT / f).read_text(encoding="utf-8")
        new = rewrite_text(text)
        if new != text:
            changed.append(f)
            if not dry:
                (ROOT / f).write_text(new, encoding="utf-8")
    return changed


def cleanup_empty_packages(dry: bool) -> None:
    """`src/__init__.py`, `src/serving/__init__.py`... còn lại sau khi dời."""
    for init in ["src/serving/__init__.py", "src/ml_models/__init__.py", "src/ml_models/recsys/__init__.py",
                 "src/__init__.py"]:
        if (ROOT / init).exists():
            print(f"  git rm {init}")
            if not dry:
                git("rm", "-q", init)


def set_pytest_pythonpath(dry: bool) -> None:
    pyproject = ROOT / "pyproject.toml"
    text = pyproject.read_text(encoding="utf-8")
    paths = ", ".join(f'"{p}"' for p in [".", *PYTHONPATH])
    new = re.sub(r"pythonpath = \[[^\]]*\]", f"pythonpath = [{paths}]", text)
    print(f"  pyproject.toml: pytest pythonpath = [{paths}]")
    if not dry and new != text:
        pyproject.write_text(new, encoding="utf-8")


OLD_PATTERNS = re.compile(
    r"src[./](serving|data_pipeline|ml_models|feature_store)|docker-compose\.\w+\.yml|"
    r"(?<![\w/])(airflow/dags|dbt_project|spark/|config/|docker/Dockerfile)"
)


def check() -> int:
    hits = 0
    for f in tracked_files():
        if SKIP_REWRITE.match(f) or not is_text(f) or not (ROOT / f).is_file():
            continue
        for n, line in enumerate((ROOT / f).read_text(encoding="utf-8").splitlines(), 1):
            if OLD_PATTERNS.search(line):
                hits += 1
                print(f"{f}:{n}: {line.strip()[:140]}")
    return hits


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="thực hiện (mặc định chỉ in)")
    ap.add_argument("--check", action="store_true", help="liệt kê chỗ còn đường dẫn cũ")
    ap.add_argument("--rewrite-only", action="store_true",
                    help="bỏ qua bước dời (đã dời và commit riêng), chỉ sửa nội dung")
    ap.add_argument("--moves-only", action="store_true", help="chỉ dời + dọn package rỗng")
    args = ap.parse_args()

    if args.check:
        hits = check()
        print(f"\n{hits} dòng còn đường dẫn cũ (ngoài tài liệu)")
        return 1 if hits else 0

    dry = not args.apply
    if not dry and git("status", "--porcelain").strip():
        print("Working tree chưa sạch — commit hoặc stash trước.", file=sys.stderr)
        return 1

    if not args.rewrite_only:
        print("1) Dời file" + (" (thử)" if dry else ""))
        apply_moves(dry)
        print("2) Không dời, gỡ ở PR riêng:")
        for p in LEFT_FOR_REMOVAL:
            print(f"  {p}")
        print("3) Dọn package rỗng")
        cleanup_empty_packages(dry)
    if args.moves_only:
        return 0
    print("4) Sửa import và đường dẫn")
    if dry:
        print("  (chạy --apply để biết chính xác file nào đổi)")
    else:
        changed = apply_rewrites(dry)
        print(f"  {len(changed)} file đổi nội dung")
    print("5) pytest")
    set_pytest_pythonpath(dry)
    return 0


if __name__ == "__main__":
    sys.exit(main())
