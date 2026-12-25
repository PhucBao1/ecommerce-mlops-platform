"""`catalog.product.upserted.v1` → bản chụp, hàng đợi trích, và kết quả người bán đã chọn (design doc 4.2)."""

import hashlib

from ecom_events.consumer import handler
from ecom_events.envelope import Envelope
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from enrichment.extract import fingerprint, product_text
from enrichment.metrics import DECISIONS
from enrichment.models import Product, Suggestion
from enrichment.taxonomy import branch_of, load_taxonomy

GROUP = "enrichment"
PEOPLE = {"user", "agent"}


@handler("catalog.product.upserted.v1", group=GROUP)
def on_product(envelope: Envelope, session: Session) -> None:
    p = envelope.payload
    by_person = envelope.actor.type in PEOPLE
    product = session.get(Product, p["product_id"], with_for_update=True)
    if product is None:
        product = Product(id=p["product_id"], seller_edited=False, attempts=0)
        session.add(product)
    elif product.version > p["version"]:
        return
    branch = branch_of(p["category_path"])
    missing = branch.missing(p["attributes"]) if branch else []
    text = product_text(p["title"], p["features"], p["description"])
    product.seller_id = p["seller_id"]
    product.version, product.status, product.title, product.text = p["version"], p["status"], p["title"], text
    product.branch = branch.id if branch else None
    product.attributes = p["attributes"]
    product.missing = [a.id for a in missing]
    product.missing_required = sum(a.required for a in missing)
    product.seller_edited = product.seller_edited or by_person
    product.input_hash = hashlib.sha256(f"{fingerprint()}\x1f{product.branch}\x1f{text}".encode()).hexdigest()
    session.flush()
    _settle(session, product, envelope.actor.id if by_person else None)
    if by_person and missing and product.status != "HIDDEN" and product.extracted_hash != product.input_hash:
        product.queued_at, product.attempts = func.now(), 0


def _settle(session: Session, product: Product, person: str | None) -> None:
    """Giá trị người bán đã lưu cho biết gợi ý được nhận nguyên hay đã sửa (US-3.1 AC3)."""
    taxonomy = load_taxonomy()
    for s in session.scalars(select(Suggestion).where(Suggestion.product_id == product.id, Suggestion.status == "pending")):
        attribute = taxonomy[s.branch].attributes.get(s.attribute) if s.branch == product.branch else None
        saved = attribute.find(product.attributes) if attribute else None
        if attribute and saved is None:
            continue
        if person and saved:
            normal = attribute.normalize(saved)
            s.status = "accepted" if normal and attribute.same(normal, s.value) else "edited"
            s.final_value, s.decided_by = saved, person
        else:
            s.status = "superseded"
        s.decided_at = func.now()
        DECISIONS.labels(s.status).inc()
