# DARKTRACE — FTK Workload 2 Test Cases

## 1. Overview

**Feature:** FTK CSV Parser and Hash Validation
**Branch:** `ftk/csv-parser`
**Date:** 18 December 2026
**Status:** Testing completed

### Objective

Verify that the DARKTRACE FTK CSV parser can safely read FTK Imager hash-list exports, validate hash formats, preserve original forensic data and handle malformed or adversarial CSV inputs.

The tests focus on:

- CSV parsing and streaming.
- MD5 and SHA1 validation.
- Missing and malformed records.
- Preservation of duplicate records.
- Handling malformed and oversized CSV inputs.
- Invalid UTF-8 handling.
- Duplicate header detection.
- Static security analysis.

---

## 2. Functional Test Cases

| Test ID | Test Description | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| FTK-001 | Parse a valid FTK CSV file | CSV records parsed successfully | Parsed successfully | PASS |
| FTK-002 | Parse UTF-8 BOM encoded CSV | BOM handled correctly | Parsed successfully | PASS |
| FTK-003 | Parse case-insensitive headers | Headers recognised regardless of casing | Parsed successfully | PASS |
| FTK-004 | Missing required header | Raise FTKCSVError | Error raised | PASS |
| FTK-005 | Missing CSV file | Raise FTKCSVError | Error raised | PASS |
| FTK-006 | CSV row contains extra fields | Preserve unexpected fields | Extra fields preserved | PASS |
| FTK-007 | Empty CSV file | Raise FTKCSVError | Error raised | PASS |
| FTK-008 | Duplicate forensic records | Preserve repeated records | Both records preserved | PASS |
| FTK-009 | CSV row contains missing columns | Preserve missing values as None | Missing values preserved | PASS |
| FTK-010 | Valid MD5 and SHA1 values | Accept valid hexadecimal hashes | Validation passed | PASS |
| FTK-011 | Invalid MD5 length | Reject invalid MD5 | Validation issue reported | PASS |
| FTK-012 | Invalid MD5 characters | Reject non-hexadecimal characters | Validation issue reported | PASS |
| FTK-013 | Invalid SHA1 length | Reject invalid SHA1 | Validation issue reported | PASS |
| FTK-014 | Invalid SHA1 characters | Reject non-hexadecimal characters | Validation issue reported | PASS |
| FTK-015 | Missing MD5 value | Report missing MD5 | Validation issue reported | PASS |
| FTK-016 | Missing SHA1 value | Report missing SHA1 | Validation issue reported | PASS |
| FTK-017 | Empty filename | Report missing filename | Validation issue reported | PASS |
| FTK-018 | Unexpected extra CSV fields | Report malformed row data | Validation issue reported | PASS |
| FTK-019 | Multiple invalid fields in one row | Report multiple validation issues | Multiple issues reported | PASS |
| FTK-020 | Validation must not modify original values | Preserve original hash and filename values | Original values preserved | PASS |

---

## 3. Adversarial and Security Test Cases

| Test ID | Attack / Input | Expected Security Behaviour | Actual Result | Status |
|---|---|---|---|---|
| SEC-001 | Malformed CSV quotation | Reject malformed CSV input | Rejected with FTKCSVError | PASS |
| SEC-002 | Oversized field containing 150,000 characters | Reject fields exceeding the CSV parser field-size limit | Rejected with FTKCSVError | PASS |
| SEC-003 | Invalid UTF-8 byte sequence | Reject invalid encoding without silently replacing characters | Rejected with FTKCSVError | PASS |
| SEC-004 | Duplicate headers (`MD5` and `md5`) | Reject ambiguous column definitions | Rejected with FTKCSVError | PASS |

### Security Test Details

**SEC-001 — Malformed CSV quotation**

Input: An incomplete quoted CSV field.

Observed result:
`FTKCSVError: Unable to parse CSV file: unexpected end of data`

Security outcome: Malformed CSV quotation is rejected through strict CSV parsing.

**SEC-002 — Oversized CSV field**

