
from pathlib import Path
from types import SimpleNamespace

import pytest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.models.evidence import Evidence
from app.models.registry_artifact import RegistryArtifact
from app.services.registry import orchestrator


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=engine)

    testing_session = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
    )

    db = testing_session()

    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def evidence_environment(tmp_path, monkeypatch, db_session):
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()

    processing_root = tmp_path / "processing"
    processing_root.mkdir()

    hive = evidence_root / "NTUSER.DAT"
    hive.write_bytes(b"mock registry hive")

    monkeypatch.setattr(
        orchestrator,
        "EVIDENCE_ROOT",
        evidence_root,
    )
    monkeypatch.setattr(
        orchestrator,
        "RUNNER_DATA_ROOT",
        processing_root,
    )

    evidence = Evidence(
        evidence_name="Registry Test Evidence",
        source_tool="RECmd",
        file_name="NTUSER.DAT",
        file_path=str(hive),
        file_hash="test-hash",
        evidence_type="Registry Hive",
    )

    db_session.add(evidence)
    db_session.commit()
    db_session.refresh(evidence)

    return SimpleNamespace(
        root=evidence_root,
        processing=processing_root,
        hive=hive,
        evidence=evidence,
    )


def make_normalized_artifact(
    source_tool="RECmd",
    artifact_type="registry_artifact",
    source_file="NTUSER.DAT",
    source_row_number=1,
):
    return {
        "source_tool": source_tool,
        "artifact_type": artifact_type,
        "source_file": source_file,
        "source_row_number": source_row_number,
        "hive_type": "NTUSER.DAT",
        "key_path": r"Software\Test",
        "value_name": "Example",
        "value_type": "REG_SZ",
        "value_data": "Test Value",
    }


class FakeRegistryRunner:
    def __init__(self):
        self.recmd_calls = []
        self.sbecmd_calls = []

    def run_recmd(
        self,
        hive_directory,
        output_directory,
        batch_file,
        timeout_seconds,
    ):
        self.recmd_calls.append({
            "hive_directory": hive_directory,
            "output_directory": output_directory,
            "batch_file": batch_file,
            "timeout_seconds": timeout_seconds,
        })

        (output_directory / "recmd.csv").write_text(
            "mock",
            encoding="utf-8",
        )

    def run_sbecmd(
        self,
        hive_directory,
        output_directory,
        timeout_seconds,
    ):
        self.sbecmd_calls.append({
            "hive_directory": hive_directory,
            "output_directory": output_directory,
            "timeout_seconds": timeout_seconds,
        })

        (output_directory / "sbecmd.csv").write_text(
            "mock",
            encoding="utf-8",
        )


def configure_mock_importers(monkeypatch):
    def fake_recmd_import(csv_path, allowed_directory):
        assert csv_path.is_relative_to(allowed_directory)

        return SimpleNamespace(
            records=[object()],
            rows_skipped=1,
        )

    def fake_sbecmd_import(csv_path, allowed_directory):
        assert csv_path.is_relative_to(allowed_directory)

        return SimpleNamespace(
            records=[object()],
            rows_skipped=2,
        )

    monkeypatch.setattr(
        orchestrator,
        "import_recmd_csv",
        fake_recmd_import,
    )
    monkeypatch.setattr(
        orchestrator,
        "import_sbecmd_csv",
        fake_sbecmd_import,
    )

    monkeypatch.setattr(
        orchestrator,
        "normalize_registry_records",
        lambda records: [
            make_normalized_artifact(
                source_tool="RECmd",
                artifact_type="registry_artifact",
                source_row_number=1,
            ),
            make_normalized_artifact(
                source_tool="SBECmd",
                artifact_type="shellbag",
                source_row_number=2,
            ),
        ],
    )


def test_run_registry_analysis_executes_both_tools_and_persists(
    db_session,
    evidence_environment,
    monkeypatch,
):
    configure_mock_importers(monkeypatch)
    runner = FakeRegistryRunner()

    result = orchestrator.run_registry_analysis(
        db=db_session,
        evidence_id=evidence_environment.evidence.id,
        runner=runner,
    )

    assert result.evidence_id == evidence_environment.evidence.id
    assert result.source_tools == ("RECmd", "SBECmd")
    assert result.imported_artifacts == 2
    assert result.rows_skipped == 3

    assert len(runner.recmd_calls) == 1
    assert len(runner.sbecmd_calls) == 1

    assert runner.recmd_calls[0]["batch_file"] == "DFIRBatch.reb"

    staged_input = runner.recmd_calls[0]["hive_directory"]

    assert staged_input != evidence_environment.root
    assert (staged_input / "NTUSER.DAT").read_bytes() == (
        b"mock registry hive"
    )

    artifacts = (
        db_session.query(RegistryArtifact)
        .filter(
            RegistryArtifact.evidence_id
            == evidence_environment.evidence.id
        )
        .all()
    )

    assert len(artifacts) == 2
    assert {item.source_tool for item in artifacts} == {
        "RECmd",
        "SBECmd",
    }


