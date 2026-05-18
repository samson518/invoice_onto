import base64
import logging

import httpx
from deepagents.backends.protocol import (
    EditResult,
    ExecuteResponse,
    FileData,
    FileDownloadResponse,
    FileInfo,
    FileUploadResponse,
    GlobResult,
    GrepMatch,
    GrepResult,
    LsResult,
    ReadResult,
    SandboxBackendProtocol,
    WriteResult,
)

from agent.sandbox.exceptions import SandboxAuthError, SandboxError

logger = logging.getLogger(__name__)

# httpx.Client 的单次请求超时（秒），用于 ls/read/write 等快速文件操作
_HTTP_TIMEOUT = 10.0

# sandbox-agent 端 execute 的默认命令超时（秒），与 handlers.py 保持一致
_EXECUTE_DEFAULT_TIMEOUT = 300

# HTTP 超时相对于命令执行超时的余量（秒），覆盖 sandbox-agent 进程清理、网络延迟
_EXECUTE_HTTP_MARGIN = 10


def _to_file_info(e: dict) -> FileInfo:
    fields: dict = {"path": e["path"]}
    if "is_dir" in e:
        fields["is_dir"] = e["is_dir"]
    if "size" in e and e["size"] is not None:
        fields["size"] = e["size"]
    if "modified_at" in e:
        fields["modified_at"] = e["modified_at"]
    return FileInfo(**fields)


_UNSET = object()


