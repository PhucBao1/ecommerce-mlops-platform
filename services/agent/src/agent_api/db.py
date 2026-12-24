from functools import lru_cache

from ecom_common.db import Database
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from agent_api.settings import get_settings

db = Database(lambda: get_settings().agent_database_url, ready_table="conversations")


@lru_cache(maxsize=1)
def get_checkpointer() -> PostgresSaver:
    """Trạng thái đồ thị LangGraph, cùng DB với hội thoại để đồ thị đang chờ duyệt sống qua lần khởi động lại."""
    url = get_settings().agent_database_url.replace("+psycopg", "")
    return PostgresSaver(ConnectionPool(url, min_size=1, max_size=10, open=True, kwargs={
        "autocommit": True, "prepare_threshold": 0, "row_factory": dict_row}))
