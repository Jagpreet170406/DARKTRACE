# DARKTRACE – Workload 6: FTK Triage & YARA Rule Integration

**Module:** FTK Imager Analysis  
**Workload:** W6 – FTK Triage & YARA Rules  
**Project:** DARKTRACE – Local AI-Powered Digital Forensics Assistant  
**Status:** Implementation and functional verification completed; additional edge-case testing may be required.

---

## 1. Objective

Workload 6 focuses on improving the FTK Imager analysis workflow through automated artifact triage and YARA-based pattern detection.

The objectives are to:

1. Classify imported FTK artifacts to help investigators prioritise relevant files.
2. Provide file categorisation and investigation recommendations.
3. Identify potentially suspicious file metadata and timestamp anomalies.
4. Support efficient artifact filtering, searching and pagination.
5. Cache derived triage information to improve performance.
6. Integrate YARA rule management and file scanning into the existing FTK interface.
7. Display YARA findings in a structured, investigator-friendly format.

The objective is to reduce manual review effort while keeping investigators responsible for interpreting forensic findings.

## 2. FTK Artifact Triage

### 2.1 Overview

The FTK triage component processes artifact records imported from FTK Imager exports and provides additional information to help investigators prioritise their examination.

Rather than requiring investigators to manually inspect every imported record, DARKTRACE provides categorisation, recommendations and filtering capabilities.

Triage results are intended to support investigation decisions and do not independently establish malicious activity.

### 2.2 Triage processing workflow

1. Investigator imports FTK Imager artifact data.
2. DARKTRACE retrieves the imported artifact records.
3. The triage processing logic derives relevant classification information.
4. Derived triage information is stored in the local SQLite database.
5. The frontend retrieves the cached information.
6. Investigators filter, search and paginate through the results.
7. Investigators review relevant artifacts and decide which files require further examination.

### 2.3 Triage classification areas

The triage workflow considers the following areas:

| Classification area | Purpose |
|---|---|
| File extension | Identifies the file type category using the filename extension. |
| File category | Groups artifacts into meaningful categories for investigation. |
| Allocation status | Distinguishes identifiable allocated, deleted and special filesystem entries where source information supports the classification. |
| File metadata | Provides relevant information for further investigation. |
| Timestamp information | Supports identification of potentially anomalous MACB timestamps. |
| Investigation recommendation | Helps investigators prioritise artifacts for manual examination. |

Classifications derived from filenames and exported metadata are investigative indicators. They must not be treated as definitive conclusions about file contents.

### 2.4 File extension classification

File extensions provide an initial indication of the type of artifact being examined.

The triage workflow supports categorising files using their extensions and identifying files that do not have a recognised extension.

Important cases include:

- Recognised file extensions.
- Unknown or unsupported extensions.
- Extensionless files.
- Files whose actual contents may not correspond to their filename extension.

An extension alone cannot reliably establish the actual content of a file. Google Magika provides an additional content-based verification mechanism.

### 2.5 Allocation status

Allocation information helps investigators distinguish ordinary filesystem files from entries associated with deleted or special filesystem areas.

The original FTK path information must remain available for traceability.

Important considerations:

- Deleted-file indicators should not automatically be interpreted as proof of successful file recovery.
- Unallocated-space entries are not ordinary allocated filesystem files.
- Special entries such as orphan records, filesystem slack and metadata entries should not automatically be classified as ordinary user files.
- Uncertain classifications should remain distinguishable from confirmed source information.

### 2.6 MACB timestamp anomaly checks

MACB refers to four common filesystem timestamps:

| Timestamp | Meaning |
|---|---|
| Modified (M) | Time file content was last modified. |
| Accessed (A) | Time file was last accessed, where recorded. |
| Changed (C) | Time filesystem metadata was last changed. |
| Birth (B) | File creation time, where supported by the filesystem and export. |

Timestamp information can help investigators identify inconsistencies requiring further examination.

