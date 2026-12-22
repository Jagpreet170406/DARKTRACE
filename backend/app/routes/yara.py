import tempfile
from pathlib import Path

import yara
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.core.config import MAX_UPLOAD_SIZE_BYTES
from app.core.security import verify_api_key
from app.services.yara.rule_manager import (
    MAX_RULE_SIZE_BYTES,
    YaraRuleError,
    list_rules,
    save_rule,
)
from app.services.yara.scanner import scan_file


router = APIRouter(
    prefix="/yara",
    tags=["YARA"],
    dependencies=[Depends(verify_api_key)],
)


@router.get("/health")
async def yara_health():
    """Check local YARA engine availability and installed rule count."""

    return {
        "status": "available",
        "engine": "yara-python",
        "version": yara.__version__,
        "rules_available": len(list_rules()),
    }


@router.get("/rules")
async def get_yara_rules():
    """List locally stored YARA rules."""

    rules = list_rules()

    return {
        "total_rules": len(rules),
        "rules": rules,
    }


@router.post("/rules", status_code=status.HTTP_201_CREATED)
async def upload_yara_rule(
    file: UploadFile = File(...),
):
    """Validate and save an uploaded YARA rule locally."""

    filename = file.filename or ""

    try:
        content = await file.read(MAX_RULE_SIZE_BYTES + 1)

        if len(content) > MAX_RULE_SIZE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="YARA rule exceeds the maximum size of 1 MiB.",
            )

        try:
            source = content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="YARA rule must be valid UTF-8 text.",
            ) from exc

        try:
            return save_rule(filename, source)

        except YaraRuleError as exc:
            message = str(exc)

            if "already exists" in message:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=message,
                ) from exc

            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=message,
            ) from exc

    finally:
        await file.close()


@router.post("/scan")
async def scan_uploaded_files(
    files: list[UploadFile] = File(...),
):
    """
    Scan uploaded files against local YARA rules.

    Files are temporarily written to disk for scanning and deleted
    immediately afterwards. They are not added to evidence storage.
    """

    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one file must be uploaded.",
        )

    results = []

    try:
        for uploaded_file in files:
            filename = uploaded_file.filename or "unnamed_file"
            temporary_path = None

            try:
                with tempfile.NamedTemporaryFile(
                    mode="wb",
                    prefix="darktrace-yara-",
                    suffix=".tmp",
                    delete=False,
                ) as temporary_file:
                    temporary_path = Path(temporary_file.name)
                    total_bytes = 0

                    while True:
                        chunk = await uploaded_file.read(1024 * 1024)

                        if not chunk:
                            break

                        total_bytes += len(chunk)

                        if total_bytes > MAX_UPLOAD_SIZE_BYTES:
                            raise HTTPException(
                                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                                detail=f"{filename} exceeds the maximum upload size.",
                            )

                        temporary_file.write(chunk)

                result = scan_file(temporary_path)
                result["filename"] = filename
                results.append(result)

            except HTTPException:
                raise

            except Exception:
                results.append({
                    "filename": filename,
                    "status": "error",
                    "error": "YARA scan failed.",
                })

            finally:
                if temporary_path is not None:
                    temporary_path.unlink(missing_ok=True)

                await uploaded_file.close()

    finally:
        for uploaded_file in files:
            if not uploaded_file.file.closed:
                await uploaded_file.close()

    return {
        "total_files": len(results),
        "results": results,
    }