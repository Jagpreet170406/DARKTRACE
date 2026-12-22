# DARKTRACE – W4 Testing & Verification Report

## 1. Testing Objective

The objective of W4 testing was to verify that the FTK CSV import workflow works correctly across the DARKTRACE frontend, FastAPI backend and database.

Testing also covered upload validation, error handling, pagination, data integrity and baseline security controls to ensure that imported forensic artefacts are handled consistently.

## 2. Functional Testing

| Test ID | Test Case | Expected Result | Result |
|---|---|---|---|
| FTK-01 | Upload a valid FTK CSV through the frontend | CSV is successfully uploaded and processed | PASS |
| FTK-02 | Upload a synthetic FTK CSV | Valid artefacts are imported into the database | PASS |
| FTK-03 | Upload a real FTK Imager CSV export | Export is processed through the import pipeline | PASS |
| FTK-04 | Import valid evidence and artefacts | Evidence and artefacts are stored together | PASS |
| FTK-05 | Import a CSV containing invalid rows | Validation errors are returned without partial database imports | PASS |
| FTK-06 | Upload an empty or invalid CSV | Import is rejected appropriately | PASS |
| FTK-07 | Retrieve imported artefacts | Correct artefacts are returned for the selected evidence | PASS |
| FTK-08 | Retrieve artefacts using pagination | Results are returned according to the requested limit and offset | PASS |
| FTK-09 | Navigate between frontend result pages | Previous and Next navigation display the correct artefacts | PASS |
| FTK-10 | Calculate SHA-256 of uploaded CSV | Original uploaded CSV receives a SHA-256 digest | PASS |

## 3. Upload Validation and Hardening Tests

| Test ID | Test Case | Expected Result | Result |
|---|---|---|---|
| UP-01 | Upload a CSV within the configured size limit | Upload is allowed to proceed | PASS |
| UP-02 | Upload a CSV exceeding the configured size limit | Backend returns HTTP 413 | PASS |
| UP-03 | Check cleanup after an oversized upload | Partial uploaded file is removed | PASS |
| UP-04 | Check database after an oversized upload | No evidence or artefact records are created | PASS |
| UP-05 | Configure upload size through environment variables | Backend uses the configured limit | PASS |

The default upload size limit is 100 MiB and can be adjusted using `DARKTRACE_MAX_UPLOAD_SIZE_MB`.

## 4. API Security Tests

| Test ID | Test Case | Expected Result | Result |
|---|---|---|---|
| SEC-01 | Access protected evidence endpoints without an API key | Request is rejected with HTTP 401 | PASS |
| SEC-02 | Access protected endpoints with an invalid API key | Request is rejected with HTTP 401 | PASS |
| SEC-03 | Access protected endpoints through the Vite development proxy | Proxy supplies the backend API key and the valid request succeeds | PASS |
| SEC-04 | Access development-only diagnostic endpoints outside development mode | Access is restricted | PASS |
| SEC-05 | Check frontend source for backend API key references | No backend API key or header references are exposed in frontend source | PASS |
| SEC-06 | Check frontend production build for backend API key references | No backend API key or header references are exposed in the production bundle | PASS |
| SEC-07 | Check Git ignore configuration for `.env` | Actual environment file is ignored by Git | PASS |

**Security implementation notes:**
- API key verification uses `hmac.compare_digest`.
- Backend credentials are supplied through environment variables.
- The frontend does not embed the backend API key.
- `.env.example` provides configuration placeholders without exposing actual credentials.
- Docker services are bound to localhost for the current development setup.

The Vite proxy approach is intended for development. A production deployment will require an appropriate server-side authentication/session design.

## 5. Automated Testing Results

The following automated tests were executed:

| Test | Command | Result |
|---|---|---|
| FTK API tests | `python -m pytest .\backend\tests\api\test_ftk_api.py -v` | 10 passed |
| Full backend test suite | `python -m pytest .\backend\tests -v` | 39 passed |
| Python syntax compilation | `python -m py_compile .\backend\app\routes\ftk.py` | Passed |
| Bandit security scan | `python -m bandit -r .\backend\app -ll` | 0 medium/high findings |
| Frontend production build | `npm run build --prefix .\frontend` | Successful |

The full backend test suite completed with 39 passed tests and one non-blocking Starlette deprecation warning.

The Bandit scan covered 777 lines of Python code and reported no medium or high severity findings.

## 6. Performance and Data Verification

The following checks were performed during integration:

- Tested paginated retrieval of FTK artefacts through the backend API.
- Verified that the database query uses the composite index on `evidence_id` and `source_row_number`.
- Confirmed that the indexed artefact retrieval query executed successfully.
- Tested the import workflow using actual FTK Imager CSV exports.

Real FTK export validation produced the following row counts:

| FTK Export | Validated Rows |
|---|---:|
| Partition 1 | 75 |
| Partition 2 | 87,480 |
| Unpartitioned | 3 |
| **Total** | **87,558** |

The database contained 262,519 artefact records during the performance verification.

## 7. Issues and Limitations

1. **Large CSV uploads:** The application enforces a configurable upload-size limit. Additional request-body limits at the reverse proxy or gateway layer are recommended for production deployment.

2. **Development authentication:** The current Vite proxy injects the API key server-side. This is suitable for the development workflow but is not a complete production authentication solution.

3. **Forensic integrity:** SHA-256 is calculated for the original uploaded CSV. Imported MD5 and SHA-1 values are retained as artefact metadata and should not be treated as substitutes for stronger evidence custody controls.

4. **Automated security scanning:** Bandit provides static analysis coverage but does not replace comprehensive penetration testing or production security assessment.

## 8. Overall Testing Outcome

W4 integration testing confirmed that the FTK CSV import workflow operates across the DARKTRACE frontend, backend and database.

The application successfully supports CSV uploads, validation, normalisation, transactional storage, SHA-256 calculation, artefact retrieval and pagination.

Upload-size enforcement, API key verification and baseline security checks were also verified.

**Overall status: W4 implementation and verification completed.**