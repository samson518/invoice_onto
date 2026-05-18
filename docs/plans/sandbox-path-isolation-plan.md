# 沙箱路径隔离重构方案

> **版本:** v2.0 | **日期:** 2026-04-29
> **前置文档:** `docs/design/docker-sandbox-design.md`（沙箱总体架构设计）

---

## 一、问题分析

### 1.1 现状

当前沙箱存在两层路径防护，职责重叠：

| 防护层 | 机制 | 效果 |
|--------|------|------|
| **bwrap**（内核级） | 用户命名空间隔离，系统目录只读挂载 | 进程无法写入系统目录 |
| **`_safe_path`**（应用层） | 黑名单 + 路径遍历检查 | 拒绝 API 访问系统目录 |

问题：
1. **职责重叠**：bwrap 已经提供了文件系统隔离，`_safe_path` 在应用层重复做了同样的事
2. **覆盖不完整**：`execute` 端点不走 `_safe_path`，白名单/黑名单只能保护文件操作 API，保护不了命令执行
3. **S3 挂载到根目录**：`--bind $SANDBOX_DIR /` 导致 `ls /` 看到完整的 Linux 根文件系统（`/bin`, `/dev`, `/etc`, `/home`, `/lib`...），模型困惑
4. **WORKSPACE 默认为 `/`**：`_safe_path` 的路径校验基准是根目录，几乎所有路径都合法，黑名单形同虚设

### 1.2 根因

```mermaid
graph LR
    subgraph "当前：双重防护"
        A["bwrap 文件系统隔离"] --> C["重复且不一致"]
        B["_safe_path 黑名单"] --> C
    end
```

核心矛盾：bwrap 是真正的安全边界（内核级命名空间隔离），`_safe_path` 是应用层过滤，两者做同一件事但标准不同。

### 1.3 设计原则

> **bwrap 做安全，应用层做视图。**

- **安全**由 bwrap 保证：进程能访问什么、能写入什么，由文件系统挂载决定
- **视图**由应用层控制：API 只暴露工作空间和 `/tmp`，Agent 看不到系统目录
- 应用层用简单的白名单（只允许 WORKSPACE + `/tmp`）替代复杂的黑名单

---

## 二、重构方案

### 2.1 整体思路

```mermaid
graph LR
    subgraph "重构后：职责分离"
        A["bwrap：文件系统隔离<br/>（安全边界）"] --> C["各司其职"]
        B["handlers：结果过滤<br/>（模型视图）"] --> C
    end
```

1. **entrypoint.sh**：S3 挂载到 `$SANDBOX_WORKSPACE_DIR`（默认 `/workspace`，而非 `/`），`chdir` 同步
2. **handlers.py**：移除 `_safe_path` 黑名单，用 `_resolve(path)` 做路径规范化 + 白名单检查（只允许 WORKSPACE 和 `/tmp`）；grep/glob 路径直接返回，不做 relpath 转换
3. **config.py**：`workspace_dir` 默认值改为 `/workspace`

### 2.2 bwrap 挂载结构（重构后）

```
bwrap 内文件系统:
/workspace/          ← S3 挂载点（可读写） — 模型的工作空间
/tmp/                ← tmpfs（可读写，不持久化）
/usr/                ← 只读 — 命令执行需要
/lib/                ← 只读 — 共享库
/lib64/              ← 只读（如存在）
/bin/                ← 只读 — 基础命令
/sbin/               ← 只读（如存在）
/etc/                ← 只读 — 配置文件
/home/agent/         ← 只读 — gosu 切换用户需要
/proc/               ← procfs
/dev/                ← devtmpfs
```

模型视角（通过 API 看到的）：
- `ls /` → 只有 `$WORKSPACE`（默认 `/workspace`）和 `/tmp`
- 所有文件操作默认在 `$WORKSPACE` 下
- 提示词告知模型工作空间路径（由 `SANDBOX_WORKSPACE_DIR` 环境变量决定）

---

## 三、文件改动明细

### 3.1 `sandbox_agent/sandbox_agent/entrypoint.sh`

**改动**：bwrap 挂载目标从硬编码 `/` 改为使用环境变量 `$WORKSPACE_DIR`（默认 `/workspace`）

```bash
# 修改后
WORKSPACE_DIR="${SANDBOX_WORKSPACE_DIR:-/workspace}"

BWRAP_ARGS=(
    --bind "$SANDBOX_DIR" "$WORKSPACE_DIR"
    --ro-bind /usr /usr
    --ro-bind /lib /lib
    --ro-bind /bin /bin
    --ro-bind /etc /etc
    --ro-bind /home/agent /home/agent
    --proc /proc
    --dev /dev
    --tmpfs /tmp
    --chdir "$WORKSPACE_DIR"
)
[ -d /lib64 ] && BWRAP_ARGS+=(--ro-bind /lib64 /lib64)
[ -d /sbin ]  && BWRAP_ARGS+=(--ro-bind /sbin /sbin)
```