def test_run_registry_analysis_supports_recmd_only(
    db_session,
    evidence_environment,
    monkeypatch,
):
    configure_mock_importers(monkeypatch)
    runner = FakeRegistryRunner()

    result = orchestrator.run_registry_analysis(
        db=db_session,
        evidence_id=evidence_environment.evidence.id,
        run_recmd=True,
        run_sbecmd=False,
        runner=runner,
    )

    assert result.source_tools == ("RECmd",)
    assert len(runner.recmd_calls) == 1
    assert runner.sbecmd_calls == []


def test_run_registry_analysis_rejects_unknown_batch(
    db_session,
    evidence_environment,
):
    runner = FakeRegistryRunner()

    with pytest.raises(
        orchestrator.RegistryOrchestrationError,
        match="batch",
    ):
        orchestrator.run_registry_analysis(
            db=db_session,
            evidence_id=evidence_environment.evidence.id,
            batch_file="../outside.reb",
            runner=runner,
        )

    assert runner.recmd_calls == []
    assert runner.sbecmd_calls == []


def test_run_registry_analysis_rejects_disabled_tools(
    db_session,
    evidence_environment,
):
    with pytest.raises(
        orchestrator.RegistryOrchestrationError,
        match="At least one",
    ):
        orchestrator.run_registry_analysis(
            db=db_session,
            evidence_id=evidence_environment.evidence.id,
            run_recmd=False,
            run_sbecmd=False,
        )


def test_run_registry_analysis_rejects_missing_evidence(
    db_session,
    evidence_environment,
):
    with pytest.raises(
        orchestrator.RegistryOrchestrationError,
        match="Evidence record not found",
    ):
        orchestrator.run_registry_analysis(
            db=db_session,
            evidence_id=99999,
        )


def test_run_registry_analysis_rejects_path_outside_evidence_root(
    db_session,
    evidence_environment,
):
    outside_file = (
        evidence_environment.root.parent / "outside-hive.dat"
    )
    outside_file.write_bytes(b"outside evidence")

    evidence_environment.evidence.file_path = str(outside_file)
    db_session.commit()

    runner = FakeRegistryRunner()

    with pytest.raises(
        orchestrator.RegistryOrchestrationError,
        match="inside the configured evidence directory",
    ):
        orchestrator.run_registry_analysis(
            db=db_session,
            evidence_id=evidence_environment.evidence.id,
            runner=runner,
        )

    assert runner.recmd_calls == []
    assert runner.sbecmd_calls == []


def test_run_registry_analysis_rejects_invalid_evidence_id(
    db_session,
):
    with pytest.raises(
        orchestrator.RegistryOrchestrationError,
        match="positive",
    ):
        orchestrator.run_registry_analysis(
            db=db_session,
            evidence_id=0,
        )

    with pytest.raises(
        orchestrator.RegistryOrchestrationError,
        match="integer",
    ):
        orchestrator.run_registry_analysis(
            db=db_session,
            evidence_id=True,
        )


def test_run_registry_analysis_rolls_back_when_runner_fails(
    db_session,
    evidence_environment,
    monkeypatch,
):
    runner = FakeRegistryRunner()

    def fail_recmd(**kwargs):
        raise RuntimeError("Mock RECmd failure")

    monkeypatch.setattr(runner, "run_recmd", fail_recmd)

    rollback_calls = []
    original_rollback = db_session.rollback

    def tracked_rollback():
        rollback_calls.append(True)
        original_rollback()

    monkeypatch.setattr(
        db_session,
        "rollback",
        tracked_rollback,
    )

    with pytest.raises(
        orchestrator.RegistryOrchestrationError,
        match="internal processing error",
    ) as exc_info:
        orchestrator.run_registry_analysis(
            db=db_session,
            evidence_id=evidence_environment.evidence.id,
            run_recmd=True,
            run_sbecmd=False,
            runner=runner,
        )

    # Internal exception details must not leak into the public error.
    assert "Mock RECmd failure" not in str(exc_info.value)

    # The original exception must remain available for debugging.
    assert isinstance(exc_info.value.__cause__, RuntimeError)
    assert str(exc_info.value.__cause__) == "Mock RECmd failure"

    # Database transaction must be rolled back.
    assert rollback_calls


