from alembic import context
from payment_sim.models import Base
from payment_sim.settings import get_settings
from ecom_common.db import run_migrations

run_migrations(context, context.config.get_main_option("sqlalchemy.url") or get_settings().payment_database_url,
               Base.metadata)
