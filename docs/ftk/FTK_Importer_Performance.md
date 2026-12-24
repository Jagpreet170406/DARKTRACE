# DARKTRACE W8 – FTK Importer Performance Report

## 1. Overview

**Project:** DARKTRACE – Local AI-Powered Digital Forensics Assistant  
**Work package:** W8  
**Component:** FTK CSV processing and database import  
**Benchmark type:** Synthetic performance testing

This report documents the performance evaluation of the DARKTRACE FTK processing pipeline and database importer.

The objective was to identify performance bottlenecks, evaluate a targeted optimisation and verify that import reliability and database integrity were preserved.

All benchmark datasets were synthetic. No real forensic evidence was used.

## 2. Benchmark Environment and Methodology

Two separate benchmarks were used to evaluate different parts of the FTK pipeline.

### 2.1 Database Import Benchmark

**Script:** `scripts/benchmarks/benchmark_ftk_database_import.py`

The benchmark calls the actual production `import_ftk_csv()` service.

Dataset sizes:

- 10,000 records
- 50,000 records
- 100,000 records

Methodology:

1. Generate a synthetic FTK CSV file.
2. Create an isolated temporary, file-backed SQLite database.
3. Create a synthetic evidence record.
4. Start performance and memory measurements.
5. Execute the actual FTK importer.
6. Verify the reported imported count.
7. Verify the number of persisted database artifacts.
8. Record elapsed time, throughput, peak traced Python memory and database size.
9. Dispose of the database and remove temporary files.

Each import is committed as one transaction.

### 2.2 In-Memory Pipeline Benchmark

**Script:** `scripts/benchmarks/benchmark_ftk_pipeline.py`

This benchmark evaluates:

- CSV parsing.
- Row validation.
- Normalisation.
- Filename triage.

Dataset sizes:

- 10,000 records
- 50,000 records
- 100,000 records

The benchmark does not perform database writes.

It records processing time, throughput and peak traced Python memory.

## 3. Initial Database Import Benchmark

The original importer created an ORM `Artifact` object for each record and added it to the SQLAlchemy session before committing the entire import.

### Baseline results

| Records | Import time | Throughput | Peak Python memory | Database size |
|---:|---:|---:|---:|---:|
| 10,000 | 2.646 s | 3,779 rows/s | 39.05 MiB | 1.91 MiB |
| 50,000 | 13.288 s | 3,763 rows/s | 196.23 MiB | 9.64 MiB |
| 100,000 | 26.790 s | 3,733 rows/s | 391.82 MiB | 19.67 MiB |

The results showed approximately linear growth in execution time and traced Python memory as dataset size increased.

The importer retained substantial ORM-related memory during large imports.

## 4. Importer Optimisation

The importer was updated to use bounded SQLAlchemy Core insertion batches.

### Implementation

File:

`backend/app/services/ftk/importer.py`

Changes:

- Replaced per-record ORM object creation with SQLAlchemy Core table insertion.
- Introduced `IMPORT_BATCH_SIZE = 1_000`.
- Accumulated up to 1,000 record mappings before executing each batch.
- Cleared each batch after execution.
- Retained a single transaction for the complete import.
- Retained rollback behaviour for parsing, validation and database failures.

### Transaction behaviour

The optimisation does not commit individual batches.

All batches remain part of the same database transaction. The importer commits only after the entire CSV has been processed successfully.

If an error occurs, the transaction is rolled back.

This preserves the original atomic import behaviour while reducing the amount of data retained in ORM objects.

## 5. Optimised Database Import Results

| Records | Import time | Throughput | Peak Python memory | Database size |
|---:|---:|---:|---:|---:|
| 10,000 | 0.802 s | 12,465 rows/s | 1.02 MiB | 1.91 MiB |
| 50,000 | 3.670 s | 13,623 rows/s | 0.90 MiB | 9.64 MiB |
| 100,000 | 7.281 s | 13,735 rows/s | 0.91 MiB | 19.67 MiB |

The benchmark verified that the expected number of artifacts was persisted for every dataset size.

## 6. Before-and-After Comparison

| Records | Before | After | Speed improvement |
|---:|---:|---:|---:|
| 10,000 | 2.646 s | 0.802 s | 3.30× |
| 50,000 | 13.288 s | 3.670 s | 3.62× |
| 100,000 | 26.790 s | 7.281 s | 3.68× |

### 100,000-record improvement

- Import time decreased from 26.790 seconds to 7.281 seconds.
- Import duration decreased by approximately 72.8%.
- Throughput increased from approximately 3,733 to 13,735 records per second.
- Peak traced Python memory decreased from 391.82 MiB to 0.91 MiB.
- Database size remained unchanged at 19.67 MiB.

The memory reduction is approximately 99.8% in measured peak traced Python allocations.

This is not a measurement of total process RAM.

## 7. In-Memory Pipeline Results

The separate in-memory benchmark measured CSV parsing, validation, normalisation and filename triage without database writes.

| Records | Processing time | Throughput | Peak Python memory |
|---:|---:|---:|---:|
| 10,000 | 0.546 s | 18,306 rows/s | 0.07 MiB |
| 50,000 | 2.669 s | 18,731 rows/s | 0.05 MiB |
| 100,000 | 5.136 s | 19,470 rows/s | 0.05 MiB |

The results indicate approximately linear processing performance across the tested dataset sizes.

The in-memory benchmark and database importer benchmark measure different operations and should not be interpreted as equivalent end-to-end performance measurements.

## 8. Reliability Verification

Performance optimisation was accompanied by integration testing.

The following behaviours were verified:

- Successful imports persist the expected number of records.
- Duplicate forensic records remain separate artifacts.
- Invalid rows cause the current import to roll back.
- Malformed CSV input causes the current import to roll back.
- Previously committed artifacts remain unchanged after a failed import.
- A failure after the first 1,000-record batch does not leave partially imported records.
- Evidence IDs and source row information are retained.

The dedicated batching test uses 1,001 valid synthetic rows followed by an invalid row. It verifies that the first executed batch is rolled back and the previously committed artifact remains intact.

## 9. Final Regression Results

Following the importer optimisation, the full backend test suite reported:

**258 passed, 1 warning in 7.03 seconds.**

The warning was an existing Starlette/httpx deprecation warning involving `starlette.testclient`.

No database schema migration was required.

## 10. Benchmark Limitations

The results must be interpreted within the following limitations:

1. Benchmarks use synthetic CSV data rather than real forensic datasets.
2. Database measurements use temporary, file-backed SQLite databases.
3. Results are specific to the tested machine and software environment.
4. `tracemalloc` measures traced Python memory allocations, not total process RAM.
5. The database benchmark measures the service-level importer, not the complete HTTP upload process.
6. The benchmarks do not include frontend upload overhead, Magika classification or YARA scanning.
7. Performance may differ with different storage devices, database configurations and dataset characteristics.

## 11. Conclusion

The W8 FTK importer optimisation significantly improved database import performance in the tested environment.

At 100,000 records, the importer achieved approximately 3.68 times the original throughput while reducing peak traced Python memory allocations by approximately 99.8%.

The optimisation retained single-transaction import behaviour, and dedicated integration tests verified rollback after a database batch had already executed.

The benchmark results support the use of bounded SQLAlchemy Core insertion batches for the current FTK import workflow.

Final W8 completion remains subject to final repository verification.