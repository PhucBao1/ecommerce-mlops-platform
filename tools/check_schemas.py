"""Kiểm schema event không phá tương thích so với nhánh gốc (US-0.7 AC4, design doc events-and-outbox 4.4).

Với mỗi event trong `packages/ecom_events/.../schemas`, ghép envelope + payload ở
`--base` (mặc định origin/dev) và ở cây làm việc, rồi kiểm:
1. BACKWARD theo Avro: schema mới đọc được dữ liệu ghi bằng schema cũ.
2. Không xoá trường (EVENT_GUIDELINES mục 4) — Avro BACKWARD vẫn cho xoá,
   nên phải kiểm riêng.
3. Không xoá file schema của event đã có.

Chạy: python tools/check_schemas.py [--base origin/dev]
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

import avro.schema
from avro.compatibility import ReaderWriterCompatibilityChecker, SchemaCompatibilityType

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages/ecom_events/src"))

from ecom_events.registry import SCHEMAS_DIR, compose  # noqa: E402

REL_DIR = SCHEMAS_DIR.relative_to(ROOT).as_posix()


def _records(t) -> list[dict]:
    """Các record nằm trong một kiểu (record, union, array, map)."""
    if isinstance(t, list):
        return [r for x in t for r in _records(x)]
    if isinstance(t, dict):
        if t.get("type") == "record":
            return [t]
        if t.get("type") == "array":
            return _records(t["items"])
        if t.get("type") == "map":
            return _records(t["values"])
    return []


def removed_fields(old: dict, new: dict, path: str = "") -> list[str]:
    new_fields = {f["name"]: f for f in new["fields"]}
    for f in new["fields"]:
        for alias in f.get("aliases", []):
            new_fields.setdefault(alias, f)
    out = []
    for f in old["fields"]:
        name = f"{path}{f['name']}"
        nf = new_fields.get(f["name"])
        if nf is None:
            out.append(name)
            continue
        new_recs = {r["name"]: r for r in _records(nf["type"])}
        for r in _records(f["type"]):
            if r["name"] in new_recs:
                out += removed_fields(r, new_recs[r["name"]], f"{name}.")
    return out


def check_pair(old: dict, new: dict) -> list[str]:
    """Lỗi tương thích giữa hai schema đầy đủ (rỗng = được)."""
    errors = []
    result = ReaderWriterCompatibilityChecker().get_compatibility(
        avro.schema.parse(json.dumps(new)), avro.schema.parse(json.dumps(old))
    )
    if result.compatibility is not SchemaCompatibilityType.compatible:
        errors.append(f"không BACKWARD: {sorted(result.messages)}")
    errors += [f"xoá trường '{f}'" for f in removed_fields(old, new)]
    return errors


def _git_show(base: str, rel: str) -> dict | None:
    r = subprocess.run(["git", "show", f"{base}:{rel}"], cwd=ROOT, capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 else None


def _git_ls(base: str) -> list[str]:
    r = subprocess.run(["git", "ls-tree", "-r", "--name-only", base, REL_DIR],
                       cwd=ROOT, capture_output=True, text=True, check=True)
    return [p for p in r.stdout.splitlines() if p.count("/") > REL_DIR.count("/") + 1 and p.endswith(".avsc")]


def _topic(rel: str) -> str:
    p = Path(rel)
    return f"{p.parent.name}.{p.stem}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="origin/dev")
    base = ap.parse_args().base

    env_new = json.loads((SCHEMAS_DIR / "envelope.avsc").read_text(encoding="utf-8"))
    env_old = _git_show(base, f"{REL_DIR}/envelope.avsc")
    errors: list[str] = []

    current = {p.relative_to(ROOT).as_posix() for p in SCHEMAS_DIR.glob("*/*.avsc")}
    for rel in _git_ls(base):
        if rel not in current:
            errors.append(f"{rel}: xoá schema event đã phát hành — tạo v<n+1> thay vì xoá")

    for rel in sorted(current):
        topic = _topic(rel)
        new = compose(env_new, json.loads((ROOT / rel).read_text(encoding="utf-8")), topic)
        avro.schema.parse(json.dumps(new))  # schema hỏng thì dừng ở đây
        payload_old = _git_show(base, rel)
        if payload_old is None or env_old is None:
            print(f"mới   {topic}")
            continue
        errs = check_pair(compose(env_old, payload_old, topic), new)
        errors += [f"{rel}: {e}" for e in errs]
        print(f"{'LỖI' if errs else 'ok':5} {topic}")

    for e in errors:
        print(f"ERROR {e}")
    print(f"{len(current)} schema · {len(errors)} lỗi")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
