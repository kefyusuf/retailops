"""Alembic environment: sync SQLAlchemy engine from application Settings."""

from logging.config import fileConfig

from alembic import context
from retailops.config import Settings
from sqlalchemy import engine_from_config, pool

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# App models (M1.2+); migrations remain explicit operations regardless.
from retailops.infrastructure.app_models import AppBase  # noqa: E402

target_metadata = AppBase.metadata


def _database_url() -> str:
    secret = Settings().database_url
    if secret is None:
        raise RuntimeError(
            "RETAILOPS_DATABASE_URL is not set; refusing to run migrations "
            "without an explicit database URL (see .env.example)."
        )
    return secret.get_secret_value().replace(
        "postgresql://", "postgresql+psycopg://", 1
    )


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = _database_url()
    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
