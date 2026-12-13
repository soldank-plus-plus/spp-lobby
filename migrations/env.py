import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from shared.env import load_local_env

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name)

# Migrations are hand-written SQL, so there's no model metadata to autogenerate from
target_metadata = None

load_local_env()

# Tests pass the url in through the config, everything else through the env var
url = context.config.get_main_option("sqlalchemy.url") or os.environ["DATABASE_URL"]


def run_migrations_offline() -> None:
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
