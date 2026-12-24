from alembic import context
from recommendation.models import Base
from recommendation.settings import get_settings
from ecom_common.db import run_migrations

run_migrations(context, context.config.get_main_option("sqlalchemy.url") or get_settings().recsys_database_url,
               Base.metadata)
