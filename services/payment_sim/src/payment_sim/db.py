from ecom_common.db import Database

from payment_sim.settings import get_settings

db = Database(lambda: get_settings().payment_database_url, ready_table="payments", pool_size=20)
