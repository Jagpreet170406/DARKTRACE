
import json
import logging

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from app.services.ftk.triage import classify_file


logger = logging.getLogger(__name__)

MIGRATION_VERSION = 1
BATCH_SIZE = 5000

TRIAGE_COLUMNS = {
    "filename": "VARCHAR(1024)",
    "extension": "VARCHAR(255)",
    "extension_status": "VARCHAR(32)",
    "category": "VARCHAR(100)",
    "alternative_categories": "TEXT",
    "recommendation": "VARCHAR(32)",
    "recommendation_reason": "TEXT",
}

TRIAGE_INDEXES = {
    "ix_artifacts_evidence_category": (
        "CREATE INDEX IF NOT EXISTS "
        "ix_artifacts_evidence_category "
        "ON artifacts (evidence_id, category)"
    ),
    "ix_artifacts_evidence_extension_status": (
        "CREATE INDEX IF NOT EXISTS "
        "ix_artifacts_evidence_extension_status "
        "ON artifacts (evidence_id, extension_status)"
    ),
    "ix_artifacts_evidence_recommendation": (
        "CREATE INDEX IF NOT EXISTS "
        "ix_artifacts_evidence_recommendation "
        "ON artifacts (evidence_id, recommendation)"
    ),
    "ix_artifacts_evidence_extension": (
        "CREATE INDEX IF NOT EXISTS "
        "ix_artifacts_evidence_extension "
        "ON artifacts (evidence_id, extension)"
    ),
}


def _ensure_migration_table(engine: Engine) -> None:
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


def _ensure_triage_columns(engine: Engine) -> None:
    inspector = inspect(engine)

    if not inspector.has_table("artifacts"):
        raise RuntimeError(
            "Cannot migrate triage metadata: artifacts table does not exist."
        )

    existing_columns = {
        column["name"]
        for column in inspector.get_columns("artifacts")
    }

    with engine.begin() as connection:
        for column_name, column_type in TRIAGE_COLUMNS.items():
            if column_name not in existing_columns:
                logger.info(
                    "Adding artifacts.%s column",
                    column_name,
                )

                connection.exec_driver_sql(
                    f"ALTER TABLE artifacts "
                    f"ADD COLUMN {column_name} {column_type}"
                )


def _backfill_triage_metadata(engine: Engine) -> None:
    processed_total = 0

    while True:
        with engine.begin() as connection:
            rows = connection.execute(
                text(
                    """
                    SELECT id, file_path
                    FROM artifacts
                    WHERE extension_status IS NULL
                    ORDER BY id
                    LIMIT :batch_size
                    """
                ),
                {"batch_size": BATCH_SIZE},
            ).mappings().all()

            if not rows:
                break

            updates = []

            for row in rows:
                classification = classify_file(row["file_path"])

                updates.append(
                    {
                        "id": row["id"],
                        "filename": classification["filename"],
                        "extension": classification["extension"],
                        "extension_status": classification[
                            "extension_status"
                        ],
                        "category": classification["category"],
                        "alternative_categories": json.dumps(
                            classification["alternative_categories"]
                        ),
                        "recommendation": classification[
                            "recommendation"
                        ],
                        "recommendation_reason": classification[
                            "recommendation_reason"
                        ],
                    }
                )

            connection.execute(
                text(
                    """
                    UPDATE artifacts
                    SET
                        filename = :filename,
                        extension = :extension,
                        extension_status = :extension_status,
                        category = :category,
                        alternative_categories = :alternative_categories,
                        recommendation = :recommendation,
                        recommendation_reason = :recommendation_reason
                    WHERE id = :id
                    """
                ),
                updates,
            )

            processed_total += len(updates)

        logger.info(
            "FTK triage migration: processed %s artifacts",
            processed_total,
        )

    logger.info(
        "FTK triage backfill complete. Total processed: %s",
        processed_total,
    )


def _ensure_triage_indexes(engine: Engine) -> None:
    with engine.begin() as connection:
        for index_sql in TRIAGE_INDEXES.values():
            connection.exec_driver_sql(index_sql)


def _record_migration(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                """
                INSERT OR IGNORE INTO darktrace_schema_migrations (version)
                VALUES (:version)
                """
            ),
            {"version": MIGRATION_VERSION},
        )


def migrate_artifact_triage_metadata(engine: Engine) -> None:
    """
    Add and populate cached FTK triage metadata.

    Safe to rerun:
    - Existing columns are not added again.
    - Only artifacts without cached classifications are processed.
    - Indexes are created only when missing.
    - Migration version is recorded once.
    """

    if engine.dialect.name != "sqlite":
        raise RuntimeError(
            "The FTK triage migration currently supports SQLite only."
        )

    _ensure_migration_table(engine)
    _ensure_triage_columns(engine)
    _backfill_triage_metadata(engine)
    _ensure_triage_indexes(engine)
    _record_migration(engine)

    logger.info(
        "FTK triage migration version %s completed.",
        MIGRATION_VERSION,
    )
