
from fastapi import FastAPI

app = FastAPI(
    title="DARKTRACE API",
    description="Local AI-Powered Digital Forensics Assistant",
    version="0.1.0"
)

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
