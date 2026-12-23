from __future__ import annotations

import asyncio
import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config

from bot.storage import Base
import bot.ai_hub_ledger  # noqa: F401 — register AI Hub tables in shared metadata
import bot.identity  # noqa: F401 — register portal identity tables in shared metadata
import bot.sessions  # noqa: F401 — register portal session tables in shared metadata
import bot.market_research_storage  # noqa: F401 — register append-only market research evidence tables
import bot.canonical_registry_storage  # noqa: F401 — register immutable canonical lineage registry tables
import bot.btc_quorum_policy_storage  # noqa: F401 — register immutable BTC quorum risk policy tables
import bot.btc_security_storage  # noqa: F401 — register BTC security role event tables
import bot.btc_security_sessions  # noqa: F401 — register isolated BTC admin session tables
import bot.btc_security_oidc_transactions  # noqa: F401 — register single-use BTC OIDC transactions
import bot.venue_market_data_storage  # noqa: F401 — register provider-neutral Spot evidence tables

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

database_url = os.environ.get("DATABASE_URL")
if database_url:
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