class DockerSandboxBackend(SandboxBackendProtocol):
    def __init__(self, addr: str, secret: str, sandbox_id: str):
        self._addr = addr
        self._secret = secret
        self._sandbox_id = sandbox_id
        self._base_url = f"http://{addr}" if ":" in addr else f"http://{addr}:8080"
        self._headers = {
            "Authorization": f"Bearer {secret}",
            "Content-Type": "application/json",
        }
        self._client: httpx.Client | None = None

    @property
    def id(self) -> str:
        return self._sandbox_id

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def _get_client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(timeout=_HTTP_TIMEOUT)
        return self._client

    def _post(
        self, path: str, json_data: dict | None = None, *, timeout= _UNSET
    ) -> dict:
        """发送 POST 请求到 sandbox-agent。

        同步阻塞方法，由 BackendProtocol 的同步方法（ls/read/write 等）调用，
        框架通过 asyncio.to_thread 包装。不应在此方法中做同步重试（time.sleep），
        因为会阻塞线程池 worker。

        Args:
            timeout: 单次请求的 HTTP 超时（秒）。
                不传时使用客户端默认超时（_HTTP_TIMEOUT=10s）。
                显式传入时覆盖客户端默认值。
        """
        client = self._get_client()
        post_kwargs: dict = {"timeout": timeout} if timeout is not _UNSET else {}
        try:
            resp = client.post(
                f"{self._base_url}{path}",
                headers=self._headers,
                json=json_data or {},
                **post_kwargs,
            )
            if resp.status_code == 403:
                raise SandboxAuthError("Sandbox auth failed")
            resp.raise_for_status()
            return resp.json()
        except httpx.ConnectError as e:
            raise SandboxError(f"Cannot connect to sandbox at {self._addr}") from e
        except httpx.TimeoutException as e:
            raise SandboxError(f"Sandbox request timed out: {path}") from e
        except httpx.ReadError as e:
            raise SandboxError(f"Sandbox connection reset: {path}") from e
        except httpx.HTTPStatusError as e:
            raise SandboxError(
                f"Sandbox returned {e.response.status_code}: {e.response.text[:200]}"
            ) from e

    def execute(self, command: str, *, timeout: int | None = None) -> ExecuteResponse:
        cmd_timeout = timeout if timeout is not None else _EXECUTE_DEFAULT_TIMEOUT
        http_timeout = cmd_timeout + _EXECUTE_HTTP_MARGIN
        data = self._post(
            "/execute",
            {"command": command, "timeout": timeout},
            timeout=http_timeout,
        )
        return ExecuteResponse(
            output=data["output"],
            exit_code=data.get("exit_code"),
            truncated=data.get("truncated", False),
        )

    def ls(self, path: str) -> LsResult:
        data = self._post("/ls", {"path": path})
        return LsResult(entries=[_to_file_info(e) for e in data.get("entries", [])])

    def read(self, file_path: str, offset: int = 0, limit: int = 2000) -> ReadResult:
        data = self._post(
            "/read", {"file_path": file_path, "offset": offset, "limit": limit}
        )
        if "error" in data:
            return ReadResult(error=data["error"])
        fd: dict = {"content": data["content"], "encoding": data.get("encoding", "utf-8")}
        if "created_at" in data and data["created_at"] is not None:
            fd["created_at"] = data["created_at"]
        if "modified_at" in data and data["modified_at"] is not None:
            fd["modified_at"] = data["modified_at"]
        return ReadResult(file_data=FileData(**fd))

    def write(self, file_path: str, content: str) -> WriteResult:
        data = self._post("/write", {"file_path": file_path, "content": content})
        if "error" in data:
            return WriteResult(error=data["error"])
        return WriteResult(path=data.get("path", file_path))

    def edit(
        self,
        file_path: str,
        old_string: str,
        new_string: str,
        replace_all: bool = False,
    ) -> EditResult:
        data = self._post(
            "/edit",
            {
                "file_path": file_path,
                "old_string": old_string,
                "new_string": new_string,
                "replace_all": replace_all,
            },
        )
        if "error" in data:
            return EditResult(error=data["error"])
        return EditResult(path=file_path, occurrences=data.get("count", 1))

    def grep(
        self,
        pattern: str,
        path: str | None = None,
        glob: str | None = None,
    ) -> GrepResult:
        data = self._post("/grep", {"pattern": pattern, "path": path, "glob": glob})
        if "error" in data:
            return GrepResult(error=data["error"])
        matches = [
            GrepMatch(path=m["path"], line=m["line"], text=m["text"])
            for m in data.get("matches", [])
        ]
        return GrepResult(matches=matches)

    def glob(self, pattern: str, path: str = "/") -> GlobResult:
        data = self._post("/glob", {"pattern": pattern, "path": path})
        if "error" in data:
            return GlobResult(error=data["error"])
        return GlobResult(matches=[_to_file_info(m) for m in data.get("matches", [])])

    def upload_files(self, files: list[tuple[str, bytes]]) -> list[FileUploadResponse]:
        client = self._get_client()
        multipart_files = [
            (f"file{i}", (path, content)) for i, (path, content) in enumerate(files)
        ]
        try:
            resp = client.post(
                f"{self._base_url}/upload",
                headers={"Authorization": f"Bearer {self._secret}"},
                files=multipart_files,
            )
            if resp.status_code == 403:
                raise SandboxAuthError("Sandbox auth failed")
            resp.raise_for_status()
            data = resp.json()
        except httpx.ConnectError as e:
            raise SandboxError(f"Cannot connect to sandbox at {self._addr}") from e
        except httpx.TimeoutException as e:
            raise SandboxError("Sandbox request timed out: /upload") from e
        except httpx.ReadError as e:
            raise SandboxError(f"Sandbox connection reset: /upload") from e
        except httpx.HTTPStatusError as e:
            raise SandboxError(
                f"Sandbox returned {e.response.status_code}: {e.response.text[:200]}"
            ) from e
        return [FileUploadResponse(path=r["path"], error=r.get("error")) for r in data]

    def download_files(self, paths: list[str]) -> list[FileDownloadResponse]:
        results = []
        client = self._get_client()
        for p in paths:
            try:
                resp = client.get(
                    f"{self._base_url}/download-file",
                    params={"path": p},
                    headers={"Authorization": f"Bearer {self._secret}"},
                )
                if resp.status_code == 404:
                    results.append(
                        FileDownloadResponse(path=p, content=None, error="file_not_found")
                    )
                else:
                    resp.raise_for_status()
                    data = resp.json()
                    content = (
                        base64.b64decode(data["content_b64"])
                        if data.get("content_b64")
                        else None
                    )
                    results.append(FileDownloadResponse(path=p, content=content))
            except httpx.ConnectError as e:
                raise SandboxError(f"Cannot connect to sandbox at {self._addr}") from e
            except httpx.TimeoutException as e:
                raise SandboxError("Sandbox request timed out: /download-file") from e
            except httpx.ReadError as e:
                raise SandboxError(f"Sandbox connection reset: /download-file") from e
            except httpx.HTTPStatusError as e:
                results.append(
                    FileDownloadResponse(
                        path=p,
                        content=None,
                        error=f"HTTP {e.response.status_code}: {e.response.text[:100]}",
                    )
                )
            except Exception as e:
                results.append(FileDownloadResponse(path=p, content=None, error=str(e)))
        return results
