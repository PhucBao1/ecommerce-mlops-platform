from ecom_common.db import Database

from enrichment.settings import get_settings

db = Database(lambda: get_settings().enrichment_database_url, ready_table="suggestions")
