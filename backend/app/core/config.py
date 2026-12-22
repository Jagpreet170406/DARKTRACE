
import os
from pathlib import Path
from dotenv import load_dotenv

# Project root: DARKTRACE/
PROJECT_ROOT = Path(__file__).resolve().parents[3]

# Load project .env.
# Existing environment variables take precedence.
load_dotenv(PROJECT_ROOT / ".env", override=False)

# Persistent data directories
DEFAULT_DATA_ROOT = (
    Path("/app/data")
    if os.name != "nt"
    else PROJECT_ROOT / "data"
)

DATA_ROOT = Path(
    os.getenv("DARKTRACE_DATA_ROOT", str(DEFAULT_DATA_ROOT))
)

# Normalise Docker paths when running directly on Windows.
if os.name == "nt":
    normalised_data_root = str(DATA_ROOT).replace("\\", "/")

    if normalised_data_root.startswith("/app/"):
        DATA_ROOT = DEFAULT_DATA_ROOT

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

# Correct Docker-only storage paths for native Windows.
if os.name == "nt":
    normalised_evidence_root = str(EVIDENCE_ROOT).replace("\\", "/")
    normalised_chroma_root = str(CHROMA_ROOT).replace("\\", "/")

    if normalised_evidence_root.startswith("/app/"):
        EVIDENCE_ROOT = DATA_ROOT / "evidence"

    if normalised_chroma_root.startswith("/app/"):
        CHROMA_ROOT = DATA_ROOT / "chroma"

# Primary database
DATABASE_URL = os.getenv(
    "DARKTRACE_DATABASE_URL",
    f"sqlite:///{DATA_ROOT / 'darktrace.db'}"
)

# Correct Docker-only SQLite URL for native Windows.
if os.name == "nt":
    normalised_database_url = DATABASE_URL.replace("\\", "/")

    if normalised_database_url.startswith("sqlite:////app/"):
        DATABASE_URL = f"sqlite:///{DATA_ROOT / 'darktrace.db'}"

# FTK CSV upload limit (default: 100 MiB)
MAX_UPLOAD_SIZE_MB = int(
    os.getenv("DARKTRACE_MAX_UPLOAD_SIZE_MB", "100")
)

if MAX_UPLOAD_SIZE_MB <= 0:
    raise ValueError("DARKTRACE_MAX_UPLOAD_SIZE_MB must be greater than 0")

MAX_UPLOAD_SIZE_BYTES = MAX_UPLOAD_SIZE_MB * 1024 * 1024

def initialise_storage():
    """Create required persistent storage directories."""

    DATA_ROOT.mkdir(parents=True, exist_ok=True)
    EVIDENCE_ROOT.mkdir(parents=True, exist_ok=True)
    CHROMA_ROOT.mkdir(parents=True, exist_ok=True)
