from alembic import context
from review.models import Base
from review.settings import get_settings
from ecom_common.db import run_migrations

run_migrations(context, context.config.get_main_option("sqlalchemy.url") or get_settings().review_database_url,
               Base.metadata)
