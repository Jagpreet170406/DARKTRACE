# DARKTRACE W8 – FTK Pipeline Security and Reliability Test Cases

## 1. Overview

**Project:** DARKTRACE – Local AI-Powered Digital Forensics Assistant  
**Work package:** W8  
**Component:** FTK CSV ingestion, validation, normalisation, triage and database import

W8 focuses on improving the reliability, input handling, evidence isolation and database import performance of the existing FTK pipeline.

The work preserves the existing database schema and forensic artifact data. No changes were made to AI/RAG, Windows Registry, frontend or unrelated project components.

## 2. Scope

### Included
- FTK CSV parsing and input validation.
- Duplicate and malformed CSV input handling.
- UTF-8 input validation.
- CSV field-size handling.
- Hash validation and forensic path preservation.
- Evidence-level artifact and triage isolation.
- Atomic database imports and rollback behaviour.
- Duplicate forensic record preservation.
- Bounded database insertion batches.
- W1–W7 backend regression testing.

### Excluded
- AI/RAG implementation changes.
- Windows Registry / RECmd implementation changes.
- Frontend redesign.
- General infrastructure security assessment.
- Changes to Autopsy MACB implementation.
- Cloud deployment.
- Magika or YARA feature expansion.

MACB is included only in the existing backend regression suite.

## 3. Automated Test Results

Final backend test command:

```powershell
$env:PYTHONPATH = (Resolve-Path .\backend).Path
python -m pytest backend/tests -q
```

**Recorded result:**
- 258 passed
- 1 warning
- 7.03 seconds

The warning was an existing Starlette/httpx deprecation warning involving `starlette.testclient`. No dependency changes were made solely to suppress it.

### W8 test additions

| Test area | Additional tests |
|---|---:|
| FTK API evidence isolation | 1 |
| FTK CSV parser input validation | 4 |
| FTK validator behaviour | 3 |
| FTK import integration and rollback | 3 |
| FTK batch rollback | 1 |
| **Total additional tests** | **12** |

The backend suite increased from 246 to 258 passing tests.

## 4. Test Cases

### 4.1 Evidence isolation

| ID | Test | Expected result |
|---|---|---|
| W8-01 | Import separate FTK CSV files into two evidence records. | Each import creates its own evidence record. |
| W8-02 | Retrieve artifacts for each evidence record. | Only artifacts belonging to the requested evidence record are returned. |
| W8-03 | Retrieve triage results for each evidence record. | Triage results remain scoped to their corresponding evidence record. |

Automated coverage: `test_ftk_artifacts_and_triage_are_isolated_by_evidence`.

### 4.2 CSV parser input validation

| ID | Test | Expected result |
|---|---|---|
| W8-04 | CSV contains duplicate headers with different letter casing. | Parser rejects the input. |
| W8-05 | CSV contains malformed or unterminated quoting. | Parser raises `FTKCSVError`. |
| W8-06 | CSV contains invalid UTF-8 bytes. | Parser rejects the input. |
| W8-07 | CSV contains a field exceeding the Python CSV field-size limit. | Parser rejects the input. |

These tests exercise the parser's existing input-handling behaviour. No additional application-specific field-size limit was introduced as part of W8.

### 4.3 Hash and forensic path validation

| ID | Test | Expected result |
|---|---|---|
| W8-08 | MD5 and SHA1 values contain surrounding whitespace. | Validation accepts the values without modifying the original row. |
| W8-09 | MD5 and SHA1 values use uppercase hexadecimal characters. | Validation accepts the values. |
| W8-10 | Forensic path contains a long Unicode filename. | Validation accepts and preserves the original path. |

The tests ensure that input validation does not unnecessarily alter forensic source information.

### 4.4 Database import reliability

| ID | Test | Expected result |
|---|---|---|
| W8-11 | A failed import follows an earlier successful import. | Previously committed artifacts remain unchanged. |
| W8-12 | CSV contains duplicate forensic records. | Duplicate records are preserved as separate imported artifacts. |
| W8-13 | CSV parsing fails after a valid row has been encountered. | The entire current import is rolled back. |
| W8-14 | CSV contains an invalid row after the first database batch has executed. | All changes from the failed import are rolled back. |

Automated coverage includes:

- `test_failed_import_preserves_existing_artifacts`
- `test_duplicate_ftk_rows_are_preserved`
- `test_malformed_csv_rolls_back_entire_import`
- `test_failure_after_first_batch_rolls_back_entire_import`

### 4.5 Batch insertion reliability

The importer uses a batch size of 1,000 records.

| ID | Test | Expected result |
|---|---|---|
| W8-15 | Import more than 1,000 valid records. | Records are inserted through multiple batches and committed together. |
| W8-16 | An invalid record is encountered after a batch has executed. | The transaction rolls back without leaving partial imported records. |
| W8-17 | A failed batch import follows an existing committed artifact. | The existing artifact remains intact. |

The batch rollback integration test generates 1,001 valid synthetic rows followed by an invalid row. It verifies that the previously committed artifact remains and none of the new records persist.

The database performance benchmark additionally verifies successful persistence for datasets of 10,000, 50,000 and 100,000 records.

## 5. Database Transaction and Data Integrity

The FTK importer retains a single-transaction import model.

- Records are accumulated in bounded batches.
- Each batch is executed using SQLAlchemy Core table insertion.
- Batches are not committed individually.
- A single commit occurs after the complete CSV has been processed.
- Parsing, validation or database errors trigger rollback.
- Existing committed artifacts are not intentionally modified by a failed import.
- Duplicate source records are retained.
- Each inserted record retains its evidence ID and source row information.

No database schema migration was required for this optimisation.

## 6. Regression Testing

The complete backend suite was executed after the W8 importer change.

**Recorded result: 258 passed, 1 warning in 7.03 seconds.**

The suite includes existing FTK, MACB, API, AI/RAG and other backend tests. Their inclusion verifies that the focused FTK changes did not break the existing backend test coverage.

No claim is made that every possible runtime environment or production workload has been tested.

## 7. Test Data and Safety

W8 performance and reliability tests use synthetic records and isolated temporary databases.

- No real forensic evidence was used in the benchmarks.
- The batch rollback test uses an isolated in-memory SQLite database.
- Benchmark CSV files and databases are created in temporary directories.
- Temporary benchmark files are removed after execution.
- Existing project evidence and the main application database are not used as benchmark targets.

## 8. Limitations

- Automated test results demonstrate the tested behaviours, not the absence of every possible defect.
- SQLite benchmark results may differ from other database configurations.
- The performance benchmark measures the service-level importer, not the complete HTTP upload workflow.
- `tracemalloc` measures traced Python memory allocations, not total process RAM.
- Synthetic benchmark results should not be treated as guaranteed performance for every real-world forensic dataset.

## 9. W8 Conclusion

W8 adds targeted FTK input-validation, evidence-isolation, transaction-reliability and batch-import coverage.

The final recorded backend regression result is 258 passing tests with one existing deprecation warning.

The importer optimisation is supported by separate performance measurements and a dedicated batch rollback integration test.

Final W8 completion remains subject to documentation review and final repository verification.