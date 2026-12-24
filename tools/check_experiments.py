"""Chặn sửa thí nghiệm đang chạy (tracking-and-experiment mục 6).

Đổi salt, đơn vị, tỉ lệ hay tham số giữa chừng làm người dùng nhảy nhóm, kết quả thành vô nghĩa.
Chỉ được dừng (`status: stopped`); muốn đổi thì tạo thí nghiệm mới. File không được xóa để còn phân tích.

Chạy: python tools/check_experiments.py [--base origin/dev]
"""

import argparse
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DIR = "configs/experiments"
FROZEN = ("id", "salt", "unit", "allocation", "traffic_pct", "surfaces", "params")


def violations(old: dict[str, dict], new: dict[str, dict]) -> list[str]:
    """old/new: {tên file: nội dung YAML}."""
    errors = []
    for name, before in old.items():
        if name not in new:
            errors.append(f"{name}: đã xóa; hãy đặt `status: stopped`")
            continue
        after = new[name]
        errors += [f"{name}: đổi `{f}`" for f in FROZEN if before.get(f) != after.get(f)]
        if before.get("status") == "stopped" and after.get("status") != "stopped":
            errors.append(f"{name}: chạy lại thí nghiệm đã dừng; hãy tạo thí nghiệm mới")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="origin/dev")
    base = parser.parse_args().base

    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout

    def kept(path: str) -> bool:
        return path.endswith(".yaml") and not Path(path).name.startswith("_")

    names = [n for n in git("ls-tree", "-r", "--name-only", base, "--", DIR).splitlines() if kept(n)]
    old = {Path(n).name: yaml.safe_load(git("show", f"{base}:{n}")) for n in names}
    new = {p.name: yaml.safe_load(p.read_text()) for p in (ROOT / DIR).glob("*.yaml") if kept(p.name)}
    errors = violations(old, new)
    print("\n".join(errors) if errors else f"{len(old)} thí nghiệm trên {base}: không đổi thứ bị khóa")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
