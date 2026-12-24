from functools import lru_cache

from ecom_common.db import Database
from sqlalchemy import Engine, create_engine

from search.settings import get_settings

db = Database(lambda: get_settings().search_database_url, ready_table="search_documents")

VECTOR_WORKERS = 8


@lru_cache(maxsize=1)
def _vector_engine(main: Engine) -> Engine:
    # Lọc chặt vẫn đủ 100 kết quả: pgvector 0.8 quét tiếp chỉ mục khi bộ lọc loại bớt
    options = "-c hnsw.ef_search=100 -c hnsw.iterative_scan=relaxed_order"
    return create_engine(main.url, pool_size=VECTOR_WORKERS, max_overflow=0, pool_pre_ping=True,
                         connect_args={"options": options})


def vector_engine() -> Engine:
    """Nhóm kết nối riêng cho nhánh vector, mỗi luồng một kết nối.

    Lấy kết nối thứ hai từ nhóm chung thì lúc đông các request giữ kết nối đầu sẽ chờ lẫn nhau tới khi hết giờ.
    """
    return _vector_engine(db.engine)
