"""cart-order — giỏ, tồn kho, đơn hàng. Design doc: docs/design/checkout-saga.md."""

from ecom_common.service import create_app

from cart_order import agent_checkout, carts, checkout, coupon_routes, return_routes, routes, seller_routes
from cart_order.db import db

app = create_app("cart-order", ready={"database": db.ping})
app.include_router(carts.router)
app.include_router(checkout.router)
app.include_router(agent_checkout.router)
app.include_router(routes.router)
app.include_router(seller_routes.router)
app.include_router(coupon_routes.router)
app.include_router(return_routes.router)
