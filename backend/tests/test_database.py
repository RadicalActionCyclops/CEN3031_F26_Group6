from sqlalchemy import inspect, text

from app.core.database import Base, create_database_engine
from app.core.migrations import VERIFICATION_MIGRATION, run_migrations
from app.features.auth import models as auth_models  # noqa: F401
from app.features.verification import models as verification_models  # noqa: F401


def test_sqlite_foreign_keys_are_enabled() -> None:
    database_engine = create_database_engine("sqlite:///:memory:")

    try:
        with database_engine.connect() as connection:
            foreign_keys_enabled = connection.scalar(text("PRAGMA foreign_keys"))
    finally:
        database_engine.dispose()

    assert foreign_keys_enabled == 1


def test_verification_migration_upgrades_existing_database(tmp_path) -> None:
    database_engine = create_database_engine(
        f"sqlite:///{tmp_path / 'existing.sqlite3'}"
    )
    Base.metadata.tables["users"].create(bind=database_engine)

    run_migrations(database_engine)
    run_migrations(database_engine)

    table_names = set(inspect(database_engine).get_table_names())
    assert "email_verification_codes" in table_names
    assert "alumni_verification_requests" in table_names
    with database_engine.connect() as connection:
        versions = connection.scalars(
            text("SELECT version FROM schema_migrations")
        ).all()
    assert versions == [VERIFICATION_MIGRATION]
    database_engine.dispose()
