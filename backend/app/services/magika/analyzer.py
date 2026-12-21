
import os
import tempfile
from pathlib import Path
from typing import BinaryIO

from magika import Magika


# Initialise Magika once and reuse the loaded model.
_magika = Magika()


def analyse_file(
    file_stream: BinaryIO,
    filename: str,
    max_bytes: int,
) -> dict:
    """
    Analyse a file's actual content using Magika.

    The uploaded file is copied in chunks to a temporary file.
    The original upload is not modified or permanently stored.
    """

    suffix = Path(filename).suffix
    temp_path = None
    total_bytes = 0

    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            suffix=suffix,
            delete=False,
        ) as temp_file:
            temp_path = temp_file.name

            while True:
                chunk = file_stream.read(1024 * 1024)

                if not chunk:
                    break

                total_bytes += len(chunk)

                if total_bytes > max_bytes:
                    raise ValueError(
                        "File exceeds the maximum upload size."
                    )

                temp_file.write(chunk)

        result = _magika.identify_path(temp_path)

        if not result.ok:
            return {
                "filename": filename,
                "status": "error",
                "error": "Magika could not identify this file.",
            }

        detected = result.output

        actual_extension = suffix.lower().lstrip(".")
        valid_extensions = [
            ext.lower().lstrip(".")
            for ext in detected.extensions
        ]

        extension_matches = (
            actual_extension in valid_extensions
            if actual_extension and valid_extensions
            else None
        )

        return {
            "filename": filename,
            "status": "success",
            "detected_type": detected.description,
            "detected_label": str(detected.label),
            "mime_type": detected.mime_type,
            "group": detected.group,
            "valid_extensions": valid_extensions,
            "actual_extension": actual_extension or None,
            "extension_matches": extension_matches,
            "mismatch": extension_matches is False,
            "confidence": round(result.score, 4),
        }

    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)
