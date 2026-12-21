
# DARKTRACE – Google Magika Integration

## 1. Overview

DARKTRACE integrates Google Magika as a local file-type identification component within the FTK Imager Analysis module.

Magika analyses the actual contents of uploaded files to identify their file types instead of relying solely on filename extensions.

The component compares the detected file type against the file's existing extension and flags potential mismatches. This helps investigators identify suspiciously renamed files during digital forensic examination.

**Objective:** Identify file content types, detect potential extension spoofing, and provide investigators with additional forensic leads.

## 2. Integration Architecture

Magika is integrated into the existing FTK Imager panel rather than being implemented as a separate navigation module.

### Processing workflow

1. Investigator selects one or more files through the DARKTRACE frontend.
2. Frontend submits the files to the FastAPI backend.
3. Backend receives the uploaded files through the Magika API endpoint.
4. Each file is copied in chunks into a temporary working file.
5. Magika identifies the file type using its actual content.
6. Backend compares the detected valid extensions against the original filename extension.
7. Structured analysis results are returned to the frontend.
8. Frontend displays the detection results and highlights potential extension mismatches.
9. Temporary working files are deleted after processing.

### Components

| Component | Responsibility |
|---|---|
| `services/magika/analyzer.py` | Magika analysis and extension comparison |
| `routes/magika.py` | API endpoint and upload handling |
| `App.jsx` | Magika upload interface in the FTK panel |
| `app.js` | Upload request handling and result rendering |
| `backend/requirements.txt` | Magika dependency |

## 3. Magika Installation

The backend uses the Python Magika package.

Dependency:

```text
magika==1.0.3
```

The Magika model is initialised once when the analyser module is loaded and reused for subsequent file analyses.

This avoids repeatedly loading the model for every uploaded file.

## 4. API Endpoint

### POST `/magika/analyze`

Accepts one or more uploaded files for local file-type analysis.

**Authentication**

The endpoint uses the existing DARKTRACE API-key authentication mechanism.

Required header:

```text
X-DARKTRACE-API-KEY: <configured-api-key>
```

**Request format**

Multipart form-data with repeated `files` fields.

**Successful response example**

```json
{
  "total_files": 1,
  "results": [
    {
      "filename": "test_spoofed.exe",
      "status": "success",
      "detected_type": "Microsoft Word 2007+ document",
      "detected_label": "docx",
      "mime_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      "group": "document",
      "valid_extensions": [
        "docx",
        "docm"
      ],
      "actual_extension": "exe",
      "extension_matches": false,
      "mismatch": true,
      "confidence": 0.9999
    }
  ]
}
```

### Response fields

| Field | Description |
|---|---|
| `filename` | Original uploaded filename |
| `status` | Analysis status |
| `detected_type` | Human-readable detected file type |
| `detected_label` | Magika file-type label |
| `mime_type` | Detected MIME type |
| `group` | General file category |
| `valid_extensions` | Extensions supported by the detected type |
| `actual_extension` | Extension from the original filename |
| `extension_matches` | Whether the original extension is recognised |
| `mismatch` | Whether a mismatch was detected |
| `confidence` | Magika detection confidence |

### HTTP status handling

| Status | Meaning |
|---|---|
| 200 | Analysis request processed |
| 401 | Missing or invalid API key |
| 413 | File exceeds configured upload-size limit |
| 422 | Invalid request or missing required upload data |

Individual file-analysis failures are reported in the corresponding result rather than necessarily failing the entire batch.

## 5. Extension Mismatch Detection

The analyser extracts the original filename extension and compares it against the valid extensions returned by Magika.

Comparison is case-insensitive.

Example:

| Filename | Detected type | Valid extensions | Result |
|---|---|---|---|
| `googledrivesync.exe` | PE Windows executable | exe, dll | Match |
| `icloudsetup.exe` | PE Windows executable | exe, dll | Match |
| `document.docx` | Microsoft Word document | docx, docm | Match |
| `test_spoofed.exe` | Microsoft Word document | docx, docm | Mismatch |

When an extension mismatch is detected, DARKTRACE displays a warning asking the investigator to review the file as a potential extension spoofing case.

A mismatch is an investigative lead, not proof of malicious activity.

## 6. Local Processing and File Handling

Magika analysis is performed locally by the DARKTRACE backend.

The analyser:

- Copies uploaded content in 1 MiB chunks into a temporary file.
- Enforces the configured per-file upload-size limit.
- Uses Magika to identify the temporary file's content.
- Does not permanently store the uploaded files.
- Deletes temporary files in a `finally` block, including when analysis raises an exception.

The original FTK CSV importer remains unchanged.

The Magika analysis workflow is currently separate from the existing Evidence and Artifact database records. Analysis results are returned to the frontend and are not automatically persisted.

## 7. Security Considerations

The implementation includes the following controls:

- API-key authentication.
- Per-file upload-size enforcement.
- Temporary-file cleanup.
- Chunk-based copying instead of loading the entire file into application memory.
- Local processing without sending uploaded evidence to cloud-based AI services.
- HTML escaping of API-derived values before frontend rendering.

The application-level size limit does not replace an HTTP request-body limit at the reverse proxy or server layer. Additional request-level limits should be considered before production deployment.

Uploaded files are analysed as data and are not executed.

## 8. Limitations

1. Magika identifies file types but does not determine whether a file is malicious.
2. An extension mismatch does not automatically prove deliberate spoofing.
3. Detection confidence represents the model's prediction confidence, not certainty that a file is safe or malicious.
4. Files must be uploaded to the Magika interface separately; paths recorded inside FTK exports are not automatically extracted from forensic disk images.
5. Analysis results are not currently stored in the Evidence or Artifact database.
6. Per-file upload limits are enforced by the application, but aggregate multipart request limits require additional server-level controls.

Investigators should correlate Magika findings with other forensic evidence, including file hashes, timestamps, YARA results, and other available artefacts.

## 9. Verification

The integration was verified using four sample files exported from the NIST CFReDS Mr. Informant forensic image.

| Test file | Expected detection | Observed result |
|---|---|---|
| `googledrivesync.exe` | PE executable | Match |
| `icloudsetup.exe` | PE executable | Match |
| `Resignation_Letter_(Iaman_Informant).docx` | Word document | Match |
| `test_spoofed.exe` | Word document | Mismatch |

The spoofed test file was created by copying the Word document and renaming the copy with an `.exe` extension. The original file was preserved.

All four files were successfully analysed in one batch, with one extension mismatch and zero analysis errors.

Automated backend tests:

- Magika API tests: 4 passed.
- Magika analyser tests: 3 passed.
- Complete backend regression suite: 46 passed.

## 10. Conclusion

Google Magika has been integrated into the DARKTRACE FTK Imager Analysis panel.

The implementation supports local content-based file identification, extension mismatch detection, multiple-file uploads, API-key authentication, upload-size enforcement, and temporary-file cleanup.

It provides investigators with an additional method of identifying potentially suspicious file naming inconsistencies during digital forensic analysis.
