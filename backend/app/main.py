from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import (
    initialise_storage,
    DATA_ROOT,
    EVIDENCE_ROOT,
    CHROMA_ROOT,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialise persistent storage when backend starts
    initialise_storage()
    yield


app = FastAPI(
    title="DARKTRACE API",
    description="Local AI-Powered Digital Forensics Assistant",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/")
def root():
    return {"message": "DARKTRACE API is running"}


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/storage")
def storage_status():
    return {
        "data_root": str(DATA_ROOT),
        "evidence_root": str(EVIDENCE_ROOT),
        "chroma_root": str(CHROMA_ROOT),
        "storage_initialised": (
            DATA_ROOT.exists()
            and EVIDENCE_ROOT.exists()
            and CHROMA_ROOT.exists()
        ),
    }