**原因**：S3 挂载目标路径由环境变量 `SANDBOX_WORKSPACE_DIR` 控制（默认 `/workspace`），与 handlers.py 中的 `WORKSPACE` 保持一致。`docker_client.py` 创建容器时将 `SandboxConfig.workspace_dir` 注入为该环境变量，全链路可配置。

### 3.2 `sandbox_agent/sandbox_agent/handlers.py`

**改动**：移除 `_safe_path` + `_BLOCKED_PREFIXES`，新增 `_resolve(path)` 和结果过滤。

#### 3.2.1 路径解析：`_safe_path` → `_resolve`

```python
# 删除
_BLOCKED_PREFIXES = (...)
def _safe_path(filename): ...
def set_workspace(path): ...

# 新增
WORKSPACE = os.environ.get("SANDBOX_WORKSPACE_DIR", "/workspace")
_ALLOWED_PREFIXES = (WORKSPACE, "/tmp") if not WORKSPACE.startswith("/tmp") else (WORKSPACE,)


def _resolve(path: str) -> str:
    """路径规范化 + 白名单检查。

    只允许访问 WORKSPACE 和 /tmp。不做路径映射转换，
    返回的是容器内的真实绝对路径。
    """
    if not path or path == "/":
        return WORKSPACE
    if path.startswith("/tmp"):
        resolved = os.path.normpath(path)
    else:
        resolved = os.path.normpath(os.path.join(WORKSPACE, path.lstrip("/")))
    # 白名单：只允许 _ALLOWED_PREFIXES 下的路径
    if not any(resolved == p or resolved.startswith(p + "/") for p in _ALLOWED_PREFIXES):
        raise HTTPException(status_code=400, detail="Access denied: path outside allowed directories")
    return resolved
```

**关键设计**：

- **白名单而非黑名单**：只有 WORKSPACE 和 `/tmp` 两个前缀，不需要维护系统目录列表
- **不做路径映射**：路径就是容器内真实路径（如 `/workspace/data.txt`），不做 relpath 转换
- **路径规范化仍保留**：`normpath` 处理 `..`、`//`、`.` 等边界情况
- **与 bwrap 互补**：bwrap 保证文件系统安全（即使白名单有 bug 也写不了系统目录），API 白名单保证 Agent 看不到系统文件
- **去掉 set_workspace**：WORKSPACE 由环境变量 `SANDBOX_WORKSPACE_DIR` 在模块加载时一次性初始化，运行期间不变。测试中用 `monkeypatch.setenv` + 模块级变量直接赋值即可

**ls 端点**：返回路径使用容器内绝对路径

```python
# ls 端点中
target = _resolve(body.path)  # 例："/" → "/workspace"
# entry.path 使用 target 目录下的绝对路径
item = {"path": f"{target.rstrip('/')}/{entry.name}", ...}  # 例："/workspace/data.txt"
```

> ls 的 `target` 经过 `_resolve` 白名单检查，只会是 `/workspace` 或 `/tmp`，
> 所以 entries 中的路径自然不会包含系统目录，无需额外过滤。

**grep/glob 端点**：路径直接使用容器内绝对路径，不做 relpath 转换

```python
# grep：路径直接使用 grep 输出中的绝对路径（已经是 /workspace/xxx 格式）
# 不再需要: rel = os.path.relpath(parts[0], WORKSPACE)
matches.append({"path": parts[0], "line": ..., "text": ...})

# glob：同理，路径直接使用 os.walk 产生的绝对路径
item = {"path": full, ...}  # full 已经是 /workspace/xxx 格式
```

> grep/glob 的 `search_path` 经过 `_resolve` 白名单检查，
> 搜索范围限定在 `/workspace` 或 `/tmp`，结果自然不会包含系统目录路径。
> os.walk 中的 `_SKIP_DIRS` 可以移除（不再需要过滤系统目录名）。

#### 3.2.3 所有端点改动汇总

| 端点 | `_safe_path` → `_resolve` | 额外改动 |
|------|--------------------------|---------|
| `ls` | `target = _resolve(body.path)` | 返回路径使用绝对路径（`/workspace/xxx`） |
| `read` | `filepath = _resolve(body.file_path)` | 无 |
| `write` | `filepath = _resolve(body.file_path)` | 无 |
| `edit` | `filepath = _resolve(body.file_path)` | 无 |
| `grep` | `search_path = _resolve(body.path or "/")` | 路径直接返回，不做 relpath 转换 |
| `glob` | `search_root = _resolve(body.path)` | 路径直接返回，不做 relpath 转换 |
| `upload` | `filepath = _resolve(f.filename or "")` | 无 |
| `download` | `filepath = _resolve(path)` | 无 |
| `execute` | 不涉及（cwd 固定为 WORKSPACE） | 无 |

