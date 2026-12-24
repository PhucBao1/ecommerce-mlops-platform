from ecom_common.db import Database

from notification.settings import get_settings

db = Database(lambda: get_settings().notification_database_url, ready_table="notifications")
