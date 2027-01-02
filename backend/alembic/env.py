"""Alembic environment. Used by the alembic command and by database.run_migrations()."""
from logging.config import fileConfig

from alembic import context

import models  # noqa: F401  (registers every table on Base.metadata)
from database import DATABASE_URL, Base, engine, is_sqlite

config = context.config


def run(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        compare_type=not is_sqlite,  # SQLite has no UUID type to compare
        render_as_batch=is_sqlite,  # SQLite cannot alter most columns in place
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    context.configure(url=DATABASE_URL, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
elif config.attributes.get("connection") is not None:
    # Called by the server at startup, which has set up its own logging.
    run(config.attributes["connection"])
else:
    fileConfig(config.config_file_name)
    with engine.connect() as connection:
        run(connection)
