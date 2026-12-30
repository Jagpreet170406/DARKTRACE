
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import IntegrityError

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.core.macb_migration import (
    MIGRATION_VERSION,
    migrate_macb_evidence_link,
)


@pytest.fixture
def legacy_engine():
    engine = create_engine("sqlite://")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
        finally:
            cursor.close()

    with engine.begin() as connection:
        connection.execute(
            text("""
                CREATE TABLE evidence (
                    id INTEGER PRIMARY KEY
                )
            """)
        )

        connection.execute(
            text("""
                CREATE TABLE macb_imports (
                    id INTEGER PRIMARY KEY,
                    source_filename VARCHAR(255) NOT NULL
                )
            """)
        )

        connection.execute(
            text("""
                INSERT INTO macb_imports (id, source_filename)
                VALUES (1, 'legacy_autopsy.csv')
            """)
        )

    try:
        yield engine
    finally:
        engine.dispose()


def test_migration_preserves_legacy_imports(legacy_engine):
    migrate_macb_evidence_link(legacy_engine)

    with legacy_engine.connect() as connection:
        result = connection.execute(
            text("""
                SELECT id, source_filename, evidence_id
                FROM macb_imports
                WHERE id = 1
            """)
        ).one()

    assert result.id == 1
    assert result.source_filename == "legacy_autopsy.csv"
    assert result.evidence_id is None


def test_migration_adds_nullable_evidence_foreign_key(legacy_engine):
    migrate_macb_evidence_link(legacy_engine)

    inspector = inspect(legacy_engine)

    columns = {
        column["name"]: column
        for column in inspector.get_columns("macb_imports")
    }

    assert "evidence_id" in columns
    assert columns["evidence_id"]["nullable"] is True

    foreign_keys = inspector.get_foreign_keys("macb_imports")

    assert any(
        foreign_key["constrained_columns"] == ["evidence_id"]
        and foreign_key["referred_table"] == "evidence"
        and foreign_key["referred_columns"] == ["id"]
        for foreign_key in foreign_keys
    )


def test_migration_creates_evidence_id_index(legacy_engine):
    migrate_macb_evidence_link(legacy_engine)

    indexes = inspect(legacy_engine).get_indexes("macb_imports")

    assert any(
        index["name"] == "ix_macb_imports_evidence_id"
        and index["column_names"] == ["evidence_id"]
        for index in indexes
    )


def test_migration_records_version(legacy_engine):
    migrate_macb_evidence_link(legacy_engine)

    with legacy_engine.connect() as connection:
        version = connection.execute(
            text("""
                SELECT version
                FROM darktrace_schema_migrations
                WHERE version = :version
            """),
            {"version": MIGRATION_VERSION},
        ).scalar_one()

    assert version == 3


def test_migration_is_idempotent(legacy_engine):
    migrate_macb_evidence_link(legacy_engine)
    migrate_macb_evidence_link(legacy_engine)

    inspector = inspect(legacy_engine)

    evidence_columns = [
        column["name"]
        for column in inspector.get_columns("macb_imports")
    ]

    indexes = inspect(legacy_engine).get_indexes("macb_imports")

    with legacy_engine.connect() as connection:
        versions = connection.execute(
            text("""
                SELECT COUNT(*)
                FROM darktrace_schema_migrations
                WHERE version = :version
            """),
            {"version": MIGRATION_VERSION},
        ).scalar_one()

        imports = connection.execute(
            text("SELECT COUNT(*) FROM macb_imports")
        ).scalar_one()

    assert evidence_columns.count("evidence_id") == 1
    assert sum(
        index["name"] == "ix_macb_imports_evidence_id"
        for index in indexes
    ) == 1
    assert versions == 1
    assert imports == 1


def test_invalid_evidence_id_is_rejected(legacy_engine):
    migrate_macb_evidence_link(legacy_engine)

    with legacy_engine.connect() as connection:
        assert connection.exec_driver_sql(
            "PRAGMA foreign_keys"
        ).scalar_one() == 1

    with pytest.raises(IntegrityError):
        with legacy_engine.begin() as connection:
            connection.execute(
                text("""
                    INSERT INTO macb_imports (
                        id, source_filename, evidence_id
                    )
                    VALUES (
                        2, 'invalid_autopsy.csv', 999999
                    )
                """)
            )


def test_valid_evidence_id_is_accepted(legacy_engine):
    migrate_macb_evidence_link(legacy_engine)

    with legacy_engine.begin() as connection:
        connection.execute(
            text("INSERT INTO evidence (id) VALUES (10)")
        )

        connection.execute(
            text("""
                INSERT INTO macb_imports (
                    id, source_filename, evidence_id
                )
                VALUES (2, 'valid_autopsy.csv', 10)
            """)
        )

    with legacy_engine.connect() as connection:
        evidence_id = connection.execute(
            text("""
                SELECT evidence_id
                FROM macb_imports
                WHERE id = 2
            """)
        ).scalar_one()

    assert evidence_id == 10


def test_migration_fails_if_macb_table_is_missing():
    engine = create_engine("sqlite://")

    try:
        with pytest.raises(
            RuntimeError,
            match="macb_imports table does not exist",
        ):
            migrate_macb_evidence_link(engine)
    finally:
        engine.dispose()

def test_migration_fails_if_evidence_table_is_missing():
    engine = create_engine("sqlite://")

    try:
        with engine.begin() as connection:
            connection.execute(
                text("""
                    CREATE TABLE macb_imports (
                        id INTEGER PRIMARY KEY,
                        source_filename VARCHAR(255) NOT NULL
                    )
                """)
            )

        with pytest.raises(
            RuntimeError,
            match="evidence table does not exist",
        ):
            migrate_macb_evidence_link(engine)
    finally:
        engine.dispose()
