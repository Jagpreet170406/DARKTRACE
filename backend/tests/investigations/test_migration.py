
import pytest
from sqlalchemy import create_engine, inspect, text

from app.core.investigation_migration import (
    MIGRATION_VERSION,
    migrate_investigation_index_status,
)


@pytest.fixture
def legacy_engine():
    engine = create_engine("sqlite://")

    with engine.begin() as connection:
        connection.execute(
            text("""
                CREATE TABLE investigations (
                    id VARCHAR(36) PRIMARY KEY
                )
            """)
        )

        connection.execute(
            text("""
                CREATE TABLE evidence (
                    id INTEGER PRIMARY KEY
                )
            """)
        )

        connection.execute(
            text("""
                CREATE TABLE investigation_evidence (
                    id INTEGER PRIMARY KEY,
                    investigation_id VARCHAR(36) NOT NULL,
                    evidence_id INTEGER NOT NULL,
                    assigned_at DATETIME NOT NULL,
                    UNIQUE (evidence_id),
                    FOREIGN KEY (investigation_id)
                        REFERENCES investigations(id),
                    FOREIGN KEY (evidence_id)
                        REFERENCES evidence(id)
                )
            """)
        )

        connection.execute(
            text("""
                INSERT INTO investigations (id)
                VALUES ('legacy-investigation')
            """)
        )

        connection.execute(
            text("""
                INSERT INTO evidence (id)
                VALUES (10)
            """)
        )

        connection.execute(
            text("""
                INSERT INTO investigation_evidence (
                    id,
                    investigation_id,
                    evidence_id,
                    assigned_at
                )
                VALUES (
                    1,
                    'legacy-investigation',
                    10,
                    '2026-01-01 10:00:00'
                )
            """)
        )

    try:
        yield engine
    finally:
        engine.dispose()


def test_migration_adds_all_indexing_columns(legacy_engine):
    migrate_investigation_index_status(legacy_engine)

    columns = {
        column["name"]: column
        for column in inspect(legacy_engine).get_columns(
            "investigation_evidence"
        )
    }

    assert {
        "index_status",
        "indexed_at",
        "index_error",
        "document_count",
    }.issubset(columns)

    assert columns["index_status"]["nullable"] is False
    assert columns["indexed_at"]["nullable"] is True
    assert columns["index_error"]["nullable"] is True
    assert columns["document_count"]["nullable"] is False


def test_migration_preserves_existing_assignments(legacy_engine):
    migrate_investigation_index_status(legacy_engine)

    with legacy_engine.connect() as connection:
        row = connection.execute(
            text("""
                SELECT
                    id,
                    investigation_id,
                    evidence_id,
                    assigned_at,
                    index_status,
                    indexed_at,
                    index_error,
                    document_count
                FROM investigation_evidence
                WHERE id = 1
            """)
        ).mappings().one()

    assert row["id"] == 1
    assert row["investigation_id"] == "legacy-investigation"
    assert row["evidence_id"] == 10
    assert row["assigned_at"] == "2026-01-01 10:00:00"
    assert row["index_status"] == "assigned_not_indexed"
    assert row["indexed_at"] is None
    assert row["index_error"] is None
    assert row["document_count"] == 0


def test_migration_records_version(legacy_engine):
    migrate_investigation_index_status(legacy_engine)

    with legacy_engine.connect() as connection:
        version = connection.execute(
            text("""
                SELECT version
                FROM darktrace_schema_migrations
                WHERE version = :version
            """),
            {"version": MIGRATION_VERSION},
        ).scalar_one()

    assert version == 2


def test_migration_is_idempotent(legacy_engine):
    migrate_investigation_index_status(legacy_engine)
    migrate_investigation_index_status(legacy_engine)

    columns = [
        column["name"]
        for column in inspect(legacy_engine).get_columns(
            "investigation_evidence"
        )
    ]

    with legacy_engine.connect() as connection:
        versions = connection.execute(
            text("""
                SELECT COUNT(*)
                FROM darktrace_schema_migrations
                WHERE version = :version
            """),
            {"version": MIGRATION_VERSION},
        ).scalar_one()

        assignments = connection.execute(
            text("SELECT COUNT(*) FROM investigation_evidence")
        ).scalar_one()

    assert columns.count("index_status") == 1
    assert columns.count("indexed_at") == 1
    assert columns.count("index_error") == 1
    assert columns.count("document_count") == 1
    assert versions == 1
    assert assignments == 1


def test_migration_handles_empty_assignment_table(tmp_path):
    database_path = tmp_path / "empty_investigation.db"
    engine = create_engine(f"sqlite:///{database_path}")

    try:
        with engine.begin() as connection:
            connection.execute(
                text("""
                    CREATE TABLE investigation_evidence (
                        id INTEGER PRIMARY KEY,
                        investigation_id VARCHAR(36) NOT NULL,
                        evidence_id INTEGER NOT NULL,
                        assigned_at DATETIME NOT NULL
                    )
                """)
            )

        migrate_investigation_index_status(engine)

        with engine.connect() as connection:
            count = connection.execute(
                text("SELECT COUNT(*) FROM investigation_evidence")
            ).scalar_one()

            version = connection.execute(
                text("""
                    SELECT version
                    FROM darktrace_schema_migrations
                    WHERE version = :version
                """),
                {"version": MIGRATION_VERSION},
            ).scalar_one()

        assert count == 0
        assert version == 2

    finally:
        engine.dispose()


def test_migration_fails_if_assignment_table_is_missing():
    engine = create_engine("sqlite://")

    try:
        with pytest.raises(
            RuntimeError,
            match="investigation_evidence table does not exist",
        ):
            migrate_investigation_index_status(engine)
    finally:
        engine.dispose()


def test_migration_rejects_unsupported_database():
    engine = create_engine("sqlite://")

    try:
        engine.dialect.name = "postgresql"

        with pytest.raises(
            RuntimeError,
            match="supports SQLite only",
        ):
            migrate_investigation_index_status(engine)
    finally:
        engine.dispose()



