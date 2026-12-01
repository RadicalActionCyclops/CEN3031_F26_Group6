from sqlalchemy import Engine, text

from app.core.database import Base


VERIFICATION_MIGRATION = "2026_11_02_verification_workflows"


def run_migrations(database_engine: Engine) -> None:
    """Apply small, idempotent SQLite schema migrations for existing databases."""
    with database_engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                "version VARCHAR(100) PRIMARY KEY, applied_at DATETIME "
                "DEFAULT CURRENT_TIMESTAMP NOT NULL)"
            )
        )
        applied = connection.scalar(
            text("SELECT version FROM schema_migrations WHERE version = :version"),
            {"version": VERIFICATION_MIGRATION},
        )
        if applied:
            return

        for table_name in (
            "email_verification_codes",
            "alumni_verification_requests",
        ):
            Base.metadata.tables[table_name].create(bind=connection, checkfirst=True)
        connection.execute(
            text("INSERT INTO schema_migrations (version) VALUES (:version)"),
            {"version": VERIFICATION_MIGRATION},
        )
