from alembic import context
from cart_order.models import Base
from cart_order.settings import get_settings
from ecom_common.db import run_migrations

run_migrations(context, context.config.get_main_option("sqlalchemy.url") or get_settings().order_database_url,
               Base.metadata)
