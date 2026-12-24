from alembic import context
from catalog.models import Base
from catalog.settings import get_settings
from ecom_common.db import run_migrations

run_migrations(context, context.config.get_main_option("sqlalchemy.url") or get_settings().catalog_database_url,
               Base.metadata)
