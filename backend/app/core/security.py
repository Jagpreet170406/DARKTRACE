import hmac
import os

from fastapi import Header, HTTPException, status


def verify_api_key(
    x_darktrace_api_key: str | None = Header(default=None),
):
    expected_api_key = os.getenv("DARKTRACE_API_KEY")

    if not expected_api_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="API authentication is not configured",
        )

    if (
        x_darktrace_api_key is None
        or not hmac.compare_digest(
            x_darktrace_api_key,
            expected_api_key,
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    return True
