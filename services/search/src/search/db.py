from ecom_common.db import Database

from search.settings import get_settings

db = Database(lambda: get_settings().search_database_url, ready_table="search_documents")
