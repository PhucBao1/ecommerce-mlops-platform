from agent_api.models import Base
from agent_api.settings import get_settings
from alembic import context
from ecom_common.db import run_migrations

run_migrations(context, context.config.get_main_option("sqlalchemy.url") or get_settings().agent_database_url,
               Base.metadata)
