"""python migrate.py on every kind of database it can meet."""
import pytest
from sqlalchemy import create_engine, inspect, text
from sqlmodel import SQLModel

import migrate
from config import settings


@pytest.fixture
def database(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path}/m.db"
    monkeypatch.setattr(settings, "database_url", url)  # migrations read it from here
    return create_engine(url)


def version(database):
    with database.connect() as connection:
        return connection.execute(text("select version_num from alembic_version")).scalar()


def test_a_new_database_and_a_second_run(database):
    migrate.migrate(database)
    first = version(database)
    migrate.migrate(database)
    assert first and version(database) == first and "audit_seals" in inspect(database).get_table_names()


def test_one_that_the_app_created_itself(database):
    SQLModel.metadata.create_all(database)
    with database.begin() as connection:
        connection.execute(text("drop table audit_seals"))  # as if from an older version
        connection.execute(text("insert into users (user_id, email, display_name, role, hashed_password, status, email_verified, created_at, updated_at)"
                                " values ('u', 'a@b.co', 'A', 'BUYER', 'x', 'ACTIVE', 0, '2026-01-01', '2026-01-01')"))
    migrate.migrate(database)
    assert version(database) and "audit_seals" in inspect(database).get_table_names()
    with database.connect() as connection:
        assert connection.execute(text("select email from users")).scalar() == "a@b.co"


def test_one_that_does_not_fit_is_left_alone(database):
    SQLModel.metadata.create_all(database)
    with database.begin() as connection:
        connection.execute(text("alter table merchants drop column logo_url"))
    with pytest.raises(SystemExit, match="logo_url"):
        migrate.migrate(database)
    assert "alembic_version" not in inspect(database).get_table_names()
