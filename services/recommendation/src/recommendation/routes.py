"""`POST /v1/recommendations` — ba vị trí gợi ý (design doc recsys-v2 mục 3, 4.1)."""

import uuid
from typing import Annotated, Iterable

from ecom_common.auth import JWTVerifier, Principal, get_verifier
from fastapi import APIRouter, BackgroundTasks, Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from prometheus_client import Counter
from sqlalchemy import select
from sqlalchemy.orm import Session

from recommendation import events
from recommendation.db import db
from recommendation.engine import Engine
from recommendation.experiment import home_variant
from recommendation.live import Live, get_live
from recommendation.models import Activity, Item, Stock
from recommendation.schemas import RecommendationRequest, Recommendations, RecommendedProduct

router = APIRouter(prefix="/v1", tags=["recommendations"])
SERVED = Counter("recommendations_served_total", "Lượt trả gợi ý", ["slot", "strategy"])
EMPTY = Counter("recommendations_empty_total", "Lượt không có gì để gợi ý", ["slot"])

MAX_HISTORY = 20
CANDIDATES = 300
TITLE_LENGTH = 45


def optional_principal(credentials: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False)),
                       verifier: JWTVerifier = Depends(get_verifier)) -> Principal | None:
    """Khách chưa đăng nhập vẫn có gợi ý; có token thì token phải hợp lệ."""
    return verifier.verify(credentials.credentials) if credentials else None


def _sellable(session: Session, product_ids: Iterable[str]) -> dict[str, str]:
    """{product_id: tiêu đề} của sản phẩm đang bán và còn hàng. Chưa biết tồn kho thì coi như còn."""
    rows = session.execute(
        select(Item.product_id, Item.title).outerjoin(Stock, Stock.variant_id == Item.variant_id)
        .where(Item.product_id.in_(list(product_ids)), Item.status == "ACTIVE",
               (Stock.available.is_(None)) | (Stock.available > 0)))
    return dict(rows.all())


def _short(title: str) -> str:
    return title if len(title) <= TITLE_LENGTH else title[:TITLE_LENGTH].rsplit(" ", 1)[0].rstrip(" ,-–:;(") + "…"


def _titles(session: Session, engine: Engine, items: Iterable[int]) -> dict[int, str]:
    ids = {engine.ids[i]: i for i in items}
    rows = session.execute(select(Item.product_id, Item.title).where(Item.product_id.in_(list(ids))))
    return {ids[p]: _short(t) for p, t in rows}


Pick = tuple[int, float, str]


def _home(session: Session, engine: Engine, subjects: list[str], k: int, max_per_category: int) -> tuple[str, list[Pick]]:
    rows = session.scalars(select(Activity).where(Activity.subject.in_(subjects))
                           .order_by(Activity.last_at.desc()).limit(200)).all() if subjects else []
    disliked = {a.product_id for a in rows if a.disliked}
    history = engine.known(list(dict.fromkeys(a.product_id for a in rows if a.product_id not in disliked)))[:MAX_HISTORY]
    skip = {a.product_id for a in rows}
    if history:
        strategy, (ranked, scores) = "personalized", engine.for_history(history, CANDIDATES)
    else:
        strategy, ranked = "trending", engine.trending()[:CANDIDATES]
        scores = engine.arrays["trending"][ranked]
    sellable = _sellable(session, (engine.ids[i] for i in ranked))
    titles = _titles(session, engine, history)
    leaf, used, picks = engine.arrays["leaf"], {}, []
    for i, score in zip(ranked.tolist(), scores.tolist()):
        if engine.ids[i] in skip or engine.ids[i] not in sellable or used.get(leaf[i], 0) >= max_per_category:
            continue
        used[leaf[i]] = used.get(leaf[i], 0) + 1
        source = engine.related(i, history)
        if source in titles:
            reason = f"Vì bạn quan tâm “{titles[source]}”"
        else:
            reason = "Có thể bạn thích" if history else "Đang được nhiều người mua"
        picks.append((i, score, reason))
        if len(picks) == k:
            break
    return strategy, picks


def _similar(session: Session, engine: Engine, product_id: str, k: int) -> list[Pick]:
    [item] = engine.known([product_id]) or [None]
    if item is None:
        return []
    ranked = engine.similar(item).tolist()
    sellable = _sellable(session, (engine.ids[i] for i in ranked))
    return [(i, 1 / (n + 1), "Tương tự sản phẩm đang xem") for n, i in enumerate(ranked) if engine.ids[i] in sellable][:k]


def _complements(session: Session, engine: Engine, cart: list[str], k: int) -> list[Pick]:
    ranked = engine.complements(engine.known(cart))[:CANDIDATES]
    sellable = _sellable(session, (engine.ids[i] for i, _, _ in ranked))
    kept = [r for r in ranked if engine.ids[r[0]] in sellable][:k]
    titles = _titles(session, engine, {source for _, _, source in kept})
    return [(i, score, f"Hay được mua cùng “{titles[source]}”" if source in titles else "Hay được mua cùng")
            for i, score, source in kept]


@router.post("/recommendations", response_model=Recommendations)
def recommend(body: RecommendationRequest, background: BackgroundTasks,
              x_session_id: Annotated[str | None, Header(max_length=64)] = None,
              x_visitor_id: Annotated[str | None, Header(max_length=64)] = None,
              principal: Principal | None = Depends(optional_principal), session: Session = Depends(db.session),
              live: Live = Depends(get_live)):
    """Danh tính lấy từ token; khách thì theo `X-Session-Id` (cookie phiên, BFF chuyển vào)."""
    user_id = principal.user_id if principal and principal.actor.type != "service" else None
    engine, variant = live.current(), None
    if body.slot == "home.for_you":
        max_per_category, variant = home_variant(x_visitor_id)
        # Cả hai: những gì xem trước khi đăng nhập trong cùng phiên vẫn được tính
        subjects = [s for s in (user_id and f"u:{user_id}", x_session_id and f"s:{x_session_id}") if s]
        strategy, picks = _home(session, engine, subjects if body.personalize else [], body.top_k,
                                max_per_category)
    elif body.slot == "pdp.similar":
        strategy, picks = "similar", _similar(session, engine, body.product_id, body.top_k)
    else:
        strategy, picks = "complements", _complements(session, engine, body.cart_product_ids, body.top_k)
    SERVED.labels(body.slot, strategy).inc()
    if not picks:
        EMPTY.labels(body.slot).inc()
    response = Recommendations(
        recommendation_id=f"rec_{uuid.uuid4().hex}", slot=body.slot, strategy=strategy, model_version=engine.version,
        items=[RecommendedProduct(product_id=engine.ids[i], score=round(s, 6), reason=r) for i, s, r in picks])
    background.add_task(events.served, response=response.model_dump(), user_id=user_id, session_id=x_session_id,
                        anonymous_id=x_visitor_id, choice=variant if picks else None)
    background.add_task(live.refresh_if_stale)
    return response
