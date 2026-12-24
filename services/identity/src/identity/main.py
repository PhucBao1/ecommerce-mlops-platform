"""Service identity — hồ sơ, ủy quyền cho agent, mandate, sổ địa chỉ.

Design doc: identity-and-auth mục 4.4, delegation-and-mandates.
"""

from ecom_common.service import create_app
from sqlalchemy import text

from identity import addresses, consents, contacts, delegations, mandates, users
from identity.db import get_engine
from identity.settings import get_settings


def _database_ready() -> None:
    with get_engine().connect() as conn:
        conn.execute(text("SELECT 1 FROM mandates LIMIT 1"))


# get_settings: thiếu MANDATE_SECRET thì dừng ngay lúc khởi động, không đợi tới mandate đầu tiên
app = create_app("identity", ready={"database": _database_ready}, on_startup=get_settings)
for module in (users, contacts, consents, addresses, delegations, mandates):
    app.include_router(module.router)
