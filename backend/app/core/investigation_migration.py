import logging

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine


logger = logging.getLogger(__name__)

MIGRATION_VERSION = 2

COLUMNS = {
    "index_status": (
        "VARCHAR(30) NOT NULL "
        "DEFAULT 'assigned_not_indexed'"
    ),
    "indexed_at": "DATETIME",
    "index_error": "VARCHAR(500)",
    "document_count": "INTEGER NOT NULL DEFAULT 0",
}


def migrate_investigation_index_status(engine: Engine) -> None:
    if engine.dialect.name != "sqlite":
        raise RuntimeError(
            "Investigation migration currently supports SQLite only."
        )

    with engine.begin() as connection:
        connection.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS darktrace_schema_migrations (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )

    inspector = inspect(engine)

    if not inspector.has_table("investigation_evidence"):
        raise RuntimeError(
            "Cannot migrate investigation status: "
            "investigation_evidence table does not exist."
        )

    existing = {
        column["name"]
        for column in inspector.get_columns("investigation_evidence")
    }

    with engine.begin() as connection:
        for name, column_type in COLUMNS.items():
            if name not in existing:
                logger.info(
                    "Adding investigation_evidence.%s",
                    name,
                )
                connection.exec_driver_sql(
                    f"ALTER TABLE investigation_evidence "
                    f"ADD COLUMN {name} {column_type}"
                )

        connection.execute(
            text(
                """
                INSERT OR IGNORE INTO darktrace_schema_migrations (version)
                VALUES (:version)
                """
            ),
            {"version": MIGRATION_VERSION},
        )

    logger.info(
        "Investigation migration version %s completed.",
        MIGRATION_VERSION,
    )
