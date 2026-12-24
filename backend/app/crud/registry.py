
import json
from dataclasses import asdict, is_dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.models.evidence import Evidence
from app.models.registry_artifact import RegistryArtifact


ALLOWED_ARTIFACT_FIELDS = {
    "source_tool",
    "artifact_type",
    "source_file",
    "source_row_number",
    "hive_type",
    "source",
    "key_path",
    "value_name",
    "value_type",
    "value_data",
    "folder_path",
    "folder_name",
    "timestamp_raw",
    "timestamp",
    "description",
    "category",
    "raw_data",
}


def _serialize_artifact(artifact):
    """Convert a normalized Registry record into a database-safe dictionary."""

    if is_dataclass(artifact) and not isinstance(artifact, type):
        artifact = asdict(artifact)

    if not isinstance(artifact, dict):
        raise ValueError("Registry artifact must be a dictionary or dataclass")

    data = {
        key: value
        for key, value in artifact.items()
        if key in ALLOWED_ARTIFACT_FIELDS
    }

    if not data.get("source_tool"):
        raise ValueError("source_tool is required")

    if not data.get("artifact_type"):
        raise ValueError("artifact_type is required")

    if not data.get("source_file"):
        raise ValueError("source_file is required")

    row_number = data.get("source_row_number")

    if (
        isinstance(row_number, bool)
        or not isinstance(row_number, int)
        or row_number < 1
    ):
        raise ValueError("source_row_number must be a positive integer")

    timestamp = data.get("timestamp")

    if timestamp is not None and not isinstance(timestamp, datetime):
        raise ValueError("timestamp must be a datetime or None")

    raw_data = data.get("raw_data")

    if raw_data is not None:
        data["raw_data"] = json.dumps(
            raw_data,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )

    return data


def create_registry_artifacts(
    db: Session,
    evidence_id: int,
    artifacts_data: list,
):
    """Create Registry artifacts atomically for an existing evidence record."""

    if (
        isinstance(evidence_id, bool)
        or not isinstance(evidence_id, int)
        or evidence_id < 1
    ):
        raise ValueError("evidence_id must be a positive integer")

    if not isinstance(artifacts_data, list) or not artifacts_data:
        raise ValueError("At least one Registry artifact is required")

    try:
        evidence = (
            db.query(Evidence)
            .filter(Evidence.id == evidence_id)
            .first()
        )

        if evidence is None:
            raise ValueError("Evidence record not found")

        db_artifacts = []

        for artifact in artifacts_data:
            artifact_data = _serialize_artifact(artifact)

            db_artifact = RegistryArtifact(
                evidence_id=evidence_id,
                **artifact_data,
            )

            db_artifacts.append(db_artifact)

        db.add_all(db_artifacts)
        db.commit()

        for artifact in db_artifacts:
            db.refresh(artifact)

        return db_artifacts

    except Exception:
        db.rollback()
        raise


def get_registry_artifacts(
    db: Session,
    evidence_id: int,
):
    """Retrieve Registry artifacts belonging to one evidence record."""

    return (
        db.query(RegistryArtifact)
        .filter(RegistryArtifact.evidence_id == evidence_id)
        .order_by(RegistryArtifact.source_row_number.asc())
        .all()
    )


def get_registry_artifact(
    db: Session,
    artifact_id: int,
    evidence_id: int,
):
    """Retrieve one Registry artifact within its evidence boundary."""

    return (
        db.query(RegistryArtifact)
        .filter(
            RegistryArtifact.id == artifact_id,
            RegistryArtifact.evidence_id == evidence_id,
        )
        .first()
    )
