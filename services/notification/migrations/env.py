from alembic import context
from notification.models import Base
from notification.settings import get_settings
from ecom_common.db import run_migrations

run_migrations(context, context.config.get_main_option("sqlalchemy.url") or get_settings().notification_database_url,
               Base.metadata)
