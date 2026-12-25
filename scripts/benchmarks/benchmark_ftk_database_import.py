import csv
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = PROJECT_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from app.core.database import Base
from app.models.evidence import Evidence
from app.models.artifact import Artifact
from app.services.ftk.importer import import_ftk_csv


DATASET_SIZES = (10_000, 50_000, 100_000)


def generate_csv(path: Path, row_count: int) -> int:
    """Generate synthetic FTK hash-list records."""

    with path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(["MD5", "SHA1", "FileNames"])

        for index in range(row_count):
            writer.writerow([
                f"{index:032x}",
                f"{index:040x}",
                f"C:\\Evidence\\Synthetic\\document_{index}.docx",
            ])

    return path.stat().st_size


def benchmark_import(
    csv_path: Path,
    database_path: Path,
    expected_rows: int,
) -> dict:
    """Benchmark the real importer against an isolated SQLite database."""

    engine = create_engine(
        URL.create("sqlite", database=str(database_path))
    )

    try:
        Base.metadata.create_all(bind=engine)

        TestingSessionLocal = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=engine,
        )

        with TestingSessionLocal() as db:
            evidence = Evidence(
                evidence_name="Synthetic FTK Benchmark",
                source_tool="FTK Imager",
                file_name="synthetic.E01",
                file_path="synthetic://benchmark/evidence.E01",
                file_hash="a" * 64,
                evidence_type="Synthetic Benchmark",
                description="Temporary performance benchmark only",
            )

            db.add(evidence)
            db.commit()
            db.refresh(evidence)

            evidence_id = evidence.id

            tracemalloc.start()
            start_time = time.perf_counter()

            try:
                result = import_ftk_csv(
                    db,
                    evidence_id,
                    csv_path,
                )
                elapsed = time.perf_counter() - start_time
                _, peak_memory = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()

            persisted_count = (
                db.query(Artifact)
                .filter(Artifact.evidence_id == evidence_id)
                .count()
            )

            if result["imported_count"] != expected_rows:
                raise RuntimeError(
                    f"Importer reported {result['imported_count']} rows; "
                    f"expected {expected_rows}."
                )

            if persisted_count != expected_rows:
                raise RuntimeError(
                    f"Database contains {persisted_count} artifacts; "
                    f"expected {expected_rows}."
                )

        return {
            "rows": persisted_count,
            "elapsed": elapsed,
            "rows_per_second": (
                persisted_count / elapsed if elapsed > 0 else 0
            ),
            "peak_memory_mb": peak_memory / (1024 * 1024),
            "database_size_mb": (
                database_path.stat().st_size / (1024 * 1024)
            ),
        }

    finally:
        engine.dispose()


def main():
    print("=" * 72)
    print("DARKTRACE FTK DATABASE IMPORT BENCHMARK")
    print("=" * 72)
    print("Synthetic data only.")
    print("Real import_ftk_csv() function.")
    print("Temporary file-backed SQLite databases.")
    print("One transaction per import.")
    print()

    with tempfile.TemporaryDirectory(
        prefix="darktrace_ftk_db_benchmark_"
    ) as temporary_directory:

        temp_root = Path(temporary_directory)

        for row_count in DATASET_SIZES:
            csv_path = temp_root / f"ftk_{row_count}.csv"
            database_path = temp_root / f"ftk_{row_count}.db"

            print(f"Generating {row_count:,} synthetic records...")
            csv_size = generate_csv(csv_path, row_count)

            print(f"CSV size: {csv_size / (1024 * 1024):.2f} MiB")
            print("Importing into temporary SQLite database...")

            result = benchmark_import(
                csv_path,
                database_path,
                row_count,
            )

            print(f"Persisted artifacts: {result['rows']:,}")
            print(f"Import time: {result['elapsed']:.3f} seconds")
            print(
                f"Throughput: "
                f"{result['rows_per_second']:,.0f} rows/second"
            )
            print(
                f"Peak Python memory: "
                f"{result['peak_memory_mb']:.2f} MiB"
            )
            print(
                f"Database size: "
                f"{result['database_size_mb']:.2f} MiB"
            )
            print("-" * 72)

    print("Benchmark completed.")
    print("Temporary databases and CSV files have been removed.")


if __name__ == "__main__":
    main()
