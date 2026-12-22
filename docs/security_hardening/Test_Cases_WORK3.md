# DARKTRACE â€” FTK Workload 3 Test Cases

## 1. Overview

**Feature:** FTK Data Normalisation and Database Integration
**Branch:** `ftk/data-normalisation-integration`
**Date:** 19 December 2026
**Status:** Testing completed

### Objective

Verify that validated FTK CSV records can be converted into a consistent Artifact structure, associated with Evidence records, and persisted safely in the DARKTRACE database.

The tests focus on:

- Shared FTK data normalisation.
- Preservation of original forensic file paths.
- Artifact database persistence.
- Evidenceâ€“Artifact relationships.
- Atomic database transactions.
- Rollback when an import fails.
- Integration with the existing FTK API.
- Backend regression testing.

---

## 2. Functional and Integration Test Cases

| Test ID | Test Description | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| FTK3-001 | Import a valid FTK CSV against an existing Evidence record | Valid artifacts are persisted and linked to Evidence | Two artifacts imported successfully | PASS |
| FTK3-002 | Import CSV containing an invalid row | Entire import is rejected without partial database insertion | Transaction rolled back; zero artifacts persisted | PASS |
| FTK3-003 | Import against a nonexistent Evidence ID | Reject import with a clear error | ValueError raised | PASS |
| FTK3-004 | Verify Artifactâ€“Evidence relationship | Each Artifact references its parent Evidence record | Foreign key relationship verified | PASS |
| FTK3-005 | Verify source CSV row tracking | Preserve original CSV row number | Source row numbers preserved | PASS |
| FTK3-006 | Verify forensic file path preservation | Preserve original FTK file path | Original path retained without trimming | PASS |
| FTK3-007 | Verify shared normaliser integration | FTK API uses the shared normalisation function | API successfully uses normalize_ftk_row() | PASS |
| FTK3-008 | Successful FTK API upload | Create Evidence and associated Artifact records | API import test passed | PASS |
| FTK3-009 | Invalid FTK API CSV row | Reject import without partial database insertion | HTTP 422 returned; no partial import | PASS |
| FTK3-010 | Verify artifact transaction handling | Commit all records together or roll back on failure | Atomic transaction behaviour verified | PASS |

---

## 3. Regression Testing

The complete backend test suite was executed after integrating the shared normaliser.

| Test Area | Tests Passed |
|---|---:|
| Evidence API | 6 |
| FTK API | 5 |
| FTK CSV Parser | 9 |
| FTK Validator | 11 |
| FTK Importer Integration | 3 |
| **Total** | **34/34** |

### Test Execution

**Command:**

```powershell
$env:PYTHONPATH = ".\backend"; python -m pytest .\backend\tests -q
```

**Actual Result:**

```text
34 passed, 1 warning in 1.47s
```

**Result:** All backend tests passed.

**Note:** One Starlette deprecation warning was reported regarding the use of `httpx` with `starlette.testclient`. It did not affect test execution or results.

---

## 4. Implementation Summary

The Workload 3 implementation introduced or updated the following files:

| File | Purpose |
|---|---|
| `backend/app/models/artifact.py` | Defines the Artifact database model |
| `backend/app/models/__init__.py` | Registers the Artifact model |
| `backend/app/models/evidence.py` | Defines the relationship between Evidence and Artifact |
| `backend/app/crud/artifact.py` | Provides Artifact database operations |
| `backend/app/services/normalizer.py` | Provides shared FTK row normalisation |
| `backend/app/services/ftk/importer.py` | Imports FTK CSV records into an existing Evidence record |
| `backend/app/routes/ftk.py` | Integrates the shared normaliser into the existing FTK API |
| `backend/tests/integration/test_ftk_import.py` | Contains importer integration tests |

### 4.1 Artifact Database Model

The Artifact model stores the forensic records extracted from FTK hash-list CSV exports.

Each Artifact record contains:

- Artifact ID.
- Parent Evidence ID.
- MD5 hash.
- SHA1 hash.
- Original file path.
- Source CSV row number.
- Import timestamp.

The `evidence_id` field is a foreign key referencing the Evidence table.

### 4.2 Shared Normalisation

The shared normaliser converts validated FTK CSV rows into a consistent dictionary structure before database insertion.

It standardises the MD5 and SHA1 hash values while preserving the original file path and source row number.

The normaliser also checks that the supplied row passes validation before returning the normalised record.

### 4.3 Importer Integration

The standalone FTK importer supports importing CSV records against an existing Evidence record.

Its workflow is:

1. Verify that the Evidence record exists.
2. Parse the FTK CSV export.
3. Validate each CSV row.
4. Normalise each valid row.
5. Create associated Artifact records.
6. Commit the database transaction.

If an invalid row or database error occurs, the transaction is rolled back to prevent partial imports.

### 4.4 Existing FTK API Integration

The existing FTK API upload workflow was updated to reuse the shared normaliser.

The API continues to:

- Accept FTK CSV uploads.
- Save the original CSV file.
- Calculate the original CSV file's SHA-256 hash.
- Validate all CSV records before database insertion.
- Create a new Evidence record.
- Create associated Artifact records.
- Remove the saved CSV when the import fails.

This preserves the existing API functionality while reducing duplicated normalisation logic.

---

## 5. Forensic Data Integrity Considerations

The implementation follows several data integrity principles.

| Consideration | Implementation |
|---|---|
| Original file path | Preserved without silently trimming the source value |
| Hash values | Validated before database insertion |
| Source row tracking | Original CSV row number retained |
| Evidence association | Artifact linked through a foreign key |
| Duplicate records | Existing parser behaviour preserves duplicate records |
| Failed imports | Database transaction rolled back |
| Unsupported metadata | Not inferred from unavailable source information |

The current FTK hash-list export does not provide sufficient information to determine file allocation status, file size, MACB timestamps or other filesystem metadata.

These values are therefore not fabricated or inferred during normalisation.

---

## 6. Test Environment

| Component | Configuration |
|---|---|
| Programming Language | Python 3.13.5 |
| Backend Framework | FastAPI |
| Database | SQLite |
| ORM | SQLAlchemy |
| Testing Framework | pytest 9.2.0 |
| Test Database | In-memory SQLite |
| Test Scope | Backend API, parser, validator and importer integration |

The importer integration tests use an isolated in-memory SQLite database to avoid modifying the project's actual forensic evidence database.

---

## 7. Conclusion

FTK Workload 3 testing completed successfully.

The normalisation and database integration pipeline was verified through functional and integration tests.

The existing FTK API successfully uses the shared normaliser, while the standalone importer supports importing records against existing Evidence records.

Database transaction handling prevents partial imports when validation or database operations fail.

The complete backend regression suite passed all 34 tests.

**Final Status: PASS**

**Workload 3: Data Normalisation and Integration â€” Testing Completed**
