from ecom_common.db import Database

from review.settings import get_settings

db = Database(lambda: get_settings().review_database_url, ready_table="reviews")
