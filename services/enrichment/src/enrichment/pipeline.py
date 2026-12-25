"""Trích cho một sản phẩm, hàng đợi của người bán và job chạy lô (design doc 4.2, mục 6).

Không giữ transaction trong lúc chờ LLM: đọc, gọi, rồi khóa dòng và kiểm nội dung chưa đổi mới ghi.
"""

import logging
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import httpx
from ecom_common.service_client import ServiceClient, ServiceToken
from sqlalchemy import func, select, text, update

from enrichment.db import db
from enrichment.extract import BudgetExceeded, Found, LLMUnavailable, extract
from enrichment.metrics import COST, CREATED, DECISIONS, ERRORS, SECONDS, WAITING
from enrichment.models import Job, Product, Suggestion
from enrichment.quality import confidence, may_auto_write
from enrichment.settings import get_settings
from enrichment.taxonomy import load_taxonomy

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 5
RETRY_SECONDS = 5
QUEUE_LOT = 12


@lru_cache(maxsize=1)
def _catalog() -> ServiceClient:
    s = get_settings()
    return ServiceClient(s.catalog_url, ServiceToken(s.svc_client_id, s.svc_client_secret))


def _write_to_catalog(product: Product, found: list[Found]) -> set[str]:
    """Trả id thuộc tính catalog đã nhận. Catalog từ chối hàng người bán đã sửa và khóa đã có."""
    attributes = load_taxonomy()[product.branch].attributes
    response = _catalog().request("POST", f"/v1/internal/products/{product.id}/attributes", json={"attributes": [
        {"key": attributes[f.attribute].key, "value": f.value, "confidence": confidence(product.branch, f.attribute)}
        for f in found]})
    response.raise_for_status()
    written = set(response.json()["written"])
    return {f.attribute for f in found if attributes[f.attribute].key in written}


def process(product_id: str, *, auto_write: bool = False) -> Counter:
    """Trích và lưu. Trả số giá trị `suggested`, `written` và chi phí `cost`."""
    with db.factory() as session:
        product = session.get(Product, product_id)
    if product.branch is None or not product.missing:
        found, stats = [], Counter()
    else:
        with SECONDS.time():
            # Hỏi mọi thuộc tính như lúc đo precision, rồi chỉ giữ thuộc tính còn thiếu
            result = extract(list(load_taxonomy()[product.branch].attributes.values()), product.text)
        found = [f for f in result.found if f.attribute in product.missing]
        stats = Counter(cost=result.cost_usd)
        COST.inc(result.cost_usd)
        CREATED.labels("dropped").inc(result.dropped)
    direct = [f for f in found if may_auto_write(product.branch, f.attribute)] if auto_write and not product.seller_edited else []
    written = _write_to_catalog(product, direct) if direct else set()

    with db.factory() as session, session.begin():
        now = session.get(Product, product_id, with_for_update=True)
        if now.input_hash != product.input_hash:
            return stats  # người bán vừa sửa tiếp: event mới đã xếp hàng lại
        now.extracted_hash, now.queued_at, now.attempts = now.input_hash, None, 0
        session.execute(update(Suggestion).where(Suggestion.product_id == product_id, Suggestion.status == "pending")
                        .values(status="superseded", decided_at=func.now()))
        rejected = set(session.execute(select(Suggestion.attribute, Suggestion.value).where(
            Suggestion.product_id == product_id, Suggestion.status == "rejected")).tuples())
        for f in found:
            status = "written" if f.attribute in written else "pending"
            # Trong lúc chờ LLM người bán có thể đã tự điền, hoặc trước đó đã bỏ đúng giá trị này
            if status == "pending" and (f.attribute not in now.missing or (f.attribute, f.value) in rejected):
                continue
            session.add(Suggestion(
                product_id=product_id, seller_id=now.seller_id, branch=product.branch, attribute=f.attribute, value=f.value,
                evidence=f.evidence, confidence=confidence(product.branch, f.attribute), status=status,
                decided_at=func.now() if status == "written" else None))
            kind = "written" if status == "written" else "suggested"
            stats[kind] += 1
            CREATED.labels(kind).inc()
        if written:
            DECISIONS.labels("written").inc(len(written))
    return stats


# ---------------------------------------------------------------- hàng đợi của người bán

def _from_queue(product_id: str) -> None:
    try:
        process(product_id)
        return
    except BudgetExceeded:
        ERRORS.labels("budget").inc()
        wait, attempts = 600, Product.attempts  # chờ ngân sách không tính là lỗi
    except (LLMUnavailable, httpx.HTTPError) as exc:
        ERRORS.labels("unavailable").inc()
        logger.warning("enrichment_retry", extra={"product_id": product_id, "error": str(exc)})
        wait, attempts = RETRY_SECONDS, Product.attempts + 1
    with db.factory() as session, session.begin():
        session.execute(update(Product).where(Product.id == product_id, Product.queued_at.is_not(None)).values(
            attempts=attempts, updated_at=Product.updated_at,
            queued_at=func.now() + func.make_interval(0, 0, 0, 0, 0, 0, wait * func.power(2, Product.attempts))))
        # Quá số lần thử thì bỏ khỏi hàng đợi; `attempts` giữ lại để giao diện biết là đã thất bại
        session.execute(update(Product).where(Product.id == product_id, Product.attempts >= MAX_ATTEMPTS).values(queued_at=None))


