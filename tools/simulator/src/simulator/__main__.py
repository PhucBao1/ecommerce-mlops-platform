"""Traffic mô phỏng: phát lại phiên REES46 bằng cách gọi API thật (US-1.14 AC2, data-foundation 4.6).

    make simulate ARGS="--rate 5 --minutes 10"            # 5 phiên/phút
    make simulate ARGS="--mode search --visitors 3000"    # traffic cho A/B tìm kiếm, chạy hết tốc độ
"""

import argparse
import itertools
import json
import logging
import random
import signal
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from simulator.behavior import load_terms, make_query, pick_click
from simulator.shop import Settings, Shop, Visit

logger = logging.getLogger("simulator")
ONLINE_SHARE, ABANDON_PAYMENT = 0.6, 0.08


class Runner:
    def __init__(self, shop: Shop, terms: dict[str, list[str]], *, max_wait: float, users: int, stop: threading.Event):
        self.shop, self.terms, self.max_wait, self.users, self.stop = shop, terms, max_wait, users, stop
        self.stats: Counter = Counter()

    def _count(self, *names: str) -> None:
        self.stats.update(names)

    def run(self, session: dict, seed: int, mode: str) -> None:
        try:
            (self.search_visit if mode == "search" else self.replay)(session, random.Random(seed))
            self._count("sessions")
        except Exception as exc:
            self._count("failed")
            logger.warning("phiên lỗi: %s: %s", type(exc).__name__, exc)

    def _search(self, visit: Visit, rng: random.Random, target: dict) -> bool:
        """Một lần tìm món `target`; True nếu khách bấm vào một kết quả."""
        result = visit.search(make_query(rng, target["title"], target["brand"], self.terms))
        self._count("searches")
        ids = [i["id"] for i in result["items"]]
        info = self.shop.products(ids)
        ranked = [(i, info[i]["category_id"] if i in info else "") for i in ids]
        position = pick_click(rng, ranked, (target["id"], target["category_id"]))
        if position is None:
            return False
        visit.track("search_result.clicked", search_request_id=result["search_request_id"], product_id=ids[position],
                    position=position + 1)
        visit.track("product.viewed", product_id=ids[position], source="search")
        self._count("search_clicks")
        return True

    def search_visit(self, session: dict, rng: random.Random) -> None:
        """Mỗi khách tìm 1–4 món; món nào không bấm được gì thì đa số thử lại một lần."""
        visit = Visit(self.shop, session["visitor"])
        wanted = list(self.shop.products([p for _, p, _ in session["steps"]]).values())
        for _ in range(rng.choice([1, 1, 2, 2, 3, 4])):
            target = rng.choice(wanted)
            if not self._search(visit, rng, target) and rng.random() < 0.6:
                self._search(visit, rng, target)
        visit.flush()

    def replay(self, session: dict, rng: random.Random) -> None:
        steps = session["steps"]
        info = self.shop.products([p for _, p, _ in steps])
        # Phiên chỉ xem là khách vãng lai. Khóa theo visitor để một khách luôn là cùng một tài khoản.
        buys = any(kind != "view" for kind, _, _ in steps)
        user = f"sim-{random.Random(session['visitor']).randrange(self.users) + 1:04d}" if buys else None
        visit = Visit(self.shop, session["visitor"], user)
        if rng.random() < 0.5:
            home = visit.home()
            shown = [(i["product_id"], c["category_id"]) for i in home["items"]
                     if (c := self.shop.products([i["product_id"]]).get(i["product_id"]))]
            first = info.get(steps[0][1], {})
            position = pick_click(rng, shown, (steps[0][1], first.get("category_id", "")))
            if position is not None:
                visit.track("recommendation.clicked", recommendation_id=home["recommendation_id"],
                            product_id=shown[position][0], position=position + 1)
                visit.track("product.viewed", product_id=shown[position][0], source="reco")
                self._count("reco_clicks")
        elif steps[0][1] in info:
            self._search(visit, rng, info[steps[0][1]])
        in_cart = False
        for (kind, product_id, at), previous in zip(steps, [0, *(s[2] for s in steps)]):
            if self.stop.wait(min(at - previous, self.max_wait)):
                break
            product = info.get(product_id)
            if product is None:
                self._count("unknown_product")
                continue
            if kind == "view":
                visit.track("product.viewed", product_id=product_id, source="browse")
                self._count("views")
            elif kind == "cart" or not in_cart:
                in_cart |= visit.add_to_cart(product["default_variant_id"], "browse")
                self._count("cart_adds" if in_cart else "cart_refused")
            if kind == "purchase" and in_cart:
                outcome = visit.checkout(online=rng.random() < ONLINE_SHARE, pay=rng.random() > ABANDON_PAYMENT)
                self._count("orders" if outcome in ("AWAITING_PAYMENT", "CONFIRMED") else f"checkout_{outcome}")
                in_cart = False
        visit.flush()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sessions", type=Path, default=Path("/data/replay_sessions.jsonl"))
    parser.add_argument("--terms", type=Path, default=Path("/app/configs/search/vi_en_terms.yaml"))
    parser.add_argument("--mode", choices=("replay", "search"), default="replay")
    parser.add_argument("--rate", type=float, default=5, help="phiên/phút ở chế độ replay")
    parser.add_argument("--minutes", type=float, default=0, help="0 = chạy tới khi dừng")
    parser.add_argument("--visitors", type=int, default=1000, help="số khách ở chế độ search")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--max-wait", type=float, default=5, help="giây tối đa giữa hai thao tác")
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())

    sessions = [json.loads(line) for line in args.sessions.open()]
    settings, rng = Settings(), random.Random(args.seed)
    rng.shuffle(sessions)
    runner = Runner(Shop(settings), load_terms(args.terms), max_wait=args.max_wait, users=settings.simulated_users, stop=stop)
    with ThreadPoolExecutor(args.workers) as pool:
        if args.mode == "search":
            one_each = list({s["visitor"]: s for s in sessions}.values())[:args.visitors]
            for i, session in enumerate(one_each):
                pool.submit(lambda s=session, n=i: None if stop.is_set() else runner.run(s, args.seed * 1_000_003 + n, "search"))
        else:
            deadline = time.monotonic() + args.minutes * 60 if args.minutes else float("inf")
            for i, session in enumerate(itertools.cycle(sessions)):
                if stop.is_set() or time.monotonic() >= deadline:
                    break
                pool.submit(runner.run, session, args.seed * 1_000_003 + i, "replay")
                if i % 50 == 49:
                    logger.info("%s", dict(runner.stats))
                stop.wait(rng.expovariate(args.rate / 60))  # khách tới ngẫu nhiên (Poisson), không đều như kim đồng hồ
    print(json.dumps(dict(runner.stats)))


if __name__ == "__main__":
    main()
