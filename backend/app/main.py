from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from sqlalchemy import inspect, text

from app.routes.ftk import router as ftk_router
from app.routes.magika import router as magika_router
from app.routes.yara import router as yara_router
from app.routes.evidence import router as evidence_router
from app.routes.macb import router as macb_router
from app.routes.registry import router as registry_router
from app.routes.android import router as android_router
from app.routes.investigations import router as investigations_router
from app.routes.ai import router as ai_router

from app.core.config import (
    initialise_storage,
    DATA_ROOT,
    EVIDENCE_ROOT,
    CHROMA_ROOT,
)
from app.core.database import Base, engine
from app.core.triage_migration import migrate_artifact_triage_metadata
from app.core.investigation_migration import (
    migrate_investigation_index_status,
)
from app.core.macb_migration import migrate_macb_evidence_link
from app.services.ai.vector_store import close_client

# Import all models before create_all so SQLAlchemy registers their tables.
from app.models.evidence import Evidence  # noqa: F401
from app.models.artifact import Artifact  # noqa: F401
from app.models.registry_artifact import RegistryArtifact  # noqa: F401
from app.models.macb import (  # noqa: F401
    MACBImport,
    MACBArtifact,
    MACBFinding,
)
from app.models.android import (  # noqa: F401
    AndroidImport,
    AndroidArtifact,
)
from app.models.investigation import Investigation  # noqa: F401
from app.models.investigation_evidence import InvestigationEvidence  # noqa: F401


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialise_storage()

    Base.metadata.create_all(bind=engine)

    migrate_artifact_triage_metadata(engine)
    migrate_investigation_index_status(engine)
    migrate_macb_evidence_link(engine)

    try:
        yield
    finally:
        close_client()


app = FastAPI(
    title="DARKTRACE API",
    description="Local AI-Powered Digital Forensics Assistant",
    version="0.1.0",
    lifespan=lifespan,
)

# Register API routers.
app.include_router(evidence_router)
app.include_router(ftk_router)
app.include_router(magika_router)
app.include_router(yara_router)
app.include_router(macb_router)
app.include_router(registry_router)
app.include_router(android_router)
app.include_router(investigations_router)
app.include_router(ai_router)


@app.get("/")
def root():
    return {
        "message": "DARKTRACE API is running"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy"
    }


def require_development():
    import os

    if os.getenv("DARKTRACE_ENV", "development").lower() != "development":
        raise HTTPException(
            status_code=404,
            detail="Not found",
        )


@app.get("/storage")
def storage_status():
    require_development()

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


@app.get("/database")
def database_status():
    require_development()

    inspector = inspect(engine)

    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))

    return {
        "database_connected": True,
        "tables": inspector.get_table_names(),
    }
