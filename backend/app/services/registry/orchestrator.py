"""Orchestration for Windows Registry evidence processing."""

from __future__ import annotations

import os
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import EVIDENCE_ROOT
from app.crud.registry import create_registry_artifacts
from app.models.evidence import Evidence
from app.services.registry.importer import import_recmd_csv
from app.services.registry.normalizer import normalize_registry_records
from app.services.registry.runner import (
    DATA_ROOT as RUNNER_DATA_ROOT,
    DEFAULT_TIMEOUT_SECONDS,
    RegistryToolRunner,
)
from app.services.registry.sbecmd_importer import import_sbecmd_csv


DEFAULT_RECMD_BATCH = "DFIRBatch.reb"

# Resource limits for evidence staging.
MAX_EVIDENCE_SIZE_BYTES = 2 * 1024 * 1024 * 1024
MAX_EVIDENCE_FILES = 20_000

ALLOWED_RECMD_BATCHES = frozenset({
    "AllRegExecutablesFoundOrRun.reb",
    "BasicSystemInfo.reb",
    "BatchExample.reb",
    "BatchExampleServices.reb",
    "BatchExampleSysCache.reb",
    "BatchExampleUserAssist.reb",
    "BatchExampleWildCard.reb",
    "BCDBootVolume.reb",
    "BinaryIncludeDemo.reb",
    "DFIRBatch.reb",
    "Kroll_Batch.reb",
    "RECmd_Batch_MC.reb",
    "RegistryASEPs.reb",
    "SoftwareASEPs.reb",
    "SoftwareClassesASEPs.reb",
    "SoftwareWoW6432ASEPs.reb",
    "SystemASEPs.reb",
    "UserActivity.reb",
    "UserClassesASEPs.reb",
    "InstalledSoftware.reb",
})


class RegistryOrchestrationError(RuntimeError):
    """Raised when Registry processing cannot safely complete."""


@dataclass(frozen=True)
class RegistryOrchestrationResult:
    evidence_id: int
    run_id: str
    source_tools: tuple[str, ...]
    imported_artifacts: int
    rows_skipped: int
    output_directory: str


def _resolve_evidence_input(file_path: str) -> Path:
    """Resolve evidence input and enforce the evidence storage boundary."""

    if not isinstance(file_path, str) or not file_path.strip():
        raise RegistryOrchestrationError(
            "Evidence file path is missing."
        )

    supplied_path = Path(file_path)

    if not supplied_path.is_absolute():
        supplied_path = EVIDENCE_ROOT / supplied_path

    try:
        evidence_root = EVIDENCE_ROOT.resolve(strict=True)
        resolved = supplied_path.resolve(strict=True)
        resolved.relative_to(evidence_root)
    except (OSError, ValueError, TypeError) as exc:
        raise RegistryOrchestrationError(
            "Evidence input must exist inside the configured evidence directory."
        ) from exc

    if supplied_path.is_symlink():
        raise RegistryOrchestrationError(
            "Symbolic-link evidence inputs are not permitted."
        )

    if not resolved.is_file() and not resolved.is_dir():
        raise RegistryOrchestrationError(
            "Evidence input must be a file or directory."
        )

    return resolved


def _inspect_evidence_directory(
    source: Path,
    evidence_root: Path,
) -> list[Path]:
    """Validate directory contents and enforce staging resource limits."""

    files: list[Path] = []
    total_size = 0

    try:
        for current, directories, filenames in os.walk(
            source,
            followlinks=False,
        ):
            current_path = Path(current)

            for name in list(directories):
                child = current_path / name

                if child.is_symlink():
                    raise RegistryOrchestrationError(
                        "Evidence directories containing symbolic links are not permitted."
                    )

                resolved_child = child.resolve(strict=True)
                resolved_child.relative_to(evidence_root)

                if not resolved_child.is_dir():
                    raise RegistryOrchestrationError(
                        "Evidence directory contains an invalid entry."
                    )

            for name in filenames:
                child = current_path / name

                if child.is_symlink():
                    raise RegistryOrchestrationError(
                        "Evidence files containing symbolic links are not permitted."
                    )

                resolved_child = child.resolve(strict=True)
                resolved_child.relative_to(evidence_root)

                if not resolved_child.is_file():
                    raise RegistryOrchestrationError(
                        "Evidence directory contains a non-regular file."
                    )

                file_size = resolved_child.stat().st_size

                if file_size < 0:
                    raise RegistryOrchestrationError(
                        "Evidence file has an invalid size."
                    )

                total_size += file_size

                if total_size > MAX_EVIDENCE_SIZE_BYTES:
                    raise RegistryOrchestrationError(
                        "Evidence exceeds the maximum staging size of 2 GiB."
                    )

                files.append(resolved_child)

                if len(files) > MAX_EVIDENCE_FILES:
                    raise RegistryOrchestrationError(
                        "Evidence exceeds the maximum staging file count of 20,000."
                    )

        return files

    except RegistryOrchestrationError:
        raise
    except (OSError, ValueError) as exc:
        raise RegistryOrchestrationError(
            "Unable to safely inspect the evidence directory."
        ) from exc