Examples of investigative checks include:

- Missing timestamp values.
- Unexpected timestamp ordering.
- Timestamps that appear inconsistent with other available artifact information.
- Potentially unusual relationships between creation, modification and metadata-change times.

Timestamp anomalies are not proof of timestomping or malicious manipulation. Filesystem behaviour, time zones, clock differences and collection methods must be considered.

### 2.7 Investigation recommendations

Triage recommendations help investigators decide which artifacts deserve further attention.

The recommendation system is intended to prioritise review, not automatically declare a file malicious.

Investigators should correlate recommendations with:

- File paths.
- File extensions.
- Allocation status.
- Hash values.
- Timestamp information.
- Magika results.
- YARA findings.
- Other forensic artifacts.

### 2.8 Database caching and performance optimisation

Previously derived triage information was cached in SQLite to avoid repeatedly calculating classification information for large artifact collections.

The implementation includes:

- Cached triage fields.
- A database schema migration.
- SQL-backed filtering.
- Search and pagination support.
- Database indexes for relevant query operations.

This reduces unnecessary repeated processing when investigators navigate through large artifact collections.

#### Migration verification

The triage migration was tested against a copy of the existing database before being applied to the live database.

Live database verification:

| Verification | Result |
|---|---|
| Imported artifact records | 350,074 |
| Migration version | 1 |
| Missing extension-status values | 0 |
| SQLite integrity check | `ok` |
| Migration version recorded | Yes |

A separate migration test also confirmed that:

- All 350,074 artifact records were retained.
- Original forensic source fields remained unchanged.
- The migration could be rerun safely.
- Required indexes were present.

Fields compared during the source-preservation verification included:

- `id`
- `evidence_id`
- `md5`
- `sha1`
- `file_path`
- `source_row_number`

The migration did not require deleting or re-importing the original forensic artifact records.

## 3. Google Magika Integration

Google Magika provides content-based file identification within the existing FTK analysis workflow.

It complements extension-based triage by examining file contents rather than relying exclusively on filenames.

The integration:

1. Accepts uploaded files through the Magika interface.
2. Analyses their contents locally.
3. Compares detected file types against filename extensions.
4. Displays potential extension mismatches.
5. Provides additional investigative information for manual review.

Magika results are not automatically treated as proof of malicious activity.

The existing Magika implementation and its W5 verification are documented separately in:

`docs/ftk/Magika_Integration.md`

## 4. YARA Rule Integration

### 4.1 Overview

YARA is integrated into the existing FTK Imager analysis interface.

It allows investigators to upload detection rules and scan selected exported files for patterns defined by those rules.

The implementation uses `yara-python` and performs scanning through the local DARKTRACE backend.

Dependency:

`yara-python==4.5.4`

YARA is used as a deterministic pattern-matching mechanism. A match is an investigative indicator, not proof that a file is malicious.

### 4.2 YARA processing workflow

1. Investigator opens the FTK Imager Analysis panel.
2. Investigator uploads a `.yar` or `.yara` rule.
3. Backend validates the uploaded rule.
4. Valid rules are stored in the local YARA rule library.
5. The frontend retrieves the available rule list.
6. Investigator selects exported evidence files for scanning.
7. Backend scans the uploaded files against the available rules.
8. Structured results are returned to the frontend.
9. DARKTRACE displays matching rules, metadata, tags and matched-string information.

The YARA interface is part of the existing FTK workflow rather than a separate navigation module.

### 4.3 Rule management

YARA rules are stored locally under:

`DATA_ROOT/yara/rules`

Supported extensions:

- `.yar`
- `.yara`

Rule validation and management controls include:

| Control | Behaviour |
|---|---|
| File extension validation | Only supported YARA rule extensions are accepted. |
| Rule size limit | Maximum rule upload size is 1 MiB. |
| UTF-8 validation | Invalid UTF-8 rule content is rejected. |
| Rule compilation | Invalid YARA syntax or compilation errors are rejected. |
| Duplicate handling | Duplicate rule filenames are rejected. |
| Rule listing | Available rules can be retrieved through the API. |

