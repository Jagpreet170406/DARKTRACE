from sqlalchemy.orm import Session

from app.models.artifact import Artifact


def create_artifact(db: Session, evidence_id: int, artifact_data: dict) -> Artifact:
    artifact = Artifact(
        evidence_id=evidence_id,
        md5=artifact_data["md5"],
        sha1=artifact_data["sha1"],
        file_path=artifact_data["file_path"],
        source_row_number=artifact_data["source_row_number"],
    )

    db.add(artifact)
    return artifact


def get_artifact(db: Session, artifact_id: int):
    return (
        db.query(Artifact)
        .filter(Artifact.id == artifact_id)
        .first()
    )


def get_artifacts_by_evidence(db: Session, evidence_id: int):
    return (
        db.query(Artifact)
        .filter(Artifact.evidence_id == evidence_id)
        .order_by(Artifact.source_row_number.asc())
        .all()
    )

def get_artifacts_paginated(
    db: Session,
    evidence_id: int,
    limit: int = 50,
    offset: int = 0,
):
    return (
        db.query(Artifact)
        .filter(Artifact.evidence_id == evidence_id)
        .order_by(Artifact.source_row_number.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )