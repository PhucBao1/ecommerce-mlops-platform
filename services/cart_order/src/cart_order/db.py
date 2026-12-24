from ecom_common.db import Database

from cart_order.settings import get_settings

db = Database(lambda: get_settings().order_database_url, ready_table="orders", pool_size=20)