Rule upload outcomes include:

| Condition | Expected HTTP status |
|---|---:|
| Successful rule upload | 200 |
| Invalid YARA rule | 400 |
| Invalid UTF-8 content | 400 |
| Duplicate rule filename | 409 |
| Rule exceeds size limit | 413 |

### 4.4 YARA API endpoints

All YARA API routes use the existing DARKTRACE API-key authentication mechanism.

Required header:

`X-DARKTRACE-API-KEY: <configured-api-key>`

#### GET `/yara/health`

Checks whether the YARA engine is available.

The response includes:

- Engine availability.
- Engine name.
- Installed YARA version.
- Number of available rules.

#### GET `/yara/rules`

Returns the currently installed rules.

The response includes:

- Total rule count.
- Rule filenames.
- Rule file sizes.

#### POST `/yara/rules`

Uploads and validates a YARA rule.

Request format: multipart form-data using the `file` field.

#### POST `/yara/scan`

Scans one or more uploaded files against the available rules.

Request format: multipart form-data using repeated `files` fields.

The scanner enforces a maximum file size of 100 MiB per file and uses a 30-second scan timeout.

The scan operates on uploaded exported files. It does not automatically extract files from FTK CSV paths or scan an entire E01 image.

### 4.5 YARA scan results

The scanner returns structured results for each uploaded file.

The response includes:

| Field | Purpose |
|---|---|
| `filename` | Name of the scanned file. |
| `status` | Indicates whether the scan was processed successfully. |
| `scan_result` | Indicates `match` or `no_match`. |
| `match_count` | Number of matching rules. |
| `matches` | Details of matching YARA rules. |
| `rule` | Name of the matching rule. |
| `namespace` | YARA rule namespace. |
| `tags` | Tags associated with the rule. |
| `metadata` | Metadata defined in the YARA rule. |
| `matched_strings` | Details of matched string identifiers and locations. |
| `interpretation` | Investigative warning explaining the meaning of a YARA match. |

### 4.6 Human-readable metadata display

YARA metadata is returned as structured data by the backend.

The frontend converts metadata into individual readable fields rather than displaying the raw JSON representation.

Example:

**Rule Metadata**

| Field | Value |
|---|---|
| Description | Harmless test rule for validating DARKTRACE YARA scanning |
| Author | DARKTRACE test |
| Purpose | UI and scan pipeline verification only |
| Severity | Informational |

The frontend dynamically renders metadata entries, allowing additional metadata fields to be displayed without requiring a separate frontend change for each field.

API-derived values are HTML-escaped before rendering.

### 4.7 Matched-string information

When a rule matches, DARKTRACE displays relevant matched-string information.

| Field | Description |
|---|---|
| Identifier | YARA string identifier. |
| Offset | Position of the matched string within the file. |
| Length | Length of the matched data. |

This allows investigators to understand which pattern triggered a rule and where the match occurred.

### 4.8 YARA interpretation and limitations

A YARA match means that a defined pattern was detected.

It does not independently establish:

- That a file is malware.
- That the file was executed.
- That an attacker created the file.
- That the file caused a security incident.
- That the entire evidence image is compromised.

Rules may produce false positives or false negatives depending on their patterns and the files being scanned.

Investigators should correlate YARA results with other evidence, including hashes, file metadata, Magika identification and relevant forensic artifacts.

## 5. Test Environment

| Item | Configuration |
|---|---|
| Project | DARKTRACE |
| Workload | W6 – FTK Triage & YARA Rules |
| Backend | FastAPI |
| Frontend | React + Vite |
| Database | Local SQLite |
| FTK source | NIST CFReDS Data Leakage / Mr. Informant dataset |
| YARA engine | yara-python 4.5.4 |
| Magika | 1.0.3 |
| YARA rule format | `.yar`, `.yara` |
| Rule upload limit | 1 MiB |
| YARA scan file limit | 100 MiB per file |
| YARA scan timeout | 30 seconds |

