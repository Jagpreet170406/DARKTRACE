
# DARKTRACE – Workload 5 Test Cases: Google Magika Integration

## 1. Objective

Verify that the Google Magika integration correctly identifies file types based on actual file contents, detects filename extension mismatches, handles multiple uploads, and enforces the expected security controls.

Testing covers the backend API, analyser service, and frontend integration.

## 2. Test Environment

| Item | Configuration |
|---|---|
| Project | DARKTRACE |
| Feature | FTK – Google Magika Integration |
| Magika package | 1.0.3 |
| Magika model | standard_v3_3 |
| Backend | FastAPI |
| Frontend | React + Vite |
| Database | Existing local SQLite database |
| Test dataset | NIST CFReDS Mr. Informant |
| Upload limit | 100 MiB per file by default |

## 3. API Test Cases

| Test ID | Test Description | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| W5-API-01 | Submit a Magika analysis request without an API key. | Request rejected with HTTP 401. | HTTP 401 returned with an invalid or missing API key message. | PASS |
| W5-API-02 | Upload a file exceeding the configured size limit. | Request rejected with HTTP 413. | HTTP 413 returned. | PASS |
| W5-API-03 | Submit multiple files in one request. | All uploaded files receive individual analysis results. | Multiple files processed and individual results returned. | PASS |
| W5-API-04 | Simulate an analyser failure. | Failed file receives an error result without crashing the entire endpoint. | Error result returned successfully. | PASS |

## 4. Analyser Service Test Cases

| Test ID | Test Description | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| W5-SVC-01 | Analyse a valid file. | Magika identifies the file and temporary file is deleted. | Analysis completed and temporary file deleted. | PASS |
| W5-SVC-02 | Simulate an exception during analysis. | Exception handled by caller and temporary file deleted. | Temporary file deleted after exception. | PASS |
| W5-SVC-03 | Upload a file exceeding the size limit. | Analysis stops and partially written temporary file is deleted. | Size limit enforced and temporary file deleted. | PASS |

## 5. Frontend Integration Test Cases

| Test ID | Test Description | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| W5-UI-01 | Upload `googledrivesync.exe`. | Identified as a PE Windows executable with matching `.exe` extension. | PE Windows executable detected; extension match reported. | PASS |
| W5-UI-02 | Upload `test_spoofed.exe`, a Word document renamed with an `.exe` extension. | Identified as a Word document and flagged as an extension mismatch. | Microsoft Word 2007+ document detected; mismatch warning displayed. | PASS |
| W5-UI-03 | Upload all four sample files together. | All files analysed, with matching extensions and mismatches correctly displayed. | Four successful analyses, one mismatch, zero errors. | PASS |

### Multi-file test results

| Filename | Detected Type | Extension Result |
|---|---|---|
| `googledrivesync.exe` | PE Windows executable | Match |
| `icloudsetup.exe` | PE Windows executable | Match |
| `Resignation_Letter_(Iaman_Informant).docx` | Microsoft Word document | Match |
| `test_spoofed.exe` | Microsoft Word document | Mismatch |

**Batch summary:**

- Total files: 4
- Successful analyses: 4
- Extension mismatches: 1
- Analysis errors: 0

## 6. Backend Regression Testing

Command executed:

```powershell
python -m pytest .\backend\tests -v
```

Result:

```text
46 passed, 2 warnings in 2.38s
```

All existing backend tests passed, including the evidence, FTK, Magika API, CSV parser, validator, analyser, and integration tests.

### Non-blocking warnings

1. Starlette deprecation warning regarding the use of `httpx` with `starlette.testclient`; the warning recommends installing `httpx2`.
2. FastAPI deprecation warning for `HTTP_413_REQUEST_ENTITY_TOO_LARGE`; the newer constant is `HTTP_413_CONTENT_TOO_LARGE`.

Neither warning caused test failures.

## 7. Security Verification

| Security Control | Verification | Result |
|---|---|---|
| API-key authentication | Request without API key rejected. | PASS |
| Upload-size enforcement | Oversized test upload rejected. | PASS |
| Temporary-file cleanup | Cleanup tested after successful analysis, exceptions, and oversized uploads. | PASS |
| Local analysis | Magika runs in the local backend. | PASS |
| Original file preservation | Analysis uses a temporary working copy. | PASS |
| Frontend output handling | API-derived values are escaped before rendering. | PASS |

## 8. Overall Test Summary

| Test Category | Passed | Failed |
|---|---:|---:|
| API tests | 4 | 0 |
| Analyser service tests | 3 | 0 |
| Frontend integration tests | 3 | 0 |
| **Total documented cases** | **10** | **0** |

Backend regression suite: **46 passed, 0 failed.**

## 9. Conclusion

The Google Magika integration passed all documented API, analyser, and frontend integration test cases.

The implementation successfully identifies file types from their actual contents, detects potential filename extension mismatches, supports multiple-file uploads, enforces API authentication and upload-size limits, and removes temporary files after analysis.

No backend regression test failures were observed.

The integration is suitable for the current local DARKTRACE development environment. Further production hardening, including aggregate HTTP request-body limits, remains a consideration.
