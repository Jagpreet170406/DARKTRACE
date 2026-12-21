
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.core.config import MAX_UPLOAD_SIZE_BYTES
from app.core.security import verify_api_key
from app.services.magika.analyzer import analyse_file


router = APIRouter(
    prefix="/magika",
    tags=["Magika"],
    dependencies=[Depends(verify_api_key)],
)


@router.post("/analyze")
async def analyze_files(
    files: list[UploadFile] = File(...),
):
    """
    Analyse uploaded files using local Magika content detection.

    Files are analysed individually and are not permanently stored.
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

            try:
                uploaded_file.file.seek(0)

                result = analyse_file(
                    file_stream=uploaded_file.file,
                    filename=filename,
                    max_bytes=MAX_UPLOAD_SIZE_BYTES,
                )

                results.append(result)

            except ValueError as exc:
                if "maximum upload size" in str(exc):
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"{filename} exceeds the maximum upload size.",
                    ) from exc

                results.append({
                    "filename": filename,
                    "status": "error",
                    "error": "File analysis failed.",
                })

            except Exception:
                results.append({
                    "filename": filename,
                    "status": "error",
                    "error": "File analysis failed.",
                })

            finally:
                await uploaded_file.close()

    finally:
        # Ensure remaining uploads are closed if processing stops early.
        for uploaded_file in files:
            if not uploaded_file.file.closed:
                await uploaded_file.close()

    return {
        "total_files": len(results),
        "results": results,
    }
