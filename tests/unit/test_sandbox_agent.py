import os
import io

import pytest
from fastapi.testclient import TestClient

from sandbox_agent.app import app
import sandbox_agent.handlers as handlers

SECRET = "test-secret-abc"


@pytest.fixture(autouse=True)
def setup_workspace(tmp_path):
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("SANDBOX_SECRET", SECRET)
    monkeypatch.setenv("SANDBOX_TIMEOUT_SECONDS", "9999")
    # 直接赋值模块级变量，模拟环境变量初始化
    handlers.WORKSPACE = str(tmp_path)
    handlers._ALLOWED_PREFIXES = (str(tmp_path), "/tmp")
    import sandbox_agent.auth as auth_mod
    auth_mod._SECRET = SECRET
    yield
    handlers.WORKSPACE = str(tmp_path)
    handlers._ALLOWED_PREFIXES = (str(tmp_path), "/tmp")
    monkeypatch.undo()


@pytest.fixture
def client():
    return TestClient(app)


def _auth_headers():
    return {"Authorization": f"Bearer {SECRET}"}


class TestAuth:
    def test_health_no_auth_needed(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200

    def test_ls_rejects_no_auth(self, client):
        resp = client.post("/ls", json={"path": "/"})
        assert resp.status_code == 403

    def test_ls_rejects_wrong_secret(self, client):
        resp = client.post("/ls", json={"path": "/"}, headers={"Authorization": "Bearer wrong"})
        assert resp.status_code == 403

    def test_ls_accepts_correct_secret(self, client):
        resp = client.post("/ls", json={"path": "/"}, headers=_auth_headers())
        assert resp.status_code == 200


class TestLs:
    def test_empty_dir(self, client):
        resp = client.post("/ls", json={"path": "/"}, headers=_auth_headers())
        assert resp.status_code == 200
        assert resp.json()["entries"] == []

    def test_lists_files_with_size_and_modified_at(self, client, tmp_path):
        (tmp_path / "hello.txt").write_text("hello world", encoding="utf-8")
        (tmp_path / "subdir").mkdir()
        resp = client.post("/ls", json={"path": "/"}, headers=_auth_headers())
        entries = resp.json()["entries"]
        assert len(entries) == 2
        file_entry = [e for e in entries if not e["is_dir"]][0]
        dir_entry = [e for e in entries if e["is_dir"]][0]
        assert file_entry["size"] == 11
        assert file_entry["path"] == f"{tmp_path}/hello.txt"
        assert "modified_at" in file_entry
        assert isinstance(file_entry["modified_at"], str)
        assert file_entry["modified_at"].endswith("+00:00")
        assert dir_entry["path"] == f"{tmp_path}/subdir"
        assert "modified_at" in dir_entry
        assert "size" not in dir_entry

    def test_nonexistent_dir_returns_empty(self, client):
        resp = client.post("/ls", json={"path": "nope"}, headers=_auth_headers())
        assert resp.status_code == 200
        assert resp.json()["entries"] == []


class TestPathSecurity:
    """验证白名单：只允许 WORKSPACE 和 /tmp。"""

    def test_rejects_absolute_system_path(self, client):
        """绝对系统路径直接被白名单拦截。"""
        resp = client.post("/read", json={"file_path": "/etc/passwd"}, headers=_auth_headers())
        assert resp.status_code == 400

    def test_rejects_path_outside_workspace(self, client):
        """明确指向 WORKSPACE 之外的路径被拒绝。
        注意：../../ 的行为取决于 tmp_path 的深度（pytest tmp_path 在 /tmp 下），
        所以用绝对路径测试白名单拦截更可靠。
        """
        resp = client.post("/read", json={"file_path": "/opt/secret"}, headers=_auth_headers())
        assert resp.status_code == 400

    def test_write_relative_path_allowed(self, client, tmp_path):
        resp = client.post("/write", json={"file_path": "data/test.txt", "content": "safe"}, headers=_auth_headers())
        assert resp.status_code == 200
        assert (tmp_path / "data" / "test.txt").read_text() == "safe"

    def test_write_workspace_absolute_path_allowed(self, client, tmp_path):
        resp = client.post("/write", json={"file_path": f"{tmp_path}/data/test.txt", "content": "safe"}, headers=_auth_headers())
        assert resp.status_code == 200
        assert (tmp_path / "data" / "test.txt").read_text() == "safe"

    @pytest.mark.parametrize("blocked_path", [
        "/usr/test.txt", "/usr/local/bin/test",
        "/lib/test.txt", "/lib64/test.txt",
        "/bin/test.txt", "/sbin/test.txt",
        "/etc/test.txt", "/etc/passwd",
        "/proc/self/environ", "/dev/null",
        "/home/agent/test.txt", "/home/data/test.txt",
    ])
    def test_write_blocked_paths(self, client, blocked_path):
        resp = client.post("/write", json={"file_path": blocked_path, "content": "hack"}, headers=_auth_headers())
        assert resp.status_code == 400
        assert "denied" in resp.json()["detail"].lower()

    @pytest.mark.parametrize("blocked_path", [
        "/usr", "/lib", "/lib64", "/bin", "/sbin",
        "/etc", "/proc", "/dev", "/home",
    ])
    def test_ls_blocked_dirs(self, client, blocked_path):
        resp = client.post("/ls", json={"path": blocked_path}, headers=_auth_headers())
        assert resp.status_code == 400

    @pytest.mark.parametrize("blocked_path", [
        "/etc/passwd", "/home/agent/.bashrc",
        "/usr/share/test", "/proc/self/cmdline",
    ])
    def test_read_blocked_paths(self, client, blocked_path):
        resp = client.post("/read", json={"file_path": blocked_path}, headers=_auth_headers())
        assert resp.status_code == 400

    @pytest.mark.parametrize("blocked_path", [
        "/usr/test.txt", "/home/data/test.txt",
    ])
    def test_edit_blocked_paths(self, client, blocked_path):
        resp = client.post("/edit", json={
            "file_path": blocked_path, "old_string": "a", "new_string": "b"
        }, headers=_auth_headers())
        assert resp.status_code == 400

    @pytest.mark.parametrize("blocked_path", [
        "/usr", "/home",
    ])
    def test_glob_blocked_dirs(self, client, blocked_path):
        resp = client.post("/glob", json={"pattern": "*", "path": blocked_path}, headers=_auth_headers())
        assert resp.status_code == 400

    @pytest.mark.parametrize("blocked_path", [
        "/usr", "/home",
    ])
    def test_grep_blocked_dirs(self, client, blocked_path):
        resp = client.post("/grep", json={"pattern": "test", "path": blocked_path}, headers=_auth_headers())
        assert resp.status_code == 400

    def test_tmp_path_allowed(self, client):
        resp = client.post("/ls", json={"path": "/tmp"}, headers=_auth_headers())
        assert resp.status_code == 200

    def test_workspace_relative_path_allowed(self, client, tmp_path):
        resp = client.post("/write", json={"file_path": "normal.txt", "content": "ok"}, headers=_auth_headers())
        assert resp.status_code == 200
        assert (tmp_path / "normal.txt").read_text() == "ok"


class TestWriteAndRead:
    def test_write_then_read(self, client):
        client.post("/write", json={"file_path": "test.txt", "content": "hello"}, headers=_auth_headers())
        resp = client.post("/read", json={"file_path": "test.txt"}, headers=_auth_headers())
        data = resp.json()
        assert data["encoding"] == "utf-8"
        assert "1\thello" in data["content"]

    def test_read_has_timestamps(self, client):
        client.post("/write", json={"file_path": "ts.txt", "content": "data"}, headers=_auth_headers())
        resp = client.post("/read", json={"file_path": "ts.txt"}, headers=_auth_headers())
        data = resp.json()
        assert "created_at" in data
        assert "modified_at" in data
        assert data["created_at"].endswith("+00:00")
        assert data["modified_at"].endswith("+00:00")

    def test_write_refuses_overwrite(self, client):
        client.post("/write", json={"file_path": "dup.txt", "content": "a"}, headers=_auth_headers())
        resp = client.post("/write", json={"file_path": "dup.txt", "content": "b"}, headers=_auth_headers())
        assert "error" in resp.json()

    def test_write_creates_parent_dirs(self, client):
        resp = client.post("/write", json={"file_path": "a/b/c.txt", "content": "deep"}, headers=_auth_headers())
        assert resp.status_code == 200
        read_resp = client.post("/read", json={"file_path": "a/b/c.txt"}, headers=_auth_headers())
        assert "deep" in read_resp.json()["content"]

    def test_read_nonexistent_file(self, client):
        resp = client.post("/read", json={"file_path": "nope.txt"}, headers=_auth_headers())
        assert "error" in resp.json()

    def test_read_with_offset_and_limit(self, client):
        content = "\n".join([f"line{i}" for i in range(10)])
        client.post("/write", json={"file_path": "lines.txt", "content": content}, headers=_auth_headers())
        resp = client.post("/read", json={"file_path": "lines.txt", "offset": 2, "limit": 3}, headers=_auth_headers())
        text = resp.json()["content"]
        assert "3\tline2" in text
        assert "4\tline3" in text
        assert "5\tline4" in text
        assert "line1" not in text
        assert "line5" not in text

    def test_read_empty_file(self, client):
        client.post("/write", json={"file_path": "empty.txt", "content": ""}, headers=_auth_headers())
        resp = client.post("/read", json={"file_path": "empty.txt"}, headers=_auth_headers())
        assert resp.json()["content"] == ""
        assert "created_at" in resp.json()

    def test_read_binary_returns_base64(self, client, tmp_path):
        client.post("/write", json={"file_path": "bin.txt", "content": "safe text"}, headers=_auth_headers())
        filepath = tmp_path / "bin.txt"
        with open(filepath, "wb") as fh:
            fh.write(b"\x00\x01\x02\xff")
        resp = client.post("/read", json={"file_path": "bin.txt"}, headers=_auth_headers())
        data = resp.json()
        assert data["encoding"] == "base64"
        import base64
        decoded = base64.b64decode(data["content"])
        assert decoded == b"\x00\x01\x02\xff"


class TestEdit:
    def test_edit_replaces_string(self, client):
        client.post("/write", json={"file_path": "e.txt", "content": "hello world"}, headers=_auth_headers())
        resp = client.post("/edit", json={"file_path": "e.txt", "old_string": "world", "new_string": "rust"}, headers=_auth_headers())
        assert resp.json()["count"] == 1
        read_resp = client.post("/read", json={"file_path": "e.txt"}, headers=_auth_headers())
        assert "rust" in read_resp.json()["content"]

    def test_edit_string_not_found(self, client):
        client.post("/write", json={"file_path": "e2.txt", "content": "abc"}, headers=_auth_headers())
        resp = client.post("/edit", json={"file_path": "e2.txt", "old_string": "xyz", "new_string": "q"}, headers=_auth_headers())
        assert resp.json()["error"] == "string_not_found"

    def test_edit_multiple_rejects_without_replace_all(self, client):
        client.post("/write", json={"file_path": "e3.txt", "content": "aa aa aa"}, headers=_auth_headers())
        resp = client.post("/edit", json={"file_path": "e3.txt", "old_string": "aa", "new_string": "bb"}, headers=_auth_headers())
        assert "multiple_occurrences" in resp.json()["error"]

    def test_edit_replace_all(self, client):
        client.post("/write", json={"file_path": "e4.txt", "content": "aa aa aa"}, headers=_auth_headers())
        resp = client.post("/edit", json={"file_path": "e4.txt", "old_string": "aa", "new_string": "bb", "replace_all": True}, headers=_auth_headers())
        assert resp.json()["count"] == 3

    def test_edit_nonexistent_file(self, client):
        resp = client.post("/edit", json={"file_path": "nope.txt", "old_string": "a", "new_string": "b"}, headers=_auth_headers())
        assert "error" in resp.json()


class TestExecute:
    def test_echo_command(self, client):
        resp = client.post("/execute", json={"command": "echo hello"}, headers=_auth_headers())
        data = resp.json()
        assert data["exit_code"] == 0
        assert "hello" in data["output"]

    def test_nonzero_exit_no_exit_code_in_output(self, client):
        resp = client.post("/execute", json={"command": "exit 42"}, headers=_auth_headers())
        data = resp.json()
        assert data["exit_code"] == 42
        assert "Exit code:" not in data["output"]

    def test_command_writes_to_workspace(self, client, tmp_path):
        client.post("/execute", json={"command": "echo created > out.txt"}, headers=_auth_headers())
        assert (tmp_path / "out.txt").exists()

    def test_timeout_zero_uses_no_timeout(self, client):
        resp = client.post("/execute", json={"command": "echo ok", "timeout": 0}, headers=_auth_headers())
        data = resp.json()
        assert data["exit_code"] == 0
        assert "ok" in data["output"]

    def test_timeout_none_uses_default(self, client):
        resp = client.post("/execute", json={"command": "echo default", "timeout": None}, headers=_auth_headers())
        data = resp.json()
        assert data["exit_code"] == 0
        assert "default" in data["output"]


class TestGrep:
    def test_finds_match(self, client):
        client.post("/write", json={"file_path": "g.txt", "content": "line1\nhello world\nline3"}, headers=_auth_headers())
        resp = client.post("/grep", json={"pattern": "hello"}, headers=_auth_headers())
        matches = resp.json()["matches"]
        assert len(matches) == 1
        assert matches[0]["text"] == "hello world"
        assert matches[0]["path"].endswith("/g.txt")

    def test_no_match(self, client):
        client.post("/write", json={"file_path": "g2.txt", "content": "abc"}, headers=_auth_headers())
        resp = client.post("/grep", json={"pattern": "xyz"}, headers=_auth_headers())
        assert resp.json()["matches"] == []

    def test_path_is_absolute(self, client):
        client.post("/write", json={"file_path": "sub/d.txt", "content": "findme"}, headers=_auth_headers())
        resp = client.post("/grep", json={"pattern": "findme"}, headers=_auth_headers())
        matches = resp.json()["matches"]
        assert len(matches) == 1
        assert matches[0]["path"].endswith("/sub/d.txt")
        assert not matches[0]["path"].startswith("/home/")


class TestGlob:
    def test_matches_pattern(self, client):
        client.post("/write", json={"file_path": "a.py", "content": "x"}, headers=_auth_headers())
        client.post("/write", json={"file_path": "b.txt", "content": "y"}, headers=_auth_headers())
        resp = client.post("/glob", json={"pattern": "*.py"}, headers=_auth_headers())
        paths = [m["path"] for m in resp.json()["matches"]]
        assert any(p.endswith("/a.py") for p in paths)
        assert not any(p.endswith("/b.txt") for p in paths)

    def test_has_size_and_modified_at(self, client):
        client.post("/write", json={"file_path": "sz.py", "content": "content here"}, headers=_auth_headers())
        resp = client.post("/glob", json={"pattern": "sz.py"}, headers=_auth_headers())
        match = resp.json()["matches"][0]
        assert match["size"] == len("content here")
        assert "modified_at" in match
        assert match["modified_at"].endswith("+00:00")

    def test_dir_has_no_size(self, client):
        client.post("/write", json={"file_path": "dirnest/f.txt", "content": "x"}, headers=_auth_headers())
        resp = client.post("/glob", json={"pattern": "dirnest"}, headers=_auth_headers())
        match = resp.json()["matches"][0]
        assert match["is_dir"] is True
        assert "size" not in match


class TestUploadDownload:
    def test_upload_multipart(self, client, tmp_path):
        content = b"\x00\x01\x02\xff binary data"
        buf = io.BytesIO(content)
        resp = client.post(
            "/upload",
            headers=_auth_headers(),
            files={"files": ("bin.dat", buf, "application/octet-stream")},
        )
        assert resp.status_code == 200
        result = resp.json()
        assert len(result) == 1
        assert result[0]["error"] is None
        assert (tmp_path / "bin.dat").read_bytes() == content

    def test_upload_multiple_files(self, client, tmp_path):
        resp = client.post(
            "/upload",
            headers=_auth_headers(),
            files=[
                ("files", ("a.txt", io.BytesIO(b"aaa"), "text/plain")),
                ("files", ("b.txt", io.BytesIO(b"bbb"), "text/plain")),
            ],
        )
        results = resp.json()
        assert len(results) == 2
        assert (tmp_path / "a.txt").read_bytes() == b"aaa"
        assert (tmp_path / "b.txt").read_bytes() == b"bbb"

    def test_download_get_endpoint(self, client):
        client.post(
            "/upload",
            headers=_auth_headers(),
            files={"files": ("dl.bin", io.BytesIO(b"\x00\x01\x02\xff"), "application/octet-stream")},
        )
        resp = client.get("/download-file", params={"path": "dl.bin"}, headers=_auth_headers())
        assert resp.status_code == 200
        data = resp.json()
        assert "content_b64" in data
        import base64
        assert base64.b64decode(data["content_b64"]) == b"\x00\x01\x02\xff"

    def test_download_nonexistent_returns_404(self, client):
        resp = client.get("/download-file", params={"path": "nope"}, headers=_auth_headers())
        assert resp.status_code == 404