### 3.3 `src/config/config.py`

**改动**：`workspace_dir` 默认值从 `/` 改为 `/workspace`

```python
# 修改前
workspace_dir: str = Field(default="/", validation_alias="SANDBOX_WORKSPACE_DIR")

# 修改后
workspace_dir: str = Field(default="/workspace", validation_alias="SANDBOX_WORKSPACE_DIR")
```

### 3.4 `tests/unit/test_sandbox_agent.py`

**改动**：适配新的路径逻辑。

| 测试类 | 改动 |
|--------|------|
| `setup_workspace` fixture | 删除 `set_workspace(str(tmp_path))`，改为直接赋值 `handlers.WORKSPACE = str(tmp_path)` 和 `handlers._ALLOWED_PREFIXES = (str(tmp_path), "/tmp")` |
| `TestPathTraversal` | `../../etc/passwd` 经过 `_resolve` 解析后会在白名单之外，仍然返回 400（由白名单拦截，而非黑名单） |
| `TestSystemPathBlocklist` | 重命名为 `TestAllowedPaths`；验证系统路径（`/usr`、`/etc`、`/home`）被白名单拒绝（400）；验证 WORKSPACE 和 `/tmp` 允许访问 |

---

## 四、重构前后对比

### 4.1 模型视角：`ls /` 的返回

| 重构前 | 重构后 |
|--------|--------|
| `/bin`, `/dev`, `/etc`, `/home`, `/lib`, `/lib64`, `/proc`, `/sbin`, `/tmp`, `/usr` | `/workspace`, `/tmp` |

### 4.2 安全边界

| 攻击场景 | 重构前 | 重构后 |
|----------|--------|--------|
| 写入 `/usr/bin/xxx` | `_safe_path` 拒绝（400） | bwrap 只读挂载 → `PermissionError` |
| 写入 `/home/agent/xxx` | 黑名单遗漏时允许 | bwrap 只读挂载 → `PermissionError` |
| 路径遍历 `../../etc/passwd` | `_safe_path` 拒绝（400） | bwrap 命名空间限制，无法逃逸 |
| 读取 `/etc/passwd`（通过 API） | `_safe_path` 拒绝（400） | `_resolve` 白名单拒绝（400） |
| 读取 `/etc/passwd`（通过 execute） | **无限制** | **无限制**（与重构前一致） |

### 4.3 代码量变化

| 指标 | 重构前 | 重构后 |
|------|--------|--------|
| `_safe_path` 函数 | 18 行 | 删除 |
| `_BLOCKED_PREFIXES` | 1 行 | 删除 |
| `_resolve` 函数（含白名单） | — | 12 行 |
| `_init_allowed` 函数 | — | 4 行 |
| grep/glob 路径转换 | 各 2-3 行 relpath | 删除（直接返回绝对路径） |
| **净变化** | — | **基本持平，逻辑更清晰** |

---

## 五、验证计划

### 5.1 单元测试

```bash
cd /root/agent_demo
uv run pytest tests/unit/test_sandbox_agent.py -v
```

重点验证：
- `ls /` 只返回 `/workspace` 和 `/tmp`
- write/read/edit 正常工作（路径规范化正确）
- grep/glob 结果不包含系统目录前缀
- upload/download 正常工作

### 5.2 容器集成测试

```bash
PYTHONPATH=src uv run python scripts/test_agent_sandbox.py
```

验证：
- 基础功能（write/read/edit/ls/execute/grep/glob）
- `ls /` 在真实容器中只看到有限目录
- execute 的 cwd 为 `/workspace`
- 写入系统目录时由文件系统返回错误

### 5.3 手动验证

```bash
bash scripts/test_sandbox_container.sh
```

独立构建镜像、启动容器，验证所有端点在真实 bwrap 环境中的行为。

---

## 六、文件影响汇总

| 文件 | 改动类型 | 说明 |
|------|---------|------|
| `sandbox_agent/sandbox_agent/entrypoint.sh` | 修改 | bwrap 挂载 `$WORKSPACE_DIR`、chdir `$WORKSPACE_DIR`（通过环境变量配置） |
| `sandbox_agent/sandbox_agent/handlers.py` | 修改 | 移除 `_safe_path`，新增 `_resolve`（白名单 + 路径规范化），简化 grep/glob 路径转换 |
| `src/config/config.py` | 修改 | `workspace_dir` 默认值 → `/workspace` |
| `tests/unit/test_sandbox_agent.py` | 修改 | 适配新路径逻辑 |
| `docs/design/docker-sandbox-design.md` | 可能更新 | 容器内文件系统布局描述（第 6.2 节） |