def _copy_evidence_directory(
    source: Path,
    destination: Path,
    evidence_root: Path,
) -> None:
    """Copy a validated directory without following symbolic links."""

    files = _inspect_evidence_directory(
        source=source,
        evidence_root=evidence_root,
    )

    try:
        destination.mkdir(parents=True, exist_ok=False)

        for source_file in files:
            relative_path = source_file.relative_to(source)
            target = destination / relative_path

            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_file, target)

    except RegistryOrchestrationError:
        raise
    except (OSError, ValueError) as exc:
        raise RegistryOrchestrationError(
            "Unable to safely stage the evidence directory."
        ) from exc


def _prepare_input_directory(
    evidence_path: Path,
    run_directory: Path,
) -> Path:
    """Stage all evidence into an isolated run-specific input directory."""

    input_directory = run_directory / "input"

    try:
        evidence_root = EVIDENCE_ROOT.resolve(strict=True)

        if evidence_path.is_file():
            file_size = evidence_path.stat().st_size

            if file_size > MAX_EVIDENCE_SIZE_BYTES:
                raise RegistryOrchestrationError(
                    "Evidence exceeds the maximum staging size of 2 GiB."
                )

            input_directory.mkdir(parents=True, exist_ok=False)

            destination = input_directory / evidence_path.name
            shutil.copy2(evidence_path, destination)

        elif evidence_path.is_dir():
            _copy_evidence_directory(
                source=evidence_path,
                destination=input_directory,
                evidence_root=evidence_root,
            )

        else:
            raise RegistryOrchestrationError(
                "Evidence input must be a file or directory."
            )

    except RegistryOrchestrationError:
        raise
    except (OSError, ValueError) as exc:
        raise RegistryOrchestrationError(
            "Unable to stage evidence for Registry analysis."
        ) from exc

    return input_directory


def _find_csv_files(directory: Path) -> list[Path]:
    """Find regular CSV files inside a tool-specific output directory."""

    try:
        resolved_root = directory.resolve(strict=True)
        csv_files = []

        for candidate in directory.rglob("*"):
            if candidate.is_symlink():
                continue

            if not candidate.is_file():
                continue

            if candidate.suffix.lower() != ".csv":
                continue

            resolved_candidate = candidate.resolve(strict=True)

            try:
                resolved_candidate.relative_to(resolved_root)
            except ValueError:
                continue

            csv_files.append(resolved_candidate)

        return sorted(csv_files)

    except (OSError, ValueError) as exc:
        raise RegistryOrchestrationError(
            "Unable to inspect Registry tool output."
        ) from exc


def _check_batch_file(batch_file: str) -> str:
    """Ensure the requested RECmd batch is explicitly approved."""

    if not isinstance(batch_file, str):
        raise RegistryOrchestrationError(
            "Invalid RECmd batch selection."
        )

    if batch_file not in ALLOWED_RECMD_BATCHES:
        raise RegistryOrchestrationError(
            "The selected RECmd batch is not approved."
        )

    return batch_file