def drain_queue() -> int:
    with db.factory() as session:
        ids = session.scalars(select(Product.id).where(Product.queued_at <= func.now())
                              .order_by(Product.queued_at).limit(QUEUE_LOT)).all()
        oldest = session.scalar(select(func.extract("epoch", func.now() - func.min(Product.queued_at))))
    WAITING.set(max(float(oldest or 0), 0))
    if ids:
        with ThreadPoolExecutor(get_settings().llm_concurrency) as pool:
            list(pool.map(_from_queue, ids))
    return len(ids)


# ---------------------------------------------------------------- job chạy lô

def budget_left() -> float:
    """Phần ngân sách tháng còn lại của khóa, 0–1. Gateway cập nhật chi tiêu trễ khoảng một phút."""
    s = get_settings()
    response = httpx.get(f"{s.llm_gateway_url}/key/info", headers={"Authorization": f"Bearer {s.llm_gateway_key}"}, timeout=10)
    response.raise_for_status()
    info = response.json()["info"]
    return 1 - (info["spend"] or 0) / info["max_budget"] if info.get("max_budget") else 1.0


def _candidates(job: Job, exclude: set[str]) -> list[str]:
    limit = get_settings().batch_size
    if job.max_products is not None:
        limit = min(limit, job.max_products - job.done - job.failed)
    stmt = select(Product.id).where(Product.branch.is_not(None), Product.status == "ACTIVE", Product.missing != [],
                                    Product.extracted_hash.is_distinct_from(Product.input_hash))
    if job.branch:
        stmt = stmt.where(Product.branch == job.branch)
    if exclude:
        stmt = stmt.where(Product.id.not_in(exclude))
    with db.factory() as session:
        return list(session.scalars(stmt.order_by(Product.id).limit(max(limit, 0))))


def _one(product_id: str, auto_write: bool) -> Counter | Exception:
    try:
        return process(product_id, auto_write=auto_write)
    except (BudgetExceeded, LLMUnavailable, httpx.HTTPError) as exc:
        return exc


def _save(job_id: str, stats: Counter | None = None, status: str | None = None) -> Job:
    with db.factory() as session, session.begin():
        job = session.get(Job, job_id, with_for_update=True)
        for name, amount in (stats or {}).items():
            setattr(job, name, getattr(job, name) + amount)
        if status:
            job.status = status
            job.finished_at = None if status == "RUNNING" else func.now()
    with db.factory() as session:
        return session.get(Job, job_id)


def run_jobs() -> str | None:
    """Chạy tiếp job đang dở. Tiến độ nằm ở từng sản phẩm, nên dừng lúc nào cũng chạy tiếp được, không trích lại."""
    with db.engine.connect() as lock:
        if not lock.scalar(text("SELECT pg_try_advisory_lock(hashtext('enrichment-jobs'))")):
            return None
        try:
            with db.factory() as session:
                job_id = session.scalar(select(Job.id).where(Job.status.in_(["RUNNING", "QUEUED"]))
                                        .order_by(Job.created_at).limit(1))
            return _run(job_id) if job_id else None
        finally:
            lock.execute(text("SELECT pg_advisory_unlock(hashtext('enrichment-jobs'))"))


def _run(job_id: str) -> str:
    job, broken = _save(job_id, status="RUNNING"), set()
    with ThreadPoolExecutor(get_settings().llm_concurrency) as pool:
        while ids := _candidates(job, broken):
            if budget_left() <= get_settings().budget_reserve:
                return _save(job_id, status="STOPPED_BUDGET").status
            results = list(pool.map(lambda i: _one(i, job.auto_write), ids))
            stats = sum((r for r in results if isinstance(r, Counter)), Counter())
            errors = {i for i, r in zip(ids, results) if not isinstance(r, Counter)}
            broken |= errors
            job = _save(job_id, {"done": len(ids) - len(errors), "failed": len(errors), "suggested": stats["suggested"],
                                 "written": stats["written"], "cost_usd": stats["cost"]})
            logger.info("enrichment_lot", extra={"job_id": job_id, "done": job.done, "failed": job.failed})
            if any(isinstance(r, BudgetExceeded) for r in results):
                return _save(job_id, status="STOPPED_BUDGET").status
            if len(errors) == len(ids):
                return _save(job_id, status="FAILED").status
    return _save(job_id, status="DONE").status
