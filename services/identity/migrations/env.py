from logging.config import fileConfig

from alembic import context
from identity.models import Base
from identity.settings import get_settings
from sqlalchemy import create_engine

config = context.config
if config.config_file_name is not None:
    # Không tắt logger đã có (Alembic chạy trong tiến trình pytest làm câm log module khác)
    fileConfig(config.config_file_name, disable_existing_loggers=False)


def _url() -> str:
    # Test truyền URL qua config (Testcontainers); chạy thật lấy từ env
    return config.get_main_option("sqlalchemy.url") or get_settings().identity_database_url


def run_migrations_offline() -> None:
    context.configure(url=_url(), target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_url())
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
