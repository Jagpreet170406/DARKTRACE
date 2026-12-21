# DARKTRACE – Workload 1: Hardening Test Data and Test Cases

**Project:** DARKTRACE – Local AI-Powered Digital Forensics Assistant  
**Module:** IT2527 Applied AI for Cybersecurity Project  
**Prepared by:** Jagpreet – FTK, Backend & Integration Lead / System Hardening Lead  
**Testing date:** 17 December 2026  
**Scope:** Workload 1 – FTK Export Analysis and Security Baseline

---

## 1. Purpose

This document records the test data analysis and baseline security tests completed during Workload 1.

The objectives are to:

- Analyse FTK Imager exported hash-list CSV files.
- Identify data characteristics and validation requirements.
- Establish baseline security controls for DARKTRACE.
- Document completed security test cases.
- Demonstrate proof-of-concept (PoC) test vectors and defensive mechanisms.

All security testing was performed in a local development environment.

## 2. Workload 1 – FTK Test Data

### 2.1 Test Dataset

The test dataset was obtained from the NIST CFReDS Data Leakage Case, also known as the Mr. Informant case.

The forensic image consists of four segments:

- `cfreds_2015_data_leakage_pc.E01`
- `cfreds_2015_data_leakage_pc.E02`
- `cfreds_2015_data_leakage_pc.E03`
- `cfreds_2015_data_leakage_pc.E04`

FTK Imager was used to inspect the image and generate hash-list CSV exports.

### 2.2 Exported CSV Files

| Export file | Records | Observations |
|---|---:|---|
| Partition 1 | 75 | Small partition hash-list export. |
| Partition 2 | 87,480 | Large export containing normal files and special forensic entries. |
| Unpartitioned Space | 3 | Includes MBR and unallocated-space entries. |
| **Total** | **87,558** | **Three exported CSV files.** |

### 2.3 CSV Structure

The exported files contain three columns:

| Field | Description |
|---|---|
| MD5 | MD5 hash of the corresponding item. |
| SHA1 | SHA-1 hash of the corresponding item. |
| FileNames | File or evidence-internal path recorded by FTK Imager. |

Expected hash formats:

- MD5: 32 hexadecimal characters.
- SHA1: 40 hexadecimal characters.

### 2.4 Dataset Analysis Results

| Test | Result |
|---|---|
| Partition 1 record count | 75 |
| Partition 1 missing values | None |
| Partition 2 record count | 87,480 |
| Partition 2 missing values | None |
| Partition 2 unique MD5/SHA1 pairs | 54,055 |
| Partition 2 excess repeated hash occurrences | 33,425 |
| Partition 2 repeated file paths | 21 |
| Partition 2 paths containing `unallocated space` | 891 |
| Unpartitioned Space record count | 3 |

**Important observations:**

1. All inspected MD5 and SHA1 values followed their expected hexadecimal lengths.
2. Repeated hashes were present. These should not automatically be treated as duplicate files because different paths can contain identical content.
3. Unallocated-space entries were present and should be preserved during import.
4. Special entries such as `$I30`, `$TXF_DATA`, orphan paths and backup boot-sector entries require careful handling.
5. The importer should preserve original FTK paths and source information.

## 3. Baseline Security Controls

The following controls were implemented and tested during the initial security baseline assessment.

### 3.1 API Key Authentication

Evidence endpoints require the `X-DARKTRACE-API-KEY` request header.

- API key stored in `.env`.
- Backend retrieves the expected key from environment variables.
- Missing or incorrect keys return HTTP 401.
- Key comparison uses `hmac.compare_digest()`.

### 3.2 Development-Only Diagnostic Endpoints

The `/storage` and `/database` endpoints expose internal diagnostic information.

These endpoints are accessible only when:

```text
DARKTRACE_ENV=development
```

When configured as production, both endpoints return HTTP 404.

### 3.3 Docker Network Restriction

The frontend and backend ports are bound to localhost:

```yaml
ports:
  - "127.0.0.1:8000:8000"
```

```yaml
ports:
  - "127.0.0.1:5173:5173"
```

This reduces exposure to external network interfaces.

### 3.4 Git Secret Protection

The `.gitignore` configuration excludes:

- `.env` and other environment-specific secret files.
- Local databases.
- Local forensic evidence.
- Python cache files.
- Node.js dependencies.
- AI model weights.

The `.env.example` template remains permitted.

## 4. Completed Security Test Cases