Input: A field containing 150,000 characters.

Observed result:
`FTKCSVError: Unable to parse CSV file: field larger than field limit (131072)`

Security outcome: Oversized fields are rejected by Python's CSV parser field-size limit.

**SEC-003 — Invalid UTF-8**

Input: A CSV filename containing an invalid UTF-8 byte (`0xFF`).

Observed result:
`FTKCSVError: CSV file contains invalid UTF-8 data.`

Security outcome: Invalid encoding is rejected without using lossy character replacement.

**SEC-004 — Duplicate CSV headers**

Input:
`MD5,md5,SHA1,FileNames`

Observed result:
`FTKCSVError: Duplicate CSV column header: md5`

Security outcome: Case-insensitive duplicate headers are rejected to prevent ambiguous field mapping.

---

## 4. Real FTK Export Validation

The parser was tested against three original FTK Imager CSV exports from the NIST CFReDS Data Leakage / Mr. Informant forensic dataset.

| Export File | Total Records | Valid Records | Invalid Records | Status |
|---|---:|---:|---:|---|
| ftk_hash_list_partition1.csv | 75 | 75 | 0 | PASS |
| ftk_hash_list_partition2.csv | 87,480 | 87,480 | 0 | PASS |
| ftk_hash_list_unpartitioned.csv | 3 | 3 | 0 | PASS |
| **Total** | **87,558** | **87,558** | **0** | **PASS** |

### Observations

- All three exports were successfully parsed.
- All 87,558 records passed MD5 and SHA1 format validation.
- No invalid or missing required values were reported.
- Repeated records are preserved rather than automatically removed.
- The large partition was processed through row-by-row iteration.

---

## 5. Unit Test Execution

**Command:**

```powershell
$env:PYTHONPATH = (Resolve-Path .\backend).Path
py -m unittest discover -s backend/tests -v
```

**Result:**

```text
Ran 20 tests in 0.026s

OK
```

**Summary:** 20 out of 20 unit tests passed.

---

## 6. Static Security Analysis

**Tool:** Bandit

**Command:**

```powershell
py -m bandit -r .\backend\app\services\ftk -ll
```

**Result:**

```text
Test results:
    No issues identified.

Code scanned:
    Total lines of code: 156

Total issues (by severity):
    Undefined: 0
    Low: 0
    Medium: 0
    High: 0

Total issues (by confidence):
    Undefined: 0
    Low: 0
    Medium: 0
    High: 0
```

**Outcome:** No security issues were identified by Bandit in the scanned FTK service.

---

## 7. Repository Integrity Checks

| Check | Expected Result | Actual Result | Status |
|---|---|---|---|
| `git diff --check` | No whitespace errors | No errors | PASS |
| `git diff --cached --check` | No staged whitespace errors | No errors | PASS |
| Staged file inspection | Only intended Workload 2 files | Six intended files staged | PASS |
| Working vs staged validator | No differences | No differences | PASS |

---

## 8. Overall Test Summary

| Category | Passed | Failed |
|---|---:|---:|
| Functional unit tests | 20 | 0 |
| Adversarial security tests | 4 | 0 |
| Real FTK export validation | 3 | 0 |
| Bandit static analysis | 1 | 0 |
| Repository integrity checks | 4 | 0 |

### Final Assessment

The FTK CSV parser and validator successfully passed the documented functional, adversarial and static security checks.

The implementation supports streaming CSV parsing, hash-format validation, preservation of repeated forensic records and controlled rejection of malformed inputs.

**Workload 2 testing status: COMPLETED**

### 9. Scope Limitations

The following are not covered by these tests and should be addressed in later integration or hardening work:

- Verification that imported hashes match the actual contents of forensic evidence.
- API upload endpoint security and file-size enforcement.
- Path traversal protection for future upload workflows.
- Database integration and SQL-level testing.
- End-to-end integration with the DARKTRACE frontend.
- Verification of the integrity of the original forensic image.

These tests validate hash formatting, not the authenticity of the underlying evidence.
