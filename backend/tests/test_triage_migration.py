
import json

from sqlalchemy import create_engine, inspect, text

from app.core.triage_migration import migrate_artifact_triage_metadata
from app.services.ftk.triage import classify_file


def create_legacy_database(engine):
    """Create an older artifacts table without cached triage columns."""

    with engine.begin() as connection:
        connection.execute(
            text(
                """
                CREATE TABLE artifacts (
                    id INTEGER PRIMARY KEY,
                    evidence_id INTEGER NOT NULL,
                    md5 VARCHAR(32) NOT NULL,
                    sha1 VARCHAR(40) NOT NULL,
                    file_path TEXT NOT NULL,
                    source_row_number INTEGER NOT NULL,
                    imported_at DATETIME NOT NULL
                )
                """
            )
        )

        connection.execute(
            text(
                """
                INSERT INTO artifacts (
                    id,
                    evidence_id,
                    md5,
                    sha1,
                    file_path,
                    source_row_number,
                    imported_at
                )
                VALUES
                    (
                        1, 10,
                        'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',
                        'bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb',
                        'C:\\\\Users\\\\Informant\\\\Downloads\\\\malware.exe',
                        1,
                        '2026-01-01 10:00:00'
                    ),
                    (
                        2, 10,
                        'cccccccccccccccccccccccccccccccc',
                        'dddddddddddddddddddddddddddddddddddddddd',
                        'C:\\\\Users\\\\Informant\\\\Documents\\\\report.docx',
                        2,
                        '2026-01-01 10:01:00'
                    )
                """
            )
        )


def test_migration_adds_columns_and_backfills_existing_artifacts(tmp_path):
    database_path = tmp_path / "legacy.db"
    engine = create_engine(f"sqlite:///{database_path}")

    try:
        create_legacy_database(engine)

        migrate_artifact_triage_metadata(engine)

        columns = {
            column["name"]
            for column in inspect(engine).get_columns("artifacts")
        }

        expected_columns = {
            "filename",
            "extension",
            "extension_status",
            "category",
            "alternative_categories",
            "recommendation",
            "recommendation_reason",
        }

        assert expected_columns.issubset(columns)

        with engine.connect() as connection:
            rows = connection.execute(
                text(
                    """
                    SELECT *
                    FROM artifacts
                    ORDER BY id
                    """
                )
            ).mappings().all()

        assert len(rows) == 2

        for row in rows:
            expected = classify_file(row["file_path"])

            assert row["filename"] == expected["filename"]
            assert row["extension"] == expected["extension"]
            assert row["extension_status"] == expected["extension_status"]
            assert row["category"] == expected["category"]
            assert json.loads(row["alternative_categories"]) == (
                expected["alternative_categories"]
            )
            assert row["recommendation"] == expected["recommendation"]
            assert row["recommendation_reason"] == (
                expected["recommendation_reason"]
            )

        # Original forensic values must remain unchanged.
        assert rows[0]["md5"] == "a" * 32
        assert rows[0]["sha1"] == "b" * 40
        assert rows[0]["source_row_number"] == 1

        assert rows[1]["md5"] == "c" * 32
        assert rows[1]["sha1"] == "d" * 40
        assert rows[1]["source_row_number"] == 2

    finally:
        engine.dispose()


def test_migration_can_run_again_without_changing_existing_data(tmp_path):
    database_path = tmp_path / "legacy_rerun.db"
    engine = create_engine(f"sqlite:///{database_path}")

    try:
        create_legacy_database(engine)

        migrate_artifact_triage_metadata(engine)

        with engine.connect() as connection:
            before = connection.execute(
                text(
                    """
                    SELECT *
                    FROM artifacts
                    ORDER BY id
                    """
                )
            ).mappings().all()

        migrate_artifact_triage_metadata(engine)

        with engine.connect() as connection:
            after = connection.execute(
                text(
                    """
                    SELECT *
                    FROM artifacts
                    ORDER BY id
                    """
                )
            ).mappings().all()

            migration_versions = connection.execute(
                text(
                    """
                    SELECT version
                    FROM darktrace_schema_migrations
                    """
                )
            ).scalars().all()

        assert [dict(row) for row in before] == [
            dict(row) for row in after
        ]

        assert migration_versions == [1]

    finally:
        engine.dispose()


def test_migration_handles_empty_legacy_artifacts_table(tmp_path):
    database_path = tmp_path / "empty_legacy.db"
    engine = create_engine(f"sqlite:///{database_path}")

    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    """
                    CREATE TABLE artifacts (
                        id INTEGER PRIMARY KEY,
                        evidence_id INTEGER NOT NULL,
                        md5 VARCHAR(32) NOT NULL,
                        sha1 VARCHAR(40) NOT NULL,
                        file_path TEXT NOT NULL,
                        source_row_number INTEGER NOT NULL,
                        imported_at DATETIME NOT NULL
                    )
                    """
                )
            )

        migrate_artifact_triage_metadata(engine)

        with engine.connect() as connection:
            count = connection.execute(
                text("SELECT COUNT(*) FROM artifacts")
            ).scalar_one()

            version = connection.execute(
                text(
                    """
                    SELECT version
                    FROM darktrace_schema_migrations
                    """
                )
            ).scalar_one()

        assert count == 0
        assert version == 1

    finally:
        engine.dispose()
