import logging

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine


logger = logging.getLogger(__name__)

MIGRATION_VERSION = 3


def migrate_macb_evidence_link(engine: Engine) -> None:
    """
    Add an optional Evidence foreign-key column to existing MACB imports.

    Existing imports remain valid and unlinked. New imports will receive
    an evidence_id through the updated importer.
    """

    if engine.dialect.name != "sqlite":
        raise RuntimeError(
            "MACB evidence migration currently supports SQLite only."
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

    if not inspector.has_table("macb_imports"):
        raise RuntimeError(
            "Cannot migrate MACB evidence linkage: "
            "macb_imports table does not exist."
        )

    if not inspector.has_table("evidence"):
        raise RuntimeError(
            "Cannot migrate MACB evidence linkage: "
            "evidence table does not exist."
        )
    existing_columns = {
        column["name"]
        for column in inspector.get_columns("macb_imports")
    }

    with engine.begin() as connection:
        if "evidence_id" not in existing_columns:
            logger.info(
                "Adding macb_imports.evidence_id column"
            )

            connection.exec_driver_sql(
                "ALTER TABLE macb_imports "
                "ADD COLUMN evidence_id INTEGER "
                "REFERENCES evidence(id)"
            )

        connection.exec_driver_sql(
            """
            CREATE INDEX IF NOT EXISTS
            ix_macb_imports_evidence_id
            ON macb_imports (evidence_id)
            """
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
        "MACB evidence migration version %s completed.",
        MIGRATION_VERSION,
    )