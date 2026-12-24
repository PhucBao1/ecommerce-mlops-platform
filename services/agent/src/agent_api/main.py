"""Trợ lý mua sắm. Design doc: docs/design/agent-v2.md."""

import logging

from ecom_common.service import create_app

from agent_api import routes
from agent_api.db import db
from agent_api.policies import get_policies

# Nạp model embedding lúc khởi động, không để khách đầu tiên chờ
app = create_app("agent-api", ready={"database": db.ping, "policies": get_policies}, on_startup=get_policies)
# httpx ghi cả URL ở mức INFO, trong đó có câu tìm kiếm của khách
logging.getLogger("httpx").setLevel(logging.WARNING)
app.include_router(routes.router)
