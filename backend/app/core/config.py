
import os
from pathlib import Path

# Persistent data directories
DATA_ROOT = Path(
    os.getenv("DARKTRACE_DATA_ROOT", "/app/data")
)

EVIDENCE_ROOT = Path(
    os.getenv(
        "DARKTRACE_EVIDENCE_ROOT",
        str(DATA_ROOT / "evidence")
    )
)

CHROMA_ROOT = Path(
    os.getenv(
        "DARKTRACE_CHROMA_ROOT",
        str(DATA_ROOT / "chroma")
    )
)

# Primary database
DATABASE_URL = os.getenv(
    "DARKTRACE_DATABASE_URL",
    f"sqlite:///{DATA_ROOT / 'darktrace.db'}"
)


def initialise_storage():
    """Create required persistent storage directories."""

    DATA_ROOT.mkdir(parents=True, exist_ok=True)
    EVIDENCE_ROOT.mkdir(parents=True, exist_ok=True)
    CHROMA_ROOT.mkdir(parents=True, exist_ok=True)
