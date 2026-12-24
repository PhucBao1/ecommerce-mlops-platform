"""Service search. Design doc: docs/design/search.md."""

from ecom_common.service import create_app

from search.db import db
from search.embedding import get_embedder
from search.routes import router
from search.understanding import get_dictionary


def _ready_model() -> None:
    get_dictionary()
    get_embedder()


# /ready nạp model ở lần gọi đầu, nên request thật đầu tiên không phải chờ
app = create_app("search", ready={"database": db.ping, "model": _ready_model})
app.include_router(router)
