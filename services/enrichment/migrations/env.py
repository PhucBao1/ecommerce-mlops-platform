from alembic import context
from enrichment.models import Base
from enrichment.settings import get_settings
from ecom_common.db import run_migrations

run_migrations(context, context.config.get_main_option("sqlalchemy.url") or get_settings().enrichment_database_url,
               Base.metadata)
