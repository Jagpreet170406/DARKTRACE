# DARKTRACE W7 – Autopsy MACB Analysis Test Cases

## 1. Overview

**Workload:** W7 – Autopsy MACB Analysis  
**Feature:** Autopsy MACB CSV Import and Timestamp Analysis  
**Components:** FastAPI, SQLite, React and Vite  
**Status:** PASSED

### Objective

Verify secure ingestion of Autopsy MACB CSV exports, preservation of forensic metadata, timestamp divergence analysis, database isolation and frontend presentation.

MACB records are stored in dedicated tables, separate from the existing FTK artifact records.

## 2. Test Environment

| Item | Environment |
|---|---|
| Operating System | Windows |
| Backend | Python / FastAPI |
| Frontend | React / Vite |
| Database | SQLite |
| Runtime | Docker Compose |
| Test Framework | Pytest |
| Dataset | NIST CFReDS Data Leakage / Mr Informant |
| Source Application | Autopsy |
| Test CSV | autopsy_macb_vol3.csv |

## 3. Automated Test Results

### 3.1 MACB-specific tests

| Test Module | Tests | Result |
|---|---:|---|
| CSV Parser | 18 | PASS |
| Timestamp Analyzer | 11 | PASS |
| Database Importer | 7 | PASS |
| MACB API | 31 | PASS |
| **Total** | **67** | **PASS** |

### 3.2 Full backend regression

Command: `python -m pytest backend/tests -v`

| Metric | Result |
|---|---:|
| Total tests | 246 |
| Passed | 246 |
| Failed | 0 |
| Warnings | 1 |
| Duration | 7.47 seconds |

The warning concerns the deprecation of using httpx with starlette.testclient. It did not cause test failures.

### 3.3 Frontend production build

Command: `npm --prefix .\frontend run build`

- Vite production build successful.
- 18 modules transformed.
- JavaScript and CSS bundles generated.
- No build errors.

## 4. Automated Functional and Security Test Cases

The following behaviours are covered by the MACB automated test suite.

| ID | Test Case | Expected Result | Status |
|---|---|---|---|
| MACB-AT-01 | Valid Autopsy CSV import | Records parsed and imported | PASS |
| MACB-AT-02 | Missing required headers | Import rejected | PASS |
| MACB-AT-03 | Empty CSV | Import rejected | PASS |
| MACB-AT-04 | Header-only CSV | Import rejected | PASS |
| MACB-AT-05 | Invalid timestamp | Rejected without partial import | PASS |
| MACB-AT-06 | Timestamp without UTC suffix | Rejected | PASS |
| MACB-AT-07 | Zero timestamps | Treated as unavailable | PASS |
| MACB-AT-08 | UTF-8 BOM | Parsed correctly | PASS |
| MACB-AT-09 | Duplicate headers | Rejected | PASS |
| MACB-AT-10 | Extra CSV fields | Rejected | PASS |
| MACB-AT-11 | Original timestamp preservation | Raw values retained | PASS |
| MACB-AT-12 | UTC timestamp parsing | Normalised to UTC | PASS |
| MACB-AT-13 | Identical timestamps | No divergence generated | PASS |
| MACB-AT-14 | Large timestamp divergence | Review finding generated when criteria are met | PASS |
| MACB-AT-15 | Small timestamp difference | Informational finding generated | PASS |
| MACB-AT-16 | Missing timestamps | Handled informationally | PASS |
| MACB-AT-17 | Missing artifact location | Handled informationally | PASS |
| MACB-AT-18 | Unallocated artifact | Not automatically suspicious | PASS |
| MACB-AT-19 | Configurable threshold | Configured threshold applied | PASS |
| MACB-AT-20 | Negative threshold | Rejected | PASS |
| MACB-AT-21 | Missing API key | HTTP 401 returned | PASS |
| MACB-AT-22 | Oversized CSV | HTTP 413 and temporary file cleanup | PASS |
| MACB-AT-23 | Non-CSV filename | Rejected | PASS |
| MACB-AT-24 | Invalid SHA-256 | Database changes rejected | PASS |
| MACB-AT-25 | Database failure | Transaction rolled back | PASS |
| MACB-AT-26 | List imports | Import history returned | PASS |
| MACB-AT-27 | Import pagination | Pagination works | PASS |
| MACB-AT-28 | Retrieve artifacts | Correct import artifacts returned | PASS |
| MACB-AT-29 | Search artifact names | Matching artifacts returned | PASS |
| MACB-AT-30 | Allocation filter | Allocated and unallocated records filtered | PASS |
| MACB-AT-31 | Retrieve findings | Findings returned for selected import | PASS |
| MACB-AT-32 | Review severity filter | Review findings returned | PASS |
| MACB-AT-33 | Info severity filter | Informational findings returned | PASS |
| MACB-AT-34 | Invalid severity filter | Rejected | PASS |
| MACB-AT-35 | Import isolation | Separate imports remain isolated | PASS |
| MACB-AT-36 | Findings isolation | Findings associated with correct imports | PASS |