## 6. FTK Triage Verification

### 6.1 Database migration and preservation

| Test ID | Test Description | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| W6-FTK-01 | Apply triage schema migration to a test database copy. | Existing artifact records remain intact. | 350,074 records retained. | PASS |
| W6-FTK-02 | Verify original forensic source fields after migration. | Original source values remain unchanged. | All compared source fields remained unchanged. | PASS |
| W6-FTK-03 | Verify migration version tracking. | Migration version is recorded. | Version 1 recorded. | PASS |
| W6-FTK-04 | Verify migration can be rerun safely. | No duplicate migration or data loss. | Rerun verification succeeded. | PASS |
| W6-FTK-05 | Check SQLite database integrity. | Integrity check returns `ok`. | `ok` returned. | PASS |
| W6-FTK-06 | Verify cached extension-status values. | Existing artifact records have derived extension-status information. | Missing values: 0. | PASS |

### 6.2 Frontend triage verification

| Test ID | Test Description | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| W6-FTK-07 | Open the FTK Imager analysis page after migration. | Existing imported evidence and triage results are displayed. | Page loaded and results appeared. | PASS |
| W6-FTK-08 | Use triage category filters. | Results are filtered according to the selected category. | Category filtering worked. | PASS |
| W6-FTK-09 | Use recommendation filters. | Results are filtered according to the selected recommendation. | Recommendation filtering worked. | PASS |
| W6-FTK-10 | Search for an artifact by filename. | Matching artifacts are returned. | Filename search worked. | PASS |
| W6-FTK-11 | Navigate through result pages. | Pagination displays the appropriate result sets. | Pagination worked. | PASS |
| W6-FTK-12 | Navigate through the large artifact collection. | Cached results load without repeatedly processing all artifact records. | Results loaded faster after caching. | PASS |

## 7. YARA Verification

### 7.1 Positive detection test

A harmless YARA test rule was created to detect a unique text marker.

**Test rule:** `darktrace_test_marker.yar`

**Rule name:** `DARKTRACE_Test_Marker`

**Test marker:**

`DARKTRACE_YARA_TEST_MARKER_2026`

A text file named `yara_test.txt` was created containing the marker.

| Test ID | Test Description | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| W6-YARA-01 | Upload the harmless `.yar` rule. | Rule is accepted and added to the local library. | Rule uploaded successfully. | PASS |
| W6-YARA-02 | Scan `yara_test.txt`. | The test rule detects the marker. | One matching rule detected. | PASS |
| W6-YARA-03 | Inspect the matching rule information. | Rule name and namespace are displayed. | `DARKTRACE_Test_Marker` and its namespace displayed. | PASS |
| W6-YARA-04 | Inspect matched-string details. | Identifier, offset and length are displayed. | `$marker`, offset `0`, length `31`. | PASS |
| W6-YARA-05 | Inspect YARA metadata. | Metadata is displayed in readable fields. | Description, author, purpose and severity displayed individually. | PASS |

**Observed positive detection:**

- File: `yara_test.txt`
- Result: Match detected
- Matching rules: 1
- Rule: `DARKTRACE_Test_Marker`
- Identifier: `$marker`
- Offset: 0
- Length: 31

### 7.2 Negative detection test

A second harmless text file was created without the test marker.

**Test file:** `yara_no_match_test.txt`

**Test content:**

`Nothing suspicious here. DARKTRACE negative test.`

| Test ID | Test Description | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| W6-YARA-06 | Scan a file without the test marker. | No YARA rule matches. | No match reported. | PASS |

This confirms that the test rule does not automatically match every uploaded file.

### 7.3 Frontend build verification