def run_registry_analysis(
    db: Session,
    evidence_id: int,
    *,
    run_recmd: bool = True,
    run_sbecmd: bool = True,
    batch_file: str = DEFAULT_RECMD_BATCH,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    runner: RegistryToolRunner | None = None,
) -> RegistryOrchestrationResult:
    """Execute Registry tools, normalize output, and persist artifacts."""

    if isinstance(evidence_id, bool) or not isinstance(evidence_id, int):
        raise RegistryOrchestrationError(
            "Evidence ID must be an integer."
        )

    if evidence_id < 1:
        raise RegistryOrchestrationError(
            "Evidence ID must be positive."
        )

    if not isinstance(run_recmd, bool) or not isinstance(run_sbecmd, bool):
        raise RegistryOrchestrationError(
            "Tool selection flags must be boolean."
        )

    if not run_recmd and not run_sbecmd:
        raise RegistryOrchestrationError(
            "At least one Registry analysis tool must be selected."
        )

    if run_recmd:
        batch_file = _check_batch_file(batch_file)

    # Retrieve the evidence before accessing its file path.
    try:
        evidence = (
            db.query(Evidence)
            .filter(Evidence.id == evidence_id)
            .first()
        )
    except Exception as exc:
        try:
            db.rollback()
        except Exception:
            pass

        raise RegistryOrchestrationError(
            "Unable to retrieve evidence for Registry analysis."
        ) from exc

    if evidence is None:
        raise RegistryOrchestrationError(
            "Evidence record not found."
        )

    # Resolve and validate the evidence input before creating a run.
    evidence_path = _resolve_evidence_input(evidence.file_path)

    selected_runner = runner or RegistryToolRunner()

    # Assign the run ID and directory before attempting to create it.
    run_id = uuid.uuid4().hex

    run_directory = (
        RUNNER_DATA_ROOT
        / "registry"
        / str(evidence_id)
        / run_id
    )

    try:
        run_directory.mkdir(parents=True, exist_ok=False)

        hive_directory = _prepare_input_directory(
            evidence_path,
            run_directory,
        )

        normalized_records = []
        rows_skipped = 0
        source_tools = []

        # ---------------------------------------------------------
        # RECmd processing
        # ---------------------------------------------------------
        if run_recmd:
            recmd_output = run_directory / "recmd"
            recmd_output.mkdir()

            selected_runner.run_recmd(
                hive_directory=hive_directory,
                output_directory=recmd_output,
                batch_file=batch_file,
                timeout_seconds=timeout_seconds,
            )

            recmd_csv_files = _find_csv_files(recmd_output)

            if not recmd_csv_files:
                raise RegistryOrchestrationError(
                    "RECmd completed without producing CSV output."
                )

            for csv_file in recmd_csv_files:
                result = import_recmd_csv(
                    csv_path=csv_file,
                    allowed_directory=recmd_output,
                )

                rows_skipped += result.rows_skipped
                normalized_records.extend(result.records)

            source_tools.append("RECmd")

        # ---------------------------------------------------------
        # SBECmd processing
        # ---------------------------------------------------------
        if run_sbecmd:
            sbecmd_output = run_directory / "sbecmd"
            sbecmd_output.mkdir()

            selected_runner.run_sbecmd(
                hive_directory=hive_directory,
                output_directory=sbecmd_output,
                timeout_seconds=timeout_seconds,
            )

            sbecmd_csv_files = _find_csv_files(sbecmd_output)

            if not sbecmd_csv_files:
                raise RegistryOrchestrationError(
                    "SBECmd completed without producing CSV output."
                )

            for csv_file in sbecmd_csv_files:
                result = import_sbecmd_csv(
                    csv_path=csv_file,
                    allowed_directory=sbecmd_output,
                )

                rows_skipped += result.rows_skipped
                normalized_records.extend(result.records)

            source_tools.append("SBECmd")

        # ---------------------------------------------------------
        # Normalize and persist imported records
        # ---------------------------------------------------------
        if not normalized_records:
            raise RegistryOrchestrationError(
                "Registry tools produced no importable artifacts."
            )

        normalized = normalize_registry_records(
            normalized_records
        )

        persisted = create_registry_artifacts(
            db=db,
            evidence_id=evidence_id,
            artifacts_data=normalized,
        )

        return RegistryOrchestrationResult(
            evidence_id=evidence_id,
            run_id=run_id,
            source_tools=tuple(source_tools),
            imported_artifacts=len(persisted),
            rows_skipped=rows_skipped,
            output_directory=str(run_directory),
        )

    except RegistryOrchestrationError:
        try:
            db.rollback()
        except Exception:
            pass

        raise

    except Exception as exc:
        try:
            db.rollback()
        except Exception:
            pass

        raise RegistryOrchestrationError(
            "Registry analysis failed due to an internal processing error."
        ) from exc
