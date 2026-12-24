"""notification — thông báo trong app và email. Design doc: docs/design/notification.md."""

from ecom_common.service import create_app

from notification.db import db
from notification.routes import router
from notification.stream import hub

app = create_app("notification", ready={"database": db.ping}, on_startup=hub.start, on_shutdown=hub.stop)
app.include_router(router)
