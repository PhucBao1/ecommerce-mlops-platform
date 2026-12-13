#!/usr/bin/env python3
"""Kiểm tra nhất quán tài liệu (docs-as-code).

Chạy từ gốc repo:  python scripts/check_docs.py [--root .]
Thoát mã 1 nếu có lỗi (ERROR); cảnh báo (WARN) không làm fail.

Các kiểm tra:
  1. links     – link Markdown tương đối trỏ tới file tồn tại
  2. adr       – mọi "ADR-NNNN" được nhắc đều có file trong docs/architecture/adr/
  3. services  – mọi service trong ARCHITECTURE_V2 mục 4 có trong bảng phủ của ROADMAP
  4. events    – mọi tên event được nhắc có trong danh mục (EVENT_GUIDELINES + TRACKING_PLAN)
  5. glossary  – không dùng biến thể thuật ngữ đã loại (xem VARIANTS)
  6. header    – tài liệu trong docs/ (trừ templates) có dòng "Trạng thái"
  7. design    – design doc có đủ 10 mục theo mẫu; có tên trong ROADMAP;
                 mọi design doc của các lát trong --require-slices đã tồn tại
  8. runbook   – mọi mã RB-NN được nhắc đều có trong RUNBOOKS.md
  9. prd       – PRD mỗi lát (docs/product/prd/slice-N.md): story đúng định dạng,
                 ID duy nhất và đúng lát, persona có trong PERSONAS, design doc tồn tại,
                 mỗi story có ≥ 1 tiêu chí Given/When/Then; mọi design doc của lát được
                 ít nhất một story trỏ tới; design doc trỏ ngược về PRD của lát
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

EVENT_DOMAINS = ("identity|catalog|search|order|inventory|payment|review|recsys|"
                 "agent|experiment|fraud|track|promotion")
# (?<!-m ): bỏ qua module Python trong lệnh `python -m recsys.training.x`
EVENT_RE = re.compile(rf"(?<![\w./-])(?<!-m )((?:{EVENT_DOMAINS})\.[a-z_]+\.[a-z_]+)(?:\.v\d+)?(?![\w*])")
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
ADR_RE = re.compile(r"ADR-(\d{4})")
CODE_FENCE_RE = re.compile(r"```.*?```", re.S)

# Biến thể thuật ngữ đã loại -> thuật ngữ chuẩn (GLOSSARY.md)
VARIANTS = {
    r"\bủy thác\b": "ủy quyền (delegation)",
    r"\bdelegation level\b": "delegation mode",
    r"\btracking ingest\b": "tracking-ingest",
    r"\bTHREAT_MODEL\.md\b": "THREAT_MODEL_checkout.md / THREAT_MODEL_agent.md",
}
# File research cũ (viết trước glossary) chỉ cảnh báo, không lỗi
LEGACY = {"PROBLEM_FRAMING.md", "PRODUCT_RESEARCH.md", "PRODUCT_RESEARCH_2.md",
          "REFACTOR_PLAN.md", "DOCUMENTATION_PLAN.md"}
# Báo cáo đối chiếu trích lại tên sai cũ một cách có chủ ý -> bỏ qua kiểm tra event/thuật ngữ
def is_report(f: Path) -> bool:
    return f.name.startswith("CROSS_CHECK_REPORT")


# Tên dạng domain.x.y nhưng không phải event
NOT_EVENTS: set[str] = set()

errors: list[str] = []
warns: list[str] = []


def err(check: str, where: str, msg: str) -> None:
    errors.append(f"ERROR [{check}] {where}: {msg}")


def warn(check: str, where: str, msg: str) -> None:
    warns.append(f"WARN  [{check}] {where}: {msg}")


def strip_code(text: str) -> str:
    return CODE_FENCE_RE.sub("", text)


def md_files(root: Path) -> list[Path]:
    files = [p for p in root.glob("*.md")]
    files += [p for p in (root / "docs").rglob("*.md")]
    return sorted(files)


def check_links(root: Path, files: list[Path]) -> None:
    for f in files:
        for target in LINK_RE.findall(strip_code(f.read_text(encoding="utf-8"))):
            if re.match(r"^(https?:|mailto:|#)", target):
                continue
            path = target.split("#", 1)[0]
            if not path:
                continue
            if not (f.parent / path).resolve().exists():
                err("links", str(f.relative_to(root)), f"link hỏng -> {target}")


def check_adr(root: Path, files: list[Path]) -> None:
    adr_dir = root / "docs/architecture/adr"
    existing = {p.name[:4] for p in adr_dir.glob("[0-9][0-9][0-9][0-9]-*.md")}
    for f in files:
        if "templates" in f.parts:
            continue
        for num in set(ADR_RE.findall(f.read_text(encoding="utf-8"))):
            if num not in existing and num != "NNNN":
                err("adr", str(f.relative_to(root)), f"ADR-{num} không có file")


def _norm_service(name: str) -> str:
    return re.sub(r"[\s_]+", "-", name.strip().strip("*").lower())


def check_services(root: Path) -> None:
    arch = (root / "docs/architecture/ARCHITECTURE_V2.md").read_text(encoding="utf-8")
    m = re.search(r"## 4\. Danh mục service(.*?)\n## ", arch, re.S)
    if not m:
        err("services", "ARCHITECTURE_V2.md", "không tìm thấy mục 4")
        return
    arch_services = {_norm_service(row.split("|")[1]) for row in m.group(1).splitlines()
                     if row.startswith("| **")}
    roadmap = (root / "docs/product/ROADMAP.md").read_text(encoding="utf-8")
    m2 = re.search(r"## Bảng phủ service.*?\n((?:\|.*\n?)+)", roadmap, re.S)
    rm_rows = [r for r in m2.group(1).splitlines()[2:]] if m2 else []
    rm_services = {_norm_service(r.split("|")[1]): r.split("|")[2].strip() for r in rm_rows}
    for s in sorted(arch_services - set(rm_services)):
        err("services", "ROADMAP.md", f"service '{s}' có trong kiến trúc nhưng thiếu trong bảng phủ")
    for s in sorted(set(rm_services) - arch_services):
        err("services", "ARCHITECTURE_V2.md", f"service '{s}' có trong ROADMAP nhưng thiếu ở mục 4")
    # So khớp phase
    for row in m.group(1).splitlines():
        if not row.startswith("| **"):
            continue
        cells = [c.strip() for c in row.split("|")]
        name, phase = _norm_service(cells[1]), cells[5]
        if name in rm_services and phase not in ("—", "") and not phase.startswith(rm_services[name]):
            err("services", "ARCHITECTURE_V2.md/ROADMAP.md",
                f"'{name}': phase kiến trúc '{phase}' ≠ lát cắt ROADMAP '{rm_services[name]}'")


def event_catalog(root: Path) -> set[str]:
    cat: set[str] = set()
    for rel in ("docs/architecture/EVENT_GUIDELINES.md", "docs/product/TRACKING_PLAN.md"):
        text = (root / rel).read_text(encoding="utf-8")
        sec = re.search(r"## (?:7\. Danh mục event|Danh mục event)(.*?)(?:\n## |\Z)", text, re.S)
        body = sec.group(1) if sec else ""
        for row in body.splitlines():
            if not row.startswith("|"):
                continue
            first = row.split("|")[1]
            names = EVENT_RE.findall(first)
            cat.update(names)
            # dạng rút gọn: `order.order.placed.v1` / `.confirmed.v1`
            if names:
                base = names[0].rsplit(".", 1)[0]
                for short in re.findall(r"`\.([a-z_]+)\.v\d+`", first):
                    cat.add(f"{base}.{short}")
    return cat


def check_events(root: Path, files: list[Path]) -> None:
    cat = event_catalog(root)
    for f in files:
        if is_report(f):
            continue
        rel = str(f.relative_to(root))
        for name in set(EVENT_RE.findall(f.read_text(encoding="utf-8"))):
            if name in cat or name in NOT_EVENTS:
                continue
            (warn if f.name in LEGACY else err)("events", rel, f"event '{name}' không có trong danh mục")


SHORT_EVENT_RE = re.compile(rf"`((?:{EVENT_DOMAINS})\.[a-z_]+)`")


def check_short_events(root: Path, files: list[Path]) -> None:
    """Tên event trong backtick chỉ có 2 phần (thiếu entity), ví dụ `fraud.flagged`."""
    for f in files:
        if is_report(f):
            continue
        for name in set(SHORT_EVENT_RE.findall(f.read_text(encoding="utf-8"))):
            (warn if f.name in LEGACY else err)(
                "events", str(f.relative_to(root)),
                f"'{name}' thiếu phần entity, chuẩn là <domain>.<entity>.<event>")


def check_glossary(root: Path, files: list[Path]) -> None:
    for f in files:
        if f.name == "GLOSSARY.md" or is_report(f):
            continue
        text = strip_code(f.read_text(encoding="utf-8"))
        for pat, canon in VARIANTS.items():
            if re.search(pat, text, re.I):
                (warn if f.name in LEGACY else err)(
                    "glossary", str(f.relative_to(root)), f"dùng '{pat.strip(chr(92) + 'b')}', chuẩn là '{canon}'")


def check_header(root: Path, files: list[Path]) -> None:
    for f in files:
        if f.parent == root or "templates" in f.parts or f.name == "README.md":
            continue
        head = "\n".join(f.read_text(encoding="utf-8").splitlines()[:8])
        if "Trạng thái" not in head:
            warn("header", str(f.relative_to(root)), "thiếu dòng 'Trạng thái' ở đầu file")


DESIGN_SECTIONS = [f"## {i}." for i in range(1, 11)]
RB_RE = re.compile(r"\bRB-(\d{2})\b")


def roadmap_designs(root: Path) -> dict[int, set[str]]:
    """Đọc ROADMAP: '## Lát cắt N' ... '**Design doc:** `a`, `b`'."""
    text = (root / "docs/product/ROADMAP.md").read_text(encoding="utf-8")
    out: dict[int, set[str]] = {}
    for m in re.finditer(r"## Lát cắt (\d+).*?(?=\n## |\Z)", text, re.S):
        block = m.group(0)
        d = re.search(r"\*\*Design doc:\*\*([^\n]*)", block)
        out[int(m.group(1))] = set(re.findall(r"`([a-z0-9-]+)`", d.group(1))) if d else set()
    return out


def check_design(root: Path, require_slices: list[int]) -> None:
    ddir = root / "docs/design"
    existing = {p.stem for p in ddir.glob("*.md")} if ddir.exists() else set()
    # Doc đã bị thay thế: giữ làm trang chuyển hướng, bỏ qua kiểm khung/ROADMAP
    superseded = {p.stem for p in ddir.glob("*.md")
                  if re.search(r"Trạng thái:\s*\**Superseded", p.read_text(encoding="utf-8")[:400])}
    existing -= superseded
    planned = roadmap_designs(root)
    all_planned = set().union(*planned.values()) if planned else set()
    for name in sorted(existing - all_planned):
        err("design", f"docs/design/{name}.md", "không có trong danh sách design doc của ROADMAP")
    for sl in require_slices:
        for name in sorted(planned.get(sl, set()) - existing):
            err("design", "ROADMAP.md", f"lát {sl}: thiếu design doc '{name}'")
    for name in sorted(existing):
        text = (ddir / f"{name}.md").read_text(encoding="utf-8")
        missing = [h for h in DESIGN_SECTIONS if h not in text]
        if missing:
            err("design", f"docs/design/{name}.md", f"thiếu mục {', '.join(missing)}")


def check_runbooks(root: Path, files: list[Path]) -> None:
    rb = (root / "docs/operations/RUNBOOKS.md").read_text(encoding="utf-8")
    defined = set(re.findall(r"^## RB-(\d{2})", rb, re.M))
    for f in files:
        if is_report(f):
            continue
        for num in set(RB_RE.findall(f.read_text(encoding="utf-8"))) - defined:
            err("runbook", str(f.relative_to(root)), f"RB-{num} không có trong RUNBOOKS.md")


STORY_HEAD_RE = re.compile(
    r"^### US-(\d+)\.(\d+) (.+?) · (P[1-9]) · (Bắt buộc|Nên có|Để sau) · design: (.+)$")
AC_RE = re.compile(r"^- AC\d+: Cho trước .+ Khi .+ Thì .+")


def check_prd(root: Path, require_slices: list[int]) -> None:
    prd_dir = root / "docs/product/prd"
    personas = set(re.findall(r"^## (P\d+)\b", (root / "docs/product/PERSONAS.md").read_text(encoding="utf-8"), re.M))
    designs = {p.stem for p in (root / "docs/design").glob("*.md")
               if not re.search(r"Trạng thái:\s*\**Superseded", p.read_text(encoding="utf-8")[:400])}
    planned = roadmap_designs(root)
    seen_ids: set[str] = set()
    for sl in require_slices:
        f = prd_dir / f"slice-{sl}.md"
        rel = str(f.relative_to(root))
        if not f.exists():
            err("prd", rel, "thiếu PRD của lát")
            continue
        lines = f.read_text(encoding="utf-8").splitlines()
        referenced: set[str] = set()
        current, ac_count = None, 0

        def close_story():
            if current and ac_count == 0:
                err("prd", rel, f"{current} không có tiêu chí chấp nhận dạng 'AC: Cho trước … Khi … Thì …'")

        for line in lines:
            if line.startswith("### US-"):
                close_story()
                m = STORY_HEAD_RE.match(line)
                if not m:
                    err("prd", rel, f"sai định dạng tiêu đề story: {line[:60]}")
                    current, ac_count = None, 0
                    continue
                sid = f"US-{m.group(1)}.{m.group(2)}"
                current, ac_count = sid, 0
                if int(m.group(1)) != sl:
                    err("prd", rel, f"{sid} nằm trong PRD lát {sl}")
                if sid in seen_ids:
                    err("prd", rel, f"{sid} bị trùng")
                seen_ids.add(sid)
                if m.group(4) not in personas:
                    err("prd", rel, f"{sid}: persona {m.group(4)} không có trong PERSONAS")
                for d in [x.strip() for x in m.group(6).split(",")]:
                    referenced.add(d)
                    if d not in designs:
                        err("prd", rel, f"{sid}: design doc '{d}' không tồn tại")
            elif current and line.startswith("- AC"):
                if AC_RE.match(line):
                    ac_count += 1
                else:
                    err("prd", rel, f"{current}: tiêu chí sai dạng Given/When/Then: {line[:60]}")
        close_story()
        for d in sorted(planned.get(sl, set()) - referenced):
            err("prd", rel, f"design doc '{d}' của lát {sl} không có story nào trỏ tới")
        for d in sorted(planned.get(sl, set()) & designs):
            text = (root / "docs/design" / f"{d}.md").read_text(encoding="utf-8")
            if f"prd/slice-{sl}.md" not in text:
                warn("prd", f"docs/design/{d}.md", f"chưa trỏ ngược về PRD lát {sl}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--require-slices", default="0",
                    help="các lát phải có đủ design doc, ví dụ '0,1'")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    req = [int(x) for x in args.require_slices.split(",") if x.strip()]
    files = md_files(root)
    check_links(root, files)
    check_adr(root, files)
    check_services(root)
    check_events(root, files)
    check_short_events(root, files)
    check_glossary(root, files)
    check_header(root, files)
    check_design(root, req)
    check_runbooks(root, files)
    check_prd(root, req)
    for line in errors + warns:
        print(line)
    print(f"\n{len(files)} file · {len(errors)} lỗi · {len(warns)} cảnh báo")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
