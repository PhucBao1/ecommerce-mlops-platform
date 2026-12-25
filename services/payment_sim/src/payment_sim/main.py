"""payment-sim — cổng thanh toán giả lập, không có dữ liệu thẻ. Design doc: docs/design/payment-sim.md."""

from ecom_common.service import create_app

from payment_sim import pay_page, routes, seller_routes
from payment_sim.db import db
from payment_sim.settings import get_settings

app = create_app("payment-sim", ready={"database": db.ping}, on_startup=get_settings)
app.include_router(routes.router)
app.include_router(seller_routes.router)
app.include_router(pay_page.router)
