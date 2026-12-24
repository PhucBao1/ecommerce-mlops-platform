"""Kết nối Postgres (SQLAlchemy, đồng bộ) cho service có DB riêng (ADR-0008).

    db = Database(lambda: get_settings().catalog_database_url, ready_table="products")

    @router.get("/v1/products/{id}")
    def get_product(session: Session = Depends(db.session)): ...
"""

from collections.abc import Iterator
from functools import cached_property
from typing import Callable

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker


class Database:
    """Engine tạo ở lần dùng đầu tiên, để import module không cần DB. Test gán `db.engine`."""

    def __init__(self, url: Callable[[], str], *, ready_table: str, pool_size: int = 10):
        self._url = url
        self._ready_table = ready_table
        self._pool_size = pool_size

    @cached_property
    def engine(self) -> Engine:
        return create_engine(self._url(), pool_size=self._pool_size, max_overflow=10,
                             pool_pre_ping=True)

    @property
    def factory(self) -> sessionmaker[Session]:
        return sessionmaker(self.engine, expire_on_commit=False)

    def session(self) -> Iterator[Session]:
        """FastAPI dependency: một session mỗi request, endpoint tự commit."""
        with self.factory() as session:
            yield session

    def ping(self) -> None:
        """Kết nối được và schema đã migrate."""
        with self.engine.connect() as conn:
            conn.execute(text(f"SELECT 1 FROM {self._ready_table} LIMIT 1"))


def run_migrations(context, url: str, target_metadata) -> None:
    """Thân chung của migrations/env.py."""
    if context.is_offline_mode():
        context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
        with context.begin_transaction():
            context.run_migrations()
        return
    engine = create_engine(url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