| Test ID | Test case | Expected result | Actual result | Status |
|---|---|---|---|---|
| SEC-01 | GET evidence endpoint without API key | HTTP 401 | Request rejected | PASS |
| SEC-02 | GET evidence endpoint with incorrect API key | HTTP 401 | Request rejected | PASS |
| SEC-03 | GET evidence endpoint with valid API key | HTTP 200 | Existing records returned | PASS |
| SEC-04 | Retrieve individual evidence with valid API key | HTTP 200 | Record returned | PASS |
| SEC-05 | POST evidence without API key | HTTP 401 | Request rejected | PASS |
| SEC-06 | POST evidence with valid API key | Successful creation | Dummy record created | PASS |
| SEC-07 | Retrieve newly created dummy record | HTTP 200 | Record retrieved | PASS |
| SEC-08 | Remove dummy authentication test record | Record removed | Test record ID 5 deleted and verified | PASS |
| SEC-09 | Access `/storage` in development mode | HTTP 200 | Diagnostic information returned | PASS |
| SEC-10 | Access `/database` in development mode | HTTP 200 | Database information returned | PASS |
| SEC-11 | Access `/storage` in production mode | HTTP 404 | Request rejected | PASS |
| SEC-12 | Access `/database` in production mode | HTTP 404 | Request rejected | PASS |
| SEC-13 | Verify backend Docker port binding | Localhost-only | `127.0.0.1:8000` verified | PASS |
| SEC-14 | Verify frontend Docker port binding | Localhost-only | `127.0.0.1:5173` verified | PASS |
| SEC-15 | Frontend dependency audit | No known vulnerabilities | Zero vulnerabilities after remediation | PASS |
| SEC-16 | Python dependency audit | No known vulnerabilities | No known vulnerabilities found | PASS |
| SEC-17 | Backend Bandit scan | No high/medium severity issues | None identified | PASS |
| SEC-18 | Frontend linting | Successful | Passed | PASS |
| SEC-19 | Frontend production build | Successful | Passed | PASS |
| SEC-20 | Verify `.env` Git exclusion | Secret file ignored | Verified using `git check-ignore` | PASS |
| SEC-21 | Verify local forensic test data exclusion | Test data not tracked | Verified using local Git exclude rule | PASS |

## 5. Proof-of-Concept Demonstrations

### PoC 1 – Unauthorised API Access

**Objective:** Verify that requests without authentication cannot access evidence records.

**Test vector:**

```powershell
Invoke-RestMethod `
  -Uri "http://localhost:8000/evidence/" `
  -Method Get
```

**Expected result:**

```text
HTTP 401 Unauthorized
Invalid or missing API key
```

**Observed result:** Request rejected.

**Defensive mechanism:** FastAPI dependency authentication using `verify_api_key()`.

### PoC 2 – Authenticated API Access

**Objective:** Verify that legitimate requests can retrieve evidence records.

**Test vector:**

```powershell
$headers = @{
    "X-DARKTRACE-API-KEY" = "<YOUR_LOCAL_API_KEY>"
}

Invoke-RestMethod `
  -Uri "http://localhost:8000/evidence/" `
  -Method Get `
  -Headers $headers
```

**Expected result:** Request succeeds with a valid API key.

**Observed result:** Existing evidence records were returned.

**Defensive mechanism:** API key verification using `hmac.compare_digest()`.

*The actual API key is not included in this document.*

### PoC 3 – Production Diagnostic Restriction

**Objective:** Verify that diagnostic endpoints cannot be accessed in production mode.

**Test configuration:**

```text
DARKTRACE_ENV=production
```

**Test vectors:**

```powershell
Invoke-WebRequest http://localhost:8000/storage
Invoke-WebRequest http://localhost:8000/database
```

**Expected result:** HTTP 404 for both endpoints.

**Observed result:** Both endpoints returned HTTP 404.

**Defensive mechanism:** Environment-based access restriction using `require_development()`.

### PoC 4 – Localhost-Only Docker Binding

**Objective:** Reduce unnecessary external network exposure.

**Verification command:**

```powershell
docker compose ps
```

**Expected result:** Both services are bound to `127.0.0.1`.

**Observed result:** Backend and frontend localhost-only bindings verified.

**Defensive mechanism:** Docker Compose loopback port binding.

### PoC 5 – Dependency Vulnerability Remediation

**Objective:** Identify and remediate known frontend dependency vulnerabilities.

**Test command:**

```powershell
cd frontend
npm audit
```

**Initial finding:** An earlier audit identified a low-severity vulnerability affecting `minimatch`.

**Remediation:** Dependency updated to version `11.0.13`.

**Final result:** Zero vulnerabilities reported by `npm audit`.

## 6. Limitations

The Workload 1 security assessment establishes baseline controls. It is not a comprehensive penetration test.

The following areas are outside the completed Workload 1 testing scope:

- CSV parser security validation.
- File upload restrictions.
- Path traversal testing.
- SQL injection testing.
- Importer resource exhaustion testing.
- AI/RAG prompt injection testing.
- Comprehensive dynamic penetration testing.

These are not recorded as passed tests because they have not been performed during this workload.

## 7. Conclusion

Workload 1 successfully completed the analysis of three FTK Imager CSV exports and established an initial security baseline for DARKTRACE.

The completed work demonstrates:

- Analysis of 87,558 exported records across three CSV files.
- Identification of hash formats, repeated hashes and special forensic entries.
- API authentication and access restriction.
- Production diagnostic endpoint restriction.
- Localhost-only Docker port binding.
- Dependency vulnerability remediation.
- Git protection for environment secrets and local forensic data.

The completed test cases and PoC demonstrations provide evidence of the baseline security controls implemented during Workload 1.

**Assessment evidence:** Baseline security controls, documented test cases, test data analysis, PoC test vectors and defensive mechanisms.