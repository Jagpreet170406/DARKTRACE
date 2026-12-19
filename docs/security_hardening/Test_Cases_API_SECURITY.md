# DARKTRACE - API Security Test Cases

## 1. Overview

**Feature:** Evidence API and Authentication Security  
**Date:** 19 December 2026  
**Status:** Testing completed

### Objective

Verify that DARKTRACE evidence API endpoints enforce API key authentication, correctly process valid evidence requests and reject invalid requests.

The tests focus on:

- API key authentication.
- Rejection of missing and invalid API keys.
- Evidence record creation.
- Required field validation.
- Handling non-existent evidence records.
- Isolated test database usage.

---

## 2. Functional Test Cases

| Test ID | Test Description | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| API-001 | Request evidence without an API key | Return HTTP 401 Unauthorized | HTTP 401 returned | PASS |
| API-002 | Request evidence with an invalid API key | Return HTTP 401 Unauthorized | HTTP 401 returned | PASS |
| API-003 | Request evidence with a valid API key | Return HTTP 200 and an empty evidence list | HTTP 200 returned with empty list | PASS |
| API-004 | Create evidence using valid data and authentication | Return HTTP 201 Created | HTTP 201 returned and record created | PASS |
| API-005 | Create evidence without a required field | Return HTTP 422 Unprocessable Entity | HTTP 422 returned | PASS |
| API-006 | Retrieve a non-existent evidence record | Return HTTP 404 Not Found | HTTP 404 returned | PASS |

---

## 3. Test Environment

**Testing Framework:** Pytest  
**API Testing Client:** FastAPI TestClient  
**Database:** In-memory SQLite using StaticPool  
**Authentication Header:** `X-DARKTRACE-API-KEY`  
**Test Data:** Synthetic evidence records

The API tests use an isolated in-memory database. They do not modify the existing DARKTRACE evidence database or require actual forensic evidence files.

---

## 4. Test Execution

Run the API security tests from the project root:

```powershell
python -m pytest .\backend\tests\api\test_evidence_api.py -v
```

### API Test Results

- Total tests: 6
- Passed: 6
- Failed: 0

**Result: PASS**

---

## 5. Full Backend Regression Testing

The complete backend test suite was executed to verify that the API tests did not affect existing FTK functionality.

Command:

```powershell
python -m pytest .\backend\tests -v
```

| Test Category | Passed | Failed |
|---|---:|---:|
| Evidence API and authentication | 6 | 0 |
| FTK CSV parser | 9 | 0 |
| FTK data validator | 11 | 0 |
| **Total** | **26** | **0** |

**Overall Result: 26/26 tests passed.**

---

## 6. Security Observations

1. Requests without an API key are rejected.
2. Requests with an incorrect API key are rejected.
3. Valid API key authentication permits authorised evidence operations.
4. Missing required evidence fields are rejected by request validation.
5. Non-existent evidence records return HTTP 404.
6. Tests use synthetic data and an isolated database to avoid modifying existing evidence records.

A Starlette deprecation warning concerning the current httpx test-client dependency was observed. It did not affect test execution or results.

---

## 7. Conclusion

All six API security and functional tests passed successfully.

The complete backend regression suite also passed all 26 tests, confirming that the evidence API tests and existing FTK CSV parser and validator tests operate successfully together.

These tests provide documented verification of DARKTRACE's current evidence API authentication and request-handling behaviour.