import asyncio
import base64
import os
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request, UploadFile, File
from pydantic import BaseModel

from sandbox_agent.auth import verify_request
from sandbox_agent.watchdog import touch

import logging

router = APIRouter()
logger = logging.getLogger("sandbox_agent.handlers")

WORKSPACE = os.environ.get("SANDBOX_WORKSPACE_DIR", "/workspace")
MAX_OUTPUT_BYTES = 100_000
RC_ADDR = os.environ.get("RCLONE_RC_ADDR", "127.0.0.1:5572")

logger.info("SANDBOX_WORKSPACE_DIR = %r", WORKSPACE)

# 白名单：API 只允许访问 WORKSPACE、/tmp 和 /skills（只读挂载）
_ALLOWED_PREFIXES = (WORKSPACE, "/tmp", "/skills") if not WORKSPACE.startswith("/tmp") else (WORKSPACE, "/skills")
logger.info("Allowed prefixes = %r", _ALLOWED_PREFIXES)


def _resolve(path: str) -> str:
    if not path or path == "/":
        return WORKSPACE
    if os.path.isabs(path):
        # 绝对路径直接使用，不拼接 WORKSPACE
        resolved = os.path.normpath(path)
    else:
        # 相对路径拼接到 WORKSPACE
        resolved = os.path.normpath(os.path.join(WORKSPACE, path))
    if not any(resolved == p or resolved.startswith(p + "/") for p in _ALLOWED_PREFIXES):
        raise HTTPException(status_code=400, detail="Access denied: path outside allowed directories")
    logger.debug("_resolve(%r) → %r", path, resolved)
    return resolved



def _iso_time(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat()


class ExecuteRequest(BaseModel):
    command: str
    timeout: int | None = None


class PathRequest(BaseModel):
    path: str = "/"


class ReadRequest(BaseModel):
    file_path: str
    offset: int = 0
    limit: int = 2000


class WriteRequest(BaseModel):
    file_path: str
    content: str


class EditRequest(BaseModel):
    file_path: str
    old_string: str
    new_string: str
    replace_all: bool = False


class GrepRequest(BaseModel):
    pattern: str
    path: str | None = None
    glob: str | None = None


class GlobRequest(BaseModel):
    pattern: str
    path: str = "/"


@router.get("/health")
async def health():
    return {"status": "ok"}


@router.post("/execute")
async def execute(body: ExecuteRequest, request: Request):
    verify_request(request)
    touch()
    timeout = body.timeout if body.timeout is not None else 300
    try:
        proc = await asyncio.create_subprocess_shell(
            body.command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            cwd=WORKSPACE,
        )
        if timeout > 0:
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        else:
            stdout, _ = await proc.communicate()
        output = stdout.decode("utf-8", errors="replace")
        truncated = len(output) > MAX_OUTPUT_BYTES
        if truncated:
            output = output[:MAX_OUTPUT_BYTES]
        return {"output": output, "exit_code": proc.returncode, "truncated": truncated}
    except asyncio.TimeoutError:
        proc.kill()
        return {
            "output": f"Command timed out after {timeout}s",
            "exit_code": 124,
            "truncated": False,
        }
    except Exception as e:
        return {"output": f"Error: {e}", "exit_code": 1, "truncated": False}


@router.post("/ls")
async def ls(body: PathRequest, request: Request):
    verify_request(request)
    touch()
    target = _resolve(body.path)
    entries = []
    try:
        with os.scandir(target) as it:
            for entry in it:
                try:
                    stat = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                is_dir = entry.is_dir(follow_symlinks=False)
                item = {
                    "path": f"{target.rstrip('/')}/{entry.name}",
                    "is_dir": is_dir,
                }
                if not is_dir:
                    item["size"] = stat.st_size
                item["modified_at"] = _iso_time(stat.st_mtime)
                entries.append(item)
    except FileNotFoundError:
        pass
    except PermissionError:
        pass
    return {"entries": entries}


@router.post("/read")
async def read(body: ReadRequest, request: Request):
    verify_request(request)
    touch()
    filepath = _resolve(body.file_path)
    if not os.path.isfile(filepath):
        return {"error": f"File not found: {body.file_path}"}
    stat = os.stat(filepath)
    created_at = _iso_time(stat.st_ctime)
    modified_at = _iso_time(stat.st_mtime)
    if os.path.getsize(filepath) == 0:
        return {"content": "", "encoding": "utf-8", "created_at": created_at, "modified_at": modified_at}
    try:
        with open(filepath, "rb") as f:
            raw = f.read()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return {"content": base64.b64encode(raw).decode(), "encoding": "base64", "created_at": created_at, "modified_at": modified_at}
        lines = text.split("\n")
        selected = lines[body.offset : body.offset + body.limit]
        numbered = []
        for i, line in enumerate(selected, start=body.offset + 1):
            numbered.append(f"{i:>6}\t{line}")
        content = "\n".join(numbered)
        return {"content": content, "encoding": "utf-8", "created_at": created_at, "modified_at": modified_at}
    except Exception as e:
        return {"error": str(e)}


@router.post("/write")
async def write(body: WriteRequest, request: Request):
    verify_request(request)
    touch()
    filepath = _resolve(body.file_path)
    if os.path.exists(filepath):
        return {"error": f"File already exists: {body.file_path}"}
    dirpath = os.path.dirname(filepath)
    try:
        os.makedirs(dirpath, exist_ok=True)
    except FileExistsError:
        pass
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(body.content)
    return {"path": body.file_path}


@router.post("/edit")
async def edit(body: EditRequest, request: Request):
    verify_request(request)
    touch()
    filepath = _resolve(body.file_path)
    if not os.path.isfile(filepath):
        return {"error": f"File not found: {body.file_path}"}
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            text = f.read()
    except UnicodeDecodeError:
        return {"error": "not_a_text_file"}
    count = text.count(body.old_string)
    if count == 0:
        return {"error": "string_not_found"}
    if count > 1 and not body.replace_all:
        return {"error": "multiple_occurrences", "count": count}
    result = (
        text.replace(body.old_string, body.new_string)
        if body.replace_all
        else text.replace(body.old_string, body.new_string, 1)
    )
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(result)
    return {"count": count}


@router.post("/grep")
async def grep(body: GrepRequest, request: Request):
    verify_request(request)
    touch()
    search_path = _resolve(body.path or "/")
    cmd = ["grep", "-rHnF"]
    if body.glob:
        cmd.append(f"--include={body.glob}")
    cmd.extend(["-e", body.pattern, search_path])
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=30)
        output = stdout.decode("utf-8", errors="replace").strip()
        if not output:
            return {"matches": []}
        matches = []
        for line in output.split("\n"):
            parts = line.split(":", 2)
            if len(parts) >= 3:
                matches.append(
                    {"path": parts[0], "line": int(parts[1]), "text": parts[2]}
                )
        return {"matches": matches}
    except Exception:
        return {"matches": []}


@router.post("/glob")
async def glob(body: GlobRequest, request: Request):
    verify_request(request)
    touch()
    search_root = _resolve(body.path)
    matches = []
    try:
        import fnmatch
        for root, dirs, files in os.walk(search_root):
            for name in files + dirs:
                if fnmatch.fnmatch(name, body.pattern):
                    full = os.path.join(root, name)
                    try:
                        st = os.stat(full)
                        is_dir = os.path.isdir(full)
                        item: dict = {"path": full, "is_dir": is_dir}
                        if not is_dir:
                            item["size"] = st.st_size
                        item["modified_at"] = _iso_time(st.st_mtime)
                        matches.append(item)
                    except OSError:
                        matches.append({"path": full, "is_dir": os.path.isdir(full)})
    except Exception:
        pass
    return {"matches": matches}


@router.post("/upload")
async def upload(request: Request, files: list[UploadFile] = File(...)):
    verify_request(request)
    touch()
    results = []
    for f in files:
        filepath = _resolve(f.filename or "")
        try:
            dirpath = os.path.dirname(filepath)
            try:
                os.makedirs(dirpath, exist_ok=True)
            except FileExistsError:
                pass
            content = await f.read()
            with open(filepath, "wb") as dest:
                dest.write(content)
            results.append({"path": f.filename, "error": None})
        except Exception as e:
            results.append({"path": f.filename, "error": str(e)})
    return results


@router.get("/download-file")
async def download_file(path: str, request: Request):
    verify_request(request)
    touch()
    filepath = _resolve(path)
    if not os.path.isfile(filepath):
        raise HTTPException(status_code=404, detail="file_not_found")
    try:
        with open(filepath, "rb") as f:
            content = f.read()
        return {"content_b64": base64.b64encode(content).decode()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/flush")
async def flush(request: Request):
    verify_request(request)
    touch()
    try:
        proc = await asyncio.create_subprocess_exec(
            "rclone",
            "rc",
            "vfs/refresh",
            "--rc-addr",
            RC_ADDR,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        await asyncio.wait_for(proc.communicate(), timeout=10)
        return {"status": "ok"}
    except Exception as e:
        return {"status": "error", "detail": str(e)}
