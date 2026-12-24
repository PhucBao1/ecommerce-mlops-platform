"""Mẫu dev Amazon (US-1.14 AC4, ADR-0016)."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from spark_jobs.jobs import make_dev_sample as job


def raw_product(asin="B0", price=12.99, ratings=50, path=("Electronics", "Audio", "Headphones"), **kw):
    return {
        "parent_asin": asin, "title": f"Acme <i></i>X{asin} &amp; Case", "price": price,
        "features": ["one", "two", "three"], "images": [{"large": "http://img/1.jpg"}],
        "categories": list(path), "rating_number": ratings, "average_rating": 4.5,
        "description": ["d"], "store": "Acme", "details": {"Brand": "Acme"},
        "bought_together": None, **kw,
    }


@pytest.fixture
def server():
    """HTTP có hỗ trợ Range; `drop_after` giả lập đứt mạng ở request đầu tiên."""
    state = {"body": b"", "drop_after": None}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            start = int(self.headers["Range"][6:-1])
            data = state["body"][start:]
            if not data:
                self.send_response(416)
                self.end_headers()
                return
            self.send_response(206)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            drop, state["drop_after"] = state["drop_after"], None
            self.wfile.write(data[:drop] if drop else data)

        def log_message(self, *a):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}/f", state
    httpd.shutdown()


def test_chunks_cover_every_line_exactly_once(server):
    url, state = server
    lines = [b"x" * n for n in (3, 0, 10, 1, 7, 7, 2)]
    state["body"] = b"\n".join(lines) + b"\n"
    size = len(state["body"])
    for step in range(1, size + 1):  # mọi cách cắt, kể cả cắt đúng ngay sau '\n'
        got = [ln for s in range(0, size, step)
               for ln in job.iter_lines(url, s, min(s + step, size))]
        assert got == lines, step


def test_resumes_after_connection_drop(server, monkeypatch):
    url, state = server
    monkeypatch.setattr(job.time, "sleep", lambda s: None)
    state["body"] = b"".join(b"line%03d\n" % i for i in range(100))
    state["drop_after"] = 333
    assert list(job.iter_lines(url, 0, len(state["body"]))) == [b"line%03d" % i for i in range(100)]


def test_us_1_14_ac4_product_rules():
    p = job.to_product(raw_product())
    assert p["title"] == "Acme XB0 & Case"
    assert p["price_cents"] == 1299 and len(p["features"]) == 3
    assert job.to_product(raw_product(price=None)) is None
    assert job.to_product(raw_product(price="from 9.99")) is None
    assert job.to_product(raw_product(ratings=19)) is None
    assert job.to_product(raw_product(features=["a", "b"])) is None
    assert job.to_product(raw_product(images=[])) is None


def test_selection_is_stratified_and_nested():
    candidates = [job.to_product(raw_product(f"big{i}", ratings=10_000 - i)) for i in range(400)]
    candidates += [job.to_product(raw_product(f"small{i}", ratings=30 - i, path=("Home", "Rugs")))
                   for i in range(4)]
    big = job.select_products(candidates, 100)
    assert {p["category_path"][0] for p in big[:20]} == {"Electronics", "Home"}
    assert [p["selected_rank"] for p in big] == list(range(1, 101))
    small = job.select_products(candidates, 30)
    assert [p["parent_asin"] for p in small] == [p["parent_asin"] for p in big[:30]]


def test_duplicate_products_across_files_kept_once():
    p = job.to_product(raw_product("same"))
    assert len(job.select_products([p, dict(p)], 10)) == 1


def test_reviews_are_filtered_hashed_and_masked(server, tmp_path):
    url, state = server
    job._write([job.to_product(raw_product("A1"))], job.PRODUCT_SCHEMA, tmp_path / "subset.parquet")

    def review(asin, text, n):
        return json.dumps({
            "rating": 5.0, "title": "t", "text": text, "asin": asin, "parent_asin": asin,
            "user_id": f"REALUSER{n}", "timestamp": 1_600_000_000_000 + n,
            "helpful_vote": n, "verified_purchase": True}).encode()

    trap = 'other product, "parent_asin": "A1" inside text but long enough'
    state["body"] = b"\n".join([
        review("A1", "Call me at 415-555-1234 or a@b.com, see https://x.y/z ok", 1),
        review("ZZ", trap, 2),
        review("A1", "short", 3),
    ]) + b"\n"
    stats = job.reviews_chunk(url, 0, len(state["body"]), tmp_path / "i.parquet",
                              tmp_path / "r.parquet", tmp_path / "subset.parquet", "salt")
    assert stats == {"read": 3, "kept": 2}
    [kept] = job.pq.read_table(tmp_path / "r.parquet").to_pylist()
    assert kept["content"] == "Call me at [phone] or [email], see [link] ok"
    assert kept["user_id"].startswith("usr_az_") and "REALUSER" not in str(kept)


def test_merge_keeps_best_50_and_drops_cross_file_duplicates(tmp_path):
    def rows(ids):
        return [{"review_id": f"r{i}", "parent_asin": "A1", "user_id": "u", "rating": 5, "title": "",
                 "content": "c", "helpful_votes": i, "verified_purchase": True, "ts": i} for i in ids]
    job._write(rows(range(40)), job.REVIEW_SCHEMA, tmp_path / "a.parquet")
    job._write(rows(range(30, 70)), job.REVIEW_SCHEMA, tmp_path / "b.parquet")
    n = job.merge_reviews([tmp_path / "a.parquet", tmp_path / "b.parquet"], tmp_path / "o.parquet")
    votes = job.pq.read_table(tmp_path / "o.parquet")["helpful_votes"].to_pylist()
    assert n == 50 and sorted(votes) == list(range(20, 70))


def test_build_subset_loads_full_rows_in_rank_order(tmp_path):
    for name in ("x", "y"):
        job._write([job.to_product(raw_product(f"{name}{i}", ratings=100 + i)) for i in range(5)],
                   job.PRODUCT_SCHEMA, tmp_path / f"{name}.parquet")
    job.build_subset([tmp_path / "x.parquet", tmp_path / "y.parquet"], 6, tmp_path / "s.parquet")
    rows = job.pq.read_table(tmp_path / "s.parquet").to_pylist()
    assert [r["selected_rank"] for r in rows] == [1, 2, 3, 4, 5, 6]
    assert all(r["features"] for r in rows)
