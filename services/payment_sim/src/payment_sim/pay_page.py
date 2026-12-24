"""Trang của "cổng" giả lập: `/pay/{payment_id}` (design doc mục 3, US-1.10 AC3)."""

from html import escape

from ecom_common.problems import not_found
from fastapi import APIRouter, Depends, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from payment_sim.db import db
from payment_sim.models import Payment
from payment_sim.providers import PROVIDERS

router = APIRouter(include_in_schema=False)
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
    "Referrer-Policy": "no-referrer", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
}
PAGE = """<!doctype html><html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Thanh toán thử nghiệm</title>
<style>
:root{{color-scheme:light dark}}body{{font:16px/1.5 system-ui,sans-serif;margin:0;display:grid;place-items:center;min-height:100vh;background:Canvas;color:CanvasText}}
main{{width:min(26rem,calc(100vw - 2rem));border:1px solid #8884;border-radius:12px;padding:1.5rem;box-sizing:border-box}}
.note{{background:#fef3c7;color:#78350f;border-radius:8px;padding:.6rem .8rem;font-weight:600;font-size:.9rem}}
.amount{{font-size:2rem;font-weight:700;margin:.25rem 0 1rem}}small{{opacity:.7}}
button,a.b{{display:block;width:100%;box-sizing:border-box;padding:.7rem;margin-top:.6rem;border-radius:8px;border:1px solid #8886;background:transparent;color:inherit;font:inherit;text-align:center;text-decoration:none;cursor:pointer}}
button.p{{background:#15803d;border-color:#15803d;color:#fff;font-weight:600}}
</style></head><body><main>
<p class="note">Môi trường thử nghiệm — không trừ tiền thật</p>
{body}
</main></body></html>"""


def _load(session: Session, payment_id: str) -> Payment:
    payment = session.get(Payment, payment_id)
    if payment is None or payment.provider != "simulated":
        raise not_found("thanh toán")
    return payment


def _return_url(payment: Payment) -> str:
    return payment.return_url or "/"


@router.get("/pay/{payment_id}")
def pay_page(payment_id: str, session: Session = Depends(db.session)) -> HTMLResponse:
    p = _load(session, payment_id)
    if p.status != "CREATED":
        body = f'<p>Giao dịch này đã kết thúc.</p><a class="b" href="{escape(_return_url(p), quote=True)}">Về cửa hàng</a>'
    else:
        body = f"""<small>Đơn {escape(p.order_id)}</small><p class="amount">${p.amount_cents // 100:,}.{p.amount_cents % 100:02d}</p>
<form method="post"><button class="p" name="result" value="success">Thanh toán thành công</button>
<button name="result" value="fail">Thanh toán thất bại</button>
<button name="result" value="cancel">Hủy và quay lại</button></form>"""
    return HTMLResponse(PAGE.format(body=body), headers=HEADERS)


@router.post("/pay/{payment_id}")
def pay_submit(payment_id: str, result: str = Form(), session: Session = Depends(db.session)) -> RedirectResponse:
    payment = _load(session, payment_id)
    url, ref, amount = _return_url(payment), payment.provider_ref, payment.amount_cents
    session.commit()  # trả kết nối trước khi "cổng" gọi IPN ngược lại chính service này
    PROVIDERS["simulated"].settle(ref, amount, success=result == "success")
    return RedirectResponse(url, status_code=303, headers=HEADERS)
