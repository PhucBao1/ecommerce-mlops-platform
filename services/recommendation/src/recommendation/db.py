from ecom_common.db import Database

from recommendation.settings import get_settings

db = Database(lambda: get_settings().recsys_database_url, ready_table="items")
