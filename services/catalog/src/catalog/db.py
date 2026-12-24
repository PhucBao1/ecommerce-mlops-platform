from ecom_common.db import Database

from catalog.settings import get_settings

db = Database(lambda: get_settings().catalog_database_url, ready_table="products")
