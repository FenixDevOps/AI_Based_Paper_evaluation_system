"""Alembic migration environment reading DATABASE_URL from backend.config (no secrets in ini)."""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from backend.config import get_settings
from backend.models.pg_models import PgBase

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = PgBase.metadata


def _get_database_url() -> str:
    get_settings.cache_clear()
    settings = get_settings()
    return settings.database_url


def run_migrations_offline() -> None:
    url = _get_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # Pass URL directly to create_engine so URL-encoded '%' characters are untouched
    connectable = create_engine(
        _get_database_url(),
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
