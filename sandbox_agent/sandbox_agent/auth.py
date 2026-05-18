import hmac
import os

from fastapi import HTTPException, Request

_SECRET = os.environ.get("SANDBOX_SECRET", "")


def verify_request(request: Request) -> None:
    authorization = request.headers.get("Authorization", "")
    token = authorization.removeprefix("Bearer ").strip()
    if not _SECRET or not hmac.compare_digest(token, _SECRET):
        raise HTTPException(status_code=403, detail="Forbidden")
