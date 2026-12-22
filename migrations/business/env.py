"""Alembic environment for business databases, separate from local app data."""

import os

from alembic import context
from sqlalchemy import engine_from_config, pool
from src.infrastructure.database.business import (
    audit_models,  # noqa: F401
    company_models,  # noqa: F401
    pbac_models,  # noqa: F401
    project_models,  # noqa: F401
    verification_models,  # noqa: F401
    user_models,  # noqa: F401
    tenant_models,  # noqa: F401
)
from src.infrastructure.database.business.base import BusinessBase

config = context.config
target_metadata = BusinessBase.metadata


def database_url() -> str:
    url = os.environ.get("CONSTRUCTION_DATABASE_URL")
    if not url:
        raise RuntimeError("Set CONSTRUCTION_DATABASE_URL before running business migrations.")
    return url


def run_migrations_offline() -> None:
    context.configure(
        url=database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    section = config.get_section(config.config_ini_section) or {}
    section["sqlalchemy.url"] = database_url().replace("%", "%%")
    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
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
    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
