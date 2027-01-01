"""The migrations must produce exactly the schema that the models describe."""
import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

import database
from database import Base
from tests.conftest import engine as shared_engine


def drop_everything(engine):
    Base.metadata.drop_all(bind=engine)
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE IF EXISTS alembic_version"))


@pytest.fixture
def empty_database(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'empty.db'}") if database.is_sqlite else shared_engine
    monkeypatch.setattr(database, "engine", engine)
    drop_everything(engine)
    yield engine
    drop_everything(engine)
    if database.is_sqlite:
        engine.dispose()


def differences(engine):
    with engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": not database.is_sqlite})
        return compare_metadata(context, Base.metadata)


def test_migrations_match_the_models(empty_database):
    database.run_migrations()
    assert differences(empty_database) == []
    database.run_migrations()  # running again changes nothing


def test_database_from_before_migrations_keeps_its_data(empty_database):
    Base.metadata.create_all(bind=empty_database)
    Base.metadata.tables["reports"].drop(bind=empty_database)
    with empty_database.begin() as connection:
        connection.execute(Base.metadata.tables["organizations"].insert().values(name="Acme", slug="acme", plan="free"))

    database.run_migrations()

    assert "reports" in inspect(empty_database).get_table_names()
    assert differences(empty_database) == []
    with empty_database.connect() as connection:
        assert connection.execute(text("SELECT name FROM organizations")).scalar() == "Acme"


def test_migrations_can_be_undone(empty_database):
    from alembic import command
    from alembic.config import Config

    database.run_migrations()
    config = Config("alembic.ini")
    with empty_database.begin() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, "base")
    assert inspect(empty_database).get_table_names() == ["alembic_version"]
