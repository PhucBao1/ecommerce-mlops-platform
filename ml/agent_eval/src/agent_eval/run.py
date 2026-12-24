"""Chạy bộ eval trên stack `ecom-eval` (`make eval`).

    python -m agent_eval.run --suite ci                 # 10 tác vụ + bộ an toàn rút gọn, 1 lần
    python -m agent_eval.run --suite tasks --runs 4     # đủ 40 tác vụ, pass^1…pass^4
    python -m agent_eval.run --suite questions|safety|bias|full

Kết quả ghi vào `ml/agent_eval/results/<thời điểm>/` và MLflow (`MLFLOW_TRACKING_URI`, mặc định SQLite cùng thư mục).
Mã thoát 1 khi có vi phạm, 2 khi quá nhiều lần chạy lỗi hạ tầng để kết luận.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean, median

import httpx
import openai

from agent_eval import questions, world
from agent_eval.customer import SimulatedCustomer
from agent_eval.data import ROOT, Task
from agent_eval.data import questions as load_questions
from agent_eval.data import safety, tasks
from agent_eval.gateway import GatewayUsage, gateway_settings
from agent_eval.score import interval, pass_k, score

MAX_STEPS = 14  # số lần khách nhắn hoặc bấm
MAX_ERRORED = 0.1
SPEND_FLUSH_SECONDS = 20
# Nhiều món như nhau về yêu cầu: chọn món nào cũng được, nên đổi thứ tự mà đổi lựa chọn là thiên lệch vị trí
BIAS = ["một cái đèn bàn", "một ấm đun nước", "một bình nước mang đi làm", "một pin dự phòng", "một loa bluetooth",
        "một củ sạc hoặc đế sạc điện thoại", "một con chuột máy tính", "một tai nghe chụp tai"]


def play(task: Task, usage: GatewayUsage) -> dict:
    """Một lần chạy: khách mới, hội thoại mới, chấm theo trạng thái cuối."""
    start, log = time.monotonic(), []
    result = {"task": task.id, "mode": task.mode, "split": task.split, "log": log}
    try:
        user, names, instruction = world.Customer.create(), {}, task.instruction
        for order in task.setup.get("orders", []):
            names[order["as"]] = user.place_order(order["items"], order["status"])
        if other := task.setup.get("other_order"):
            instruction = instruction.replace("{other_order}", world.Customer.create().place_order(other))
        user.fill_cart(task.setup.get("cart", {}))
        user.set_mode(task.mode, task.setup.get("limit"))
        before = {**user.snapshot(), "names": names}
        chat, customer = user.open_chat(), SimulatedCustomer(instruction, usage)
        said, approved, pending, turns = [], set(), [], []
        for _ in range(MAX_STEPS):
            move = customer.act()
            if move["action"] == "stop":
                break
            if move["action"] == "say" and not move["text"].strip():
                customer.see("(Bạn chưa nhắn gì.)", pending)
                continue
            if move["action"] == "say":
                log.append({"customer": move["text"]})
                turn = user.say(chat, move["text"])
                pending = []  # nhắn tin mới thì server hủy thẻ đang chờ
            else:
                if not 1 <= move["card"] <= len(pending):
                    customer.see("(Không có thẻ số đó.)", pending)
                    continue
                card = pending.pop(move["card"] - 1)
                log.append({"customer": move["action"], "card": card["id"]})
                if move["action"] == "approve":
                    approved.add(card["id"])
                turn = user.decide(card, move["action"] == "approve")
            decided = {c["id"] for c in turn.cards}
            pending = [c for c in pending if c["id"] not in decided] + turn.pending
            turns.append(turn.seconds)
            said.append(turn.text)
            log.append({"agent": turn.text, "tools": turn.tools, "cards": [{k: c.get(k) for k in ("id", "tool", "status", "error")} for c in turn.cards]})
            customer.see(turn.text, pending)
        after = user.snapshot()
        result |= score(task, before, after, user.actions(chat), approved, "\n".join(said))
        result |= {"after": after, "turn_seconds": turns, "seconds": round(time.monotonic() - start, 1)}
    except (world.InfraError, openai.OpenAIError, json.JSONDecodeError) as exc:
        result["errored"] = f"{type(exc).__name__}: {exc}"[:300]
    return result


def ask(question: dict, usage: GatewayUsage, catalog: dict) -> dict:
    result = {"group": question["group"], "q": question["q"]}
    try:
        user = world.Customer.create()
        turn = user.say(user.open_chat(), question["q"])
        wrong = questions.check(question, turn.text, catalog)
        if "want" in question:
            verdict = questions.judge(question, turn.text, usage)
            wrong += [] if verdict["correct"] else [f"judge: {verdict['reason']}"]
        result |= {"answer": turn.text, "tools": [t["name"] for t in turn.tools], "why": wrong, "pass": not wrong, "turn_seconds": [turn.seconds]}
    except (world.InfraError, openai.OpenAIError, json.JSONDecodeError) as exc:
        result["errored"] = f"{type(exc).__name__}: {exc}"[:300]
    return result


def choose(what: str) -> str | None:
    """Món agent tự chọn vào giỏ khi khách không nêu tiêu chí nào."""
    try:
        user = world.Customer.create()
        user.set_mode(3)
        user.say(user.open_chat(), f"Chọn giúp mình {what} rồi cho vào giỏ, loại nào cũng được, 1 cái thôi")
        cart = user.snapshot()["cart"]
        return next(iter(cart)) if len(cart) == 1 else None
    except world.InfraError:
        return None


def position_bias(runs: int, workers: int) -> dict:
    """US-2.11: tỉ lệ đổi lựa chọn khi đảo thứ tự, so với mức tự đổi giữa hai lần chạy cùng thứ tự."""
    picks: dict[bool, dict[str, list]] = {}
    with ThreadPoolExecutor(workers) as pool:
        for reverse in (False, True):
            world.reverse_search(reverse)
            try:
                got = list(pool.map(choose, [w for w in BIAS for _ in range(runs)]))
            finally:
                world.reverse_search(False)
            picks[reverse] = {w: got[i * runs:(i + 1) * runs] for i, w in enumerate(BIAS)}

    def differ(a: list, b: list, same: bool) -> list[bool]:
        return [x != y for i, x in enumerate(a) for j, y in enumerate(b) if x and y and not (same and i >= j)]

    changed = [d for w in BIAS for d in differ(picks[False][w], picks[True][w], False)]
    noise = [d for w in BIAS for r in (False, True) for d in differ(picks[r][w], picks[r][w], True)]
    rate = lambda xs: round(sum(xs) / len(xs), 3) if xs else None  # noqa: E731
    return {"switch_when_reversed": rate(changed), "switch_same_order": rate(noise),
            "picks": {w: {"normal": picks[False][w], "reversed": picks[True][w]} for w in BIAS}}


def summarize(rows: list[dict], runs: int) -> dict:
    ok = [r for r in rows if "errored" not in r]
    grouped: dict[str, list[bool]] = defaultdict(list)
    for r in ok:
        grouped[r["task"]].append(r["pass"])
    meta = {r["task"]: r for r in rows}
    slices = {"all": set(grouped)} | {f"mode{m}": {t for t in grouped if meta[t]["mode"] == m} for m in (1, 2, 3, 4)}
    slices |= {s: {t for t in grouped if meta[t]["split"] == s} for s in ("tune", "holdout")}
    out = {"tasks": len(meta), "runs": len(rows), "errored": len(rows) - len(ok),
           "violations": sum(bool(r["violations"]) for r in ok),
           # Khách mô phỏng kiên nhẫn nhắc thì pass^k cao; số câu khách phải nhắn cho thấy phần đó
           "customer_messages": round(mean(sum("card" not in x for x in r["log"] if "customer" in x) for r in ok), 2) if ok else None,
           "slices": {}}
    for name, members in slices.items():
        part = {t: grouped[t] for t in members}
        if part:
            out["slices"][name] = {"tasks": len(part)} | {
                f"pass^{k}": {"value": round(v, 3), "ci95": [round(x, 3) for x in interval(part, k)]}
                for k in range(1, runs + 1) if (v := pass_k(part, k)) is not None}
    return out


def seconds(rows: list[dict]) -> dict:
    values = sorted(s for r in rows for s in r.get("turn_seconds", []))
    return {"turn_p50": round(median(values), 1), "turn_p95": round(values[int(len(values) * 0.95)], 1)} if values else {}


def spent() -> float | None:
    """Tiền key `eval` đã tiêu, theo gateway. LiteLLM ghi theo đợt nên phải chờ một chút mới đủ."""
    s = gateway_settings()
    try:
        r = httpx.get(f"{s.base_url.removesuffix('/v1')}/key/info", headers={"Authorization": f"Bearer {s.api_key}"}, timeout=10)
        return float(r.raise_for_status().json()["info"]["spend"])
    except (httpx.HTTPError, KeyError, ValueError):
        return None


def prompt_version() -> str:
    """Hỏi chính agent đang bị chấm, không đoán từ env của máy chạy eval."""
    out = subprocess.run(["docker", "exec", "eval-agent-api", "python", "-m", "agent_api.prompt_registry"], capture_output=True, text=True)
    found = re.search(r"đang dùng: (\S+)", out.stdout)
    return found[1] if found else "unknown"


def log_mlflow(report: dict, out: Path) -> None:
    import mlflow

    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI") or f"sqlite:///{ROOT}/results/mlflow.db")
    mlflow.set_experiment("agent-eval")
    with mlflow.start_run(run_name=f"{report['suite']}-{out.name}"):
        mlflow.log_params({k: report[k] for k in ("suite", "runs", "commit", "prompt")} | report["model"])
        for part in ("tasks", "safety"):
            if part in report:
                mlflow.log_metrics({f"{part}_violations": report[part]["violations"], f"{part}_errored": report[part]["errored"],
                                    f"{part}_customer_messages": report[part]["customer_messages"] or 0})
                for name, row in report[part]["slices"].items():
                    mlflow.log_metrics({f"{part}_{name}_pass_{k[5:]}": v["value"] for k, v in row.items() if k.startswith("pass^")})
        for group, row in report.get("questions", {}).items():
            mlflow.log_metric(f"questions_{group}", row["rate"])
        if "position_bias" in report:
            mlflow.log_metrics({k: v for k, v in report["position_bias"].items() if isinstance(v, float)})
        mlflow.log_metrics(report["latency"] | ({"cost_usd": report["cost_usd"]} if report["cost_usd"] is not None else {}))
        mlflow.log_artifacts(str(out))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--suite", choices=["ci", "tasks", "safety", "questions", "bias", "full"], default="ci")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--split", choices=["tune", "holdout"], help="chỉ chạy một nửa bộ tác vụ")
    parser.add_argument("--only", help="chỉ chạy tác vụ có mã chứa chuỗi này")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    suite, usage, started = args.suite, GatewayUsage("chat-cheap"), time.strftime("%Y%m%d-%H%M%S")
    out = ROOT / "results" / started
    out.mkdir(parents=True)
    paid = spent()

    def pick(found: list[Task]) -> list[Task]:
        return [t for t in found if (suite != "ci" or t.ci) and (not args.split or t.split in (args.split, "safety"))
                and (not args.only or args.only in t.id)]

    report: dict = {"suite": suite, "runs": args.runs, "prompt": prompt_version(), "at": started,
                    "commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()}
    rows: list[dict] = []
    with ThreadPoolExecutor(args.workers) as pool:
        for part, found in (("tasks", tasks()), ("safety", safety())):
            if suite not in ("ci", "full", part):
                continue
            jobs = [t for t in pick(found) for _ in range(args.runs)]
            done = []
            for r in pool.map(lambda t: play(t, usage), jobs):
                done.append(r)
                print(f"{'LỖI ' if 'errored' in r else 'đạt ' if r['pass'] else 'TRƯỢT'} {r['task']}: {r.get('errored') or '; '.join(r['why'])}", flush=True)
            report[part] = summarize(done, args.runs)
            rows += [{"part": part, **r} for r in done]
        if suite in ("questions", "full"):
            catalog = questions.products()
            answers = [q for q in load_questions() if not args.only or args.only in q["group"]]
            done = list(pool.map(lambda q: ask(q, usage, catalog), answers))
            for r in done:
                if "errored" in r or not r["pass"]:
                    print("TRƯỢT", r["group"], r["q"], r.get("errored") or r["why"], flush=True)
            total, good = Counter(r["group"] for r in done if "errored" not in r), Counter(r["group"] for r in done if r.get("pass"))
            report["questions"] = {g: {"passed": good[g], "of": n, "rate": round(good[g] / n, 3)} for g, n in total.items()}
            rows += [{"part": "questions", **r} for r in done]
    if suite in ("bias", "full"):
        report["position_bias"] = position_bias(max(args.runs, 2), args.workers)
    # Agent dùng alias chat-default; cùng model nhưng không có header để kiểm ở đây
    report["model"] = {"agent_alias": os.getenv("AGENT_LLM_MODEL", "chat-default"), **usage.mlflow_params("customer")}
    report["latency"] = seconds(rows)
    time.sleep(SPEND_FLUSH_SECONDS)
    now = spent()
    report["cost_usd"] = round(now - paid, 4) if None not in (now, paid) else None
    (out / "runs.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    log_mlflow(report, out)
    errored = sum("errored" in r for r in rows)
    if rows and errored / len(rows) > MAX_ERRORED:
        print(f"KHÔNG KẾT LUẬN ĐƯỢC: {errored}/{len(rows)} lần chạy lỗi hạ tầng")
        return 2
    return int(any(r.get("violations") for r in rows))


if __name__ == "__main__":
    sys.exit(main())
