import csv
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

# Make the backend application modules importable.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = PROJECT_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from app.services.ftk.csv_parser import parse_ftk_csv
from app.services.ftk.validator import validate_ftk_row
from app.services.normalizer import normalize_ftk_row
from app.services.ftk.triage import classify_file


DATASET_SIZES = (10_000, 50_000, 100_000)


def generate_csv(path: Path, row_count: int) -> int:
    """Generate a synthetic FTK hash-list CSV."""

    with path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(["MD5", "SHA1", "FileNames"])

        for index in range(row_count):
            md5 = f"{index:032x}"
            sha1 = f"{index:040x}"
            filename = (
                f"C:\\Evidence\\Synthetic\\document_{index}.docx"
            )

            writer.writerow([md5, sha1, filename])

    return path.stat().st_size


def benchmark_dataset(path: Path, expected_rows: int) -> dict:
    """Measure the FTK in-memory processing pipeline."""

    processed_rows = 0
    invalid_rows = 0

    tracemalloc.start()
    start_time = time.perf_counter()

    try:
        for row in parse_ftk_csv(path):
            issues = validate_ftk_row(row)

            if issues:
                invalid_rows += 1
                continue

            artifact = normalize_ftk_row(row)

            # Exercise the actual filename triage implementation.
            triage_result = classify_file(artifact["file_path"])

            # Ensure the result is produced without retaining every record.
            if not isinstance(triage_result, dict):
                raise RuntimeError("Unexpected triage result.")

            processed_rows += 1

        elapsed = time.perf_counter() - start_time
        _, peak_memory = tracemalloc.get_traced_memory()

    finally:
        tracemalloc.stop()

    if processed_rows + invalid_rows != expected_rows:
        raise RuntimeError(
            f"Expected {expected_rows} rows, "
            f"processed {processed_rows}, invalid {invalid_rows}."
        )

    if invalid_rows:
        raise RuntimeError(
            f"Benchmark generated {invalid_rows} invalid rows."
        )

    rows_per_second = (
        processed_rows / elapsed if elapsed > 0 else 0
    )

    return {
        "rows": processed_rows,
        "elapsed": elapsed,
        "rows_per_second": rows_per_second,
        "peak_memory_mb": peak_memory / (1024 * 1024),
    }


def main():
    print("=" * 68)
    print("DARKTRACE FTK PIPELINE PERFORMANCE BENCHMARK")
    print("=" * 68)
    print("Synthetic data only; no database writes.")
    print("Stages: CSV parsing, validation, normalisation and triage.")
    print()

    with tempfile.TemporaryDirectory(
        prefix="darktrace_ftk_benchmark_"
    ) as temporary_directory:

        temp_root = Path(temporary_directory)

        for row_count in DATASET_SIZES:
            csv_path = temp_root / f"ftk_{row_count}.csv"

            print(f"Generating {row_count:,} synthetic records...")
            file_size = generate_csv(csv_path, row_count)

            print(f"CSV size: {file_size / (1024 * 1024):.2f} MiB")
            print("Processing...")

            result = benchmark_dataset(csv_path, row_count)

            print(f"Records processed: {result['rows']:,}")
            print(f"Elapsed time: {result['elapsed']:.3f} seconds")
            print(
                f"Throughput: "
                f"{result['rows_per_second']:,.0f} rows/second"
            )
            print(
                f"Peak Python memory: "
                f"{result['peak_memory_mb']:.2f} MiB"
            )
            print("-" * 68)

    print("Benchmark completed.")
    print("Temporary CSV files have been removed.")


if __name__ == "__main__":
    main()