| Test ID | Test Description | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| W6-YARA-07 | Build the frontend after YARA integration. | Vite production build completes successfully. | 17 modules transformed; build completed successfully. | PASS |
| W6-YARA-08 | Build the frontend after metadata display improvement. | No JSX or JavaScript build errors. | Build completed successfully. | PASS |

Latest build output:

```text
vite v8.4.0 building client environment for production...
✓ 17 modules transformed.
dist/index.html                   0.45 kB
dist/assets/index-BK4dl_bb.css   11.90 kB
dist/assets/index-tPVRVtSb.js   289.85 kB

✓ built in 379ms
```

## 8. Backend Regression Verification

The backend regression suite was previously executed after the triage migration and YARA backend integration.

Command:

```powershell
python -m pytest .\backend\tests -v
```

Recorded result:

```text
179 passed, 1 warning in 5.31s
```

The warning concerned the Starlette/httpx test-client deprecation.

No test failures were reported.

This result is the recorded backend regression baseline; the frontend metadata-display change was subsequently verified through a separate successful Vite build.

## 9. Security Considerations

The FTK triage and YARA workflows operate within DARKTRACE's local backend architecture.

Security and forensic considerations include:

- Preserve original imported forensic source values.
- Do not modify original FTK export files.
- Keep derived triage information distinguishable from original source information.
- Require API-key authentication for YARA API operations.
- Validate uploaded YARA rule extensions and contents.
- Enforce rule upload and scan file-size limits.
- Apply a YARA scan timeout.
- Escape API-derived values before rendering them in the frontend.
- Treat YARA matches as indicators rather than proof of maliciousness.
- Do not execute uploaded files as part of YARA scanning.
- Scan exported files rather than treating CSV paths as accessible evidence files.
- Preserve investigator oversight when interpreting triage and YARA findings.

The local architecture reduces the need to send sensitive forensic evidence to external AI services for these deterministic analysis operations.

## 10. Known Limitations and Future Improvements

1. Triage recommendations are intended to assist investigators and should not replace manual forensic examination.
2. File extension classification cannot establish actual file contents by itself.
3. Timestamp anomalies require contextual interpretation.
4. Magika and YARA analyse uploaded exported files; they do not automatically extract files from E01 images.
5. YARA rule quality determines detection coverage and may result in false positives or false negatives.
6. YARA metadata describes the rule and does not independently establish file severity.
7. Aggregate HTTP request-body limits should be considered in addition to per-file upload limits.
8. Additional automated edge-case tests should cover malformed rules, duplicate uploads, oversized files, invalid file formats and scan timeout behaviour.
9. Further testing should cover unusual timestamp combinations, unknown extensions and special filesystem entries.

## 11. Overall Test Summary

| Test Category | Documented Cases | Passed | Failed |
|---|---:|---:|---:|
| FTK triage and migration | 12 | 12 | 0 |
| YARA rule and scan workflow | 6 | 6 | 0 |
| YARA frontend build | 2 | 2 | 0 |
| **Total** | **20** | **20** | **0** |

**Backend regression baseline:** 179 passed, 1 warning.

The documented FTK and YARA checks include migration verification, frontend functional checks and the positive and negative YARA demonstrations. The table does not represent 20 independent automated pytest cases.

## 12. Conclusion

Workload 6 improved DARKTRACE's FTK analysis workflow through cached artifact triage, database-backed filtering, and YARA rule integration.

The FTK triage migration preserved all 350,074 existing artifact records and passed database integrity verification. Frontend category filters, recommendation filters, filename search and pagination were also verified.

The YARA integration successfully uploaded a harmless test rule, detected its intended marker, displayed matching-string information and rendered rule metadata in a human-readable format.

A negative test also confirmed that a file without the marker returned a no-match result.

The frontend production build completed successfully, and the recorded backend regression suite reported 179 passing tests.

These improvements provide investigators with more efficient artifact review and an additional deterministic detection mechanism while retaining investigator oversight and the original forensic source information.
