from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
import hmac
import os
import subprocess
import json

app = FastAPI()
SECRET = os.environ.get("SANDBOX_SECRET", "test-secret")
RC_ADDR = os.environ.get("RC_ADDR", "127.0.0.1:5572")
WORKSPACE = "/tmp/workspace"


def verify(authorization: str):
    token = authorization.removeprefix("Bearer ").strip()
    if not hmac.compare_digest(token, SECRET):
        raise HTTPException(status_code=403, detail="Forbidden")


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/ls")
async def ls(authorization: str = Header(...)):
    verify(authorization)
    path = WORKSPACE
    try:
        entries = sorted(os.listdir(path))
        return {"entries": entries}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.post("/write")
async def write(body: dict, authorization: str = Header(...)):
    verify(authorization)
    verify(authorization)
    filename = body.get("filename", "")
    content = body.get("content", "")
    if "/" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    filepath = os.path.join(WORKSPACE, filename)
    with open(filepath, "w") as f:
        f.write(content)
    return {"status": "ok", "path": filepath}


@app.post("/read")
async def read(body: dict, authorization: str = Header(...)):
    verify(authorization)
    filename = body.get("filename", "")
    if "/" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    filepath = os.path.join(WORKSPACE, filename)
    try:
        with open(filepath, "r") as f:
            content = f.read()
        return {"content": content}
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="File not found")


@app.post("/refresh-creds")
async def refresh_creds(body: dict, authorization: str = Header(...)):
    verify(authorization)
    ak = body.get("access_key_id")
    sk = body.get("secret_access_key")
    st = body.get("session_token")
    if not all([ak, sk, st]):
        raise HTTPException(status_code=400, detail="Missing credential fields")

    params = json.dumps({
        "access_key_id": ak,
        "secret_access_key": sk,
        "session_token": st,
    })

    r1 = subprocess.run(
        ["rclone", "rc", "config/update", f"name=sts-test",
         f"parameters={params}", "--rc-addr", RC_ADDR],
        capture_output=True, text=True,
    )

    r2 = subprocess.run(
        ["rclone", "rc", "fscache/clear", "--rc-addr", RC_ADDR],
        capture_output=True, text=True,
    )

    r3 = subprocess.run(
        ["rclone", "rc", "config/get", "name=sts-test", "--rc-addr", RC_ADDR],
        capture_output=True, text=True,
    )

    return {
        "config_update": r1.stdout.strip(),
        "fscache_clear": r2.stdout.strip(),
        "current_config": r3.stdout.strip(),
    }