**Note:** These are documented test behaviours, not a claim of 36 separate pytest functions. The MACB suite contains 67 automated tests.

## 5. Real Autopsy Dataset Integration Test

### 5.1 Input

| Property | Value |
|---|---|
| Filename | autopsy_macb_vol3.csv |
| File size | 12,293 bytes |
| Source | Autopsy export |
| Import method | MACB API multipart upload |
| Database | Isolated temporary SQLite database |

### 5.2 Results

| Metric | Result |
|---|---:|
| HTTP response | 201 Created |
| Records imported | 61 |
| Artifacts persisted | 61 |
| Findings generated | 50 |
| Informational findings | 48 |
| Review findings | 2 |

Source CSV SHA-256:

`e13272e2e325415424e6e7d6cb432f716321a2292f36a64ba221072a1d648f1b`

### 5.3 Finding breakdown

| Finding Category | Count |
|---|---:|
| Missing timestamps | 33 |
| Missing locations | 2 |
| Timestamp divergences | 15 |
| **Total** | **50** |

The two review-level findings were associated with Documents and Settings and PerfLogs.

These are investigative leads, not proof of timestamp manipulation.

### 5.4 Data integrity verification

- All 61 records were imported.
- All 61 artifacts were persisted.
- All 50 findings were persisted.
- Original timestamp strings were retained.
- UTC timestamps were represented correctly.
- Allocation flags were preserved.
- Import SHA-256 was recorded.
- Original CSV remained unchanged.
- Temporary database and upload directory were used.

**Result: PASS**

## 6. Manual Frontend Test Cases

These tests were performed through the running DARKTRACE frontend.

| ID | Test Case | Expected Result | Status |
|---|---|---|---|
| MACB-MT-01 | Open frontend | Frontend loads | PASS |
| MACB-MT-02 | Select Autopsy MACB navigation | MACB page opens | PASS |
| MACB-MT-03 | Open import history | Import history loads | PASS |
| MACB-MT-04 | Select Autopsy CSV | CSV can be selected | PASS |
| MACB-MT-05 | Upload real Autopsy CSV | Import succeeds | PASS |
| MACB-MT-06 | View import summary | 61 records and 50 findings displayed | PASS |
| MACB-MT-07 | View artifacts | Records and timestamps displayed | PASS |
| MACB-MT-08 | View findings | Info and review findings displayed | PASS |

The frontend uses the Vite API proxy. The API key is injected server-side and is not embedded in browser-side JavaScript.

## 7. Security Controls

| Security Control | Verification |
|---|---|
| API-key authentication | Missing key returns HTTP 401 |
| CSV validation | Malformed CSV and invalid timestamps rejected |
| Extension validation | Non-CSV uploads rejected |
| Upload size limit | Oversized uploads rejected |
| Temporary file cleanup | Failed uploads cleaned up |
| Transaction safety | Failed imports rolled back |
| Import isolation | Separate imports remain isolated |
| Metadata preservation | Original timestamps and allocation flags retained |
| Conservative analysis | Missing timestamps and unallocated records not automatically suspicious |
| FTK separation | MACB data stored in dedicated tables |

## 8. Forensic Limitations

1. Timestamp differences are investigative indicators, not proof of timestomping.
2. Missing or zero timestamps are treated as unavailable.
3. Unallocated status does not automatically indicate malicious activity.
4. Timestamp interpretation depends on the source filesystem and exported data.
5. The test CSV contains no populated MD5 or SHA-256 values, so hash-based correlation could not be validated.
6. The MACB importer does not currently establish an automatic association with an FTK evidence record.
7. Findings should be interpreted alongside other forensic artifacts and supporting evidence.

## 9. Overall Test Conclusion

**W7 MACB Analysis: PASSED**

The MACB feature was verified through automated tests, real Autopsy CSV integration and manual frontend testing.

The complete backend regression suite passed with 246 tests and zero failures. The frontend production build completed successfully.

The feature demonstrates CSV ingestion, timestamp normalisation, conservative divergence analysis, isolated database persistence, authenticated API access and frontend presentation of forensic findings.
