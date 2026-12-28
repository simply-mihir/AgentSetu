"""
Bring the database up to date. Safe to run at every start, and by several servers at once.

    python migrate.py

Outside production the app creates missing tables itself, without noting which
migrations they belong to. Such a database is compared with the models first, and
its state is noted only if they match.
"""
import os
import sys

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import Engine, inspect, text
from sqlmodel import SQLModel

import models  # noqa: F401 — registers all tables
from config import settings
from database import engine

HERE = os.path.dirname(os.path.abspath(__file__))
LOCK = 7215002


def _config() -> Config:
    config = Config(os.path.join(HERE, "alembic.ini"))
    config.attributes["keep_logging"] = True  # the app has its own
    config.set_main_option("script_location", os.path.join(HERE, "migrations"))
    return config


def _adopt(database: Engine) -> None:
    """Note a database that the app created by itself as up to date. Changes nothing but adding missing tables."""
    SQLModel.metadata.create_all(database)
    with database.connect() as connection:
        differences = compare_metadata(MigrationContext.configure(connection), SQLModel.metadata)
    if differences:
        listed = "\n".join(f"  {difference}" for difference in differences[:20])
        sys.exit(f"This database was not created by migrations, and it differs from what the app expects:\n{listed}\nNothing was changed in these places.")
    command.stamp(_config(), "head")


def migrate(database: Engine = engine) -> None:
    with database.connect() as connection:
        if not settings.is_sqlite:
            connection.execute(text("SELECT pg_advisory_lock(:lock)"), {"lock": LOCK})
        try:
            tables = inspect(connection).get_table_names()
            if "transactions" in tables and "alembic_version" not in tables:
                _adopt(database)
            else:
                command.upgrade(_config(), "head")
        finally:
            if not settings.is_sqlite:
                connection.execute(text("SELECT pg_advisory_unlock(:lock)"), {"lock": LOCK})


if __name__ == "__main__":
    migrate()
    print("The database is up to date.")