def test_run_registry_analysis_accepts_directory_evidence(
    db_session,
    evidence_environment,
    monkeypatch,
):
    hive_directory = evidence_environment.root / "extracted"
    hive_directory.mkdir()

    (hive_directory / "NTUSER.DAT").write_bytes(b"user hive")
    (hive_directory / "SYSTEM").write_bytes(b"system hive")

    evidence_environment.evidence.file_path = str(hive_directory)
    db_session.commit()

    configure_mock_importers(monkeypatch)
    runner = FakeRegistryRunner()

    orchestrator.run_registry_analysis(
        db=db_session,
        evidence_id=evidence_environment.evidence.id,
        runner=runner,
    )

    staged_input = runner.recmd_calls[0]["hive_directory"]

    assert (staged_input / "NTUSER.DAT").read_bytes() == b"user hive"
    assert (staged_input / "SYSTEM").read_bytes() == b"system hive"


def test_run_registry_analysis_rejects_symlinked_evidence_input(
    db_session,
    evidence_environment,
    tmp_path,
):
    outside_file = tmp_path / "outside.dat"
    outside_file.write_bytes(b"outside")

    link = evidence_environment.root / "linked-hive.dat"

    try:
        link.symlink_to(outside_file)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is not permitted on this system")

    evidence_environment.evidence.file_path = str(link)
    db_session.commit()

    with pytest.raises(
        orchestrator.RegistryOrchestrationError,
        match="inside the configured evidence directory",
    ):
        orchestrator.run_registry_analysis(
            db=db_session,
            evidence_id=evidence_environment.evidence.id,
        )


def test_run_registry_analysis_rejects_oversized_single_file(
    db_session,
    evidence_environment,
    monkeypatch,
):
    monkeypatch.setattr(
        orchestrator,
        "MAX_EVIDENCE_SIZE_BYTES",
        10,
    )

    runner = FakeRegistryRunner()

    with pytest.raises(
        orchestrator.RegistryOrchestrationError,
        match="maximum staging size",
    ):
        orchestrator.run_registry_analysis(
            db=db_session,
            evidence_id=evidence_environment.evidence.id,
            runner=runner,
        )

    assert runner.recmd_calls == []
    assert runner.sbecmd_calls == []


def test_run_registry_analysis_rejects_directory_file_count_limit(
    db_session,
    evidence_environment,
    monkeypatch,
):
    monkeypatch.setattr(
        orchestrator,
        "MAX_EVIDENCE_FILES",
        1,
    )

    hive_directory = evidence_environment.root / "too-many-files"
    hive_directory.mkdir()
    (hive_directory / "one.dat").write_bytes(b"one")
    (hive_directory / "two.dat").write_bytes(b"two")

    evidence_environment.evidence.file_path = str(hive_directory)
    db_session.commit()

    runner = FakeRegistryRunner()

    with pytest.raises(
        orchestrator.RegistryOrchestrationError,
        match="maximum staging file count",
    ):
        orchestrator.run_registry_analysis(
            db=db_session,
            evidence_id=evidence_environment.evidence.id,
            runner=runner,
        )

    assert runner.recmd_calls == []
    assert runner.sbecmd_calls == []


def test_run_registry_analysis_rejects_directory_size_limit(
    db_session,
    evidence_environment,
    monkeypatch,
):
    monkeypatch.setattr(
        orchestrator,
        "MAX_EVIDENCE_SIZE_BYTES",
        3,
    )

    hive_directory = evidence_environment.root / "too-large"
    hive_directory.mkdir()
    (hive_directory / "one.dat").write_bytes(b"12")
    (hive_directory / "two.dat").write_bytes(b"34")

    evidence_environment.evidence.file_path = str(hive_directory)
    db_session.commit()

    runner = FakeRegistryRunner()

    with pytest.raises(
        orchestrator.RegistryOrchestrationError,
        match="maximum staging size",
    ):
        orchestrator.run_registry_analysis(
            db=db_session,
            evidence_id=evidence_environment.evidence.id,
            runner=runner,
        )

    assert runner.recmd_calls == []
    assert runner.sbecmd_calls == []



