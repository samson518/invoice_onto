# Docker 沙箱子系统 — 开发与测试计划

> 版本: v1.0 | 日期: 2026-04-28
> 基于 `docs/docker-sandbox-design.md` v0.3

---

## 一、目标与范围

### 1.1 目标

为 AI Agent 平台构建基于 Docker 容器 + 对象存储（MinIO/S3）的隔离沙箱执行环境，使 Agent 具备：

- 真实的文件读写能力（不再依赖 StateBackend 的内存虚拟文件）
- Shell 命令执行能力（通过 `execute()` 工具）
- 会话间隔离（每个 thread_id 独立容器、独立网络、独立存储前缀）

### 1.2 不在本次范围

- 用户鉴权（OAuth/JWT）→ 另行计划
- K8s 部署编排 → 仅实现 Docker 单机
- STS 凭证续签 → Phase 1 容器 TTL 30 分钟，STS TTL 2 小时，不需要续签
- 前端改动 → 沙箱对前端透明

---

## 二、现状分析

### 2.1 当前系统架构

```mermaid
graph LR
    FE["前端 React"] -->|SSE| BE["FastAPI 后端"]
    BE -->|create_deep_agent| DA["DeepAgents"]
    DA -->|StateBackend| MEM["内存(files channel)"]
    DA -->|InMemorySaver| CK["内存(checkpoint)"]
    BE -->|_sessions dict| SESS["内存(会话列表)"]
```

**问题：**
- StateBackend 的文件存在 checkpoint 中，不是真实文件
- 无命令执行能力（StateBackend 不实现 SandboxBackendProtocol）
- 会话数据全在内存，重启丢失

### 2.2 关键依赖源码分析

| 组件 | 文件 | 要点 |
|------|------|------|
| `SandboxBackendProtocol` | `deepagents/backends/protocol.py:730` | 继承 BackendProtocol，新增 `execute()` + `id` 属性 |
| `BaseSandbox` | `deepagents/backends/sandbox.py:306` | 通过 `execute()` 代理所有文件操作（低效，每次启新进程） |
| `FilesystemBackend` | `deepagents/backends/filesystem.py` | 文件操作走本地 syscall（高效） |
| `create_deep_agent` | `deepagents/graph.py:108` | `backend` 参数接受 `BackendProtocol` 或 `BackendFactory` |
| `FilesystemMiddleware` | `deepagents/middleware/filesystem.py` | 注入 ls/read/write/edit/glob/grep 工具，底层调用 backend 方法 |

### 2.3 核心设计决策（已确定，不再讨论）

| 决策 | 选型 | 理由 |
|------|------|------|
| 是否继承 BaseSandbox | 否，直接实现 SandboxBackendProtocol | BaseSandbox 通过 execute() 代理文件操作效率低；我们的 HTTP 服务直接提供文件 API |
| 文件操作通道 | 容器内 HTTP 服务 | 比 docker exec 延迟低 10-50 倍 |
| 容器生命周期 | 销毁（rm）而非停止（stop） | FUSE 挂载 stop/start 恢复复杂度 >> 重建成本 |
| 沙箱鉴权 | Ephemeral Secret + 网络隔离 | 一对一信任关系，简单 Secret 比 JWT 合适 |
| 对象存储挂载 | rclone mount (FUSE) | 已在 `scripts/sts-test/` 中验证通过 |
| 数据库 | PostgreSQL | 映射表 + 后续 Checkpointer 持久化共用 |

---

## 三、目标架构

```mermaid
graph TB
    subgraph "FastAPI 后端进程"
        SM["SandboxManager<br/>容器生命周期总管"]
        DSB["DockerSandboxBackend<br/>SandboxBackendProtocol 实现"]
        STS["STS 签发<br/>临时凭证"]
        DB["PostgreSQL<br/>映射表"]
        SM --- DB
        SM --- DSB
        SM --- STS
    end

    SM -->|"HTTP Bearer Secret"| NET

    subgraph NET["隔离容器网络"]
        SA["sandbox-agent<br/>FastAPI HTTP 服务<br/>:8000"]
        RC["rclone mount<br/>FUSE /workspace"]
        WD["watchdog<br/>超时自毁"]
        SA --- RC
        SA --- WD
    end

    RC -->|"S3 API"| S3[("MinIO<br/>agent-sandboxes")]
```

### 3.1 组件职责边界

| 组件 | 负责 | 不负责 |
|------|------|--------|
| **sandbox-agent** | 文件操作 API、命令执行 API、watchdog 自毁、Bearer 鉴权 | 容器创建/销毁、STS 签发、外部编排 |
| **DockerSandboxBackend** | 将 SandboxBackendProtocol 调用翻译为 HTTP 请求发往 sandbox-agent | 容器生命周期管理 |
| **SandboxManager** | 创建/获取/销毁容器、GC 回收、启动恢复、STS 签发 | 文件操作的具体执行 |
| **PostgreSQL** | 持久化 thread_id ↔ container_id 映射（永久记录） | 文件内容存储 |
| **rclone mount** | S3 前缀 → 本地目录映射 | 容器生命周期 |

### 3.2 数据流分离

| 数据类型 | 存储位置 | 管理者 |
|---------|---------|--------|
| 对话消息（messages） | PostgreSQL（Checkpointer） | LangGraph |
| Agent 工作文件 | MinIO/S3 | rclone mount |
| 会话↔容器映射 | PostgreSQL（sandbox_mappings 表） | SandboxManager |
| 会话元数据（标题等） | PostgreSQL（后续迁移） | Session 管理 |

---

## 四、模块划分与接口定义

### 4.1 模块结构

```
src/agent/sandbox/              ← 后端沙箱模块
├── __init__.py
├── backend.py                  ← DockerSandboxBackend
├── manager.py                  ← SandboxManager
├── docker_client.py            ← Docker API 封装
├── sts.py                      ← STS 临时凭证签发
├── models.py                   ← 数据模型
├── routes.py                   ← 管理接口（健康检查、状态查询等）
└── exceptions.py               ← 自定义异常

sandbox_agent/                  ← 容器内 HTTP 服务（独立部署单元）
├── Dockerfile
├── pyproject.toml
├── sandbox_agent/
│   ├── __init__.py
│   ├── app.py                  ← FastAPI 入口
│   ├── auth.py                 ← Bearer 鉴权中间件
│   ├── handlers.py             ← API 路由处理
│   ├── watchdog.py             ← 超时自毁协程
│   └── entrypoint.sh           ← 容器入口（rclone mount → 启动服务）
```

### 4.2 核心接口

#### sandbox-agent HTTP API

所有接口需要 `Authorization: Bearer {secret}` 鉴权，每个请求刷新 watchdog 时间戳。

| 路由 | 入参 | 出参 | 说明 |
|------|------|------|------|
| `GET /health` | — | `{status}` | 健康检查 |
| `POST /execute` | `{command, timeout?}` | `{output, exit_code, truncated}` | Shell 命令执行 |
| `POST /ls` | `{path}` | `{entries: [{path, is_dir}]}` | 列目录 |
| `POST /read` | `{file_path, offset?, limit?}` | `{content, encoding}` 或 `{error}` | 读文件（分页） |
| `POST /write` | `{file_path, content}` | `{path}` 或 `{error}` | 创建新文件 |
| `POST /edit` | `{file_path, old_string, new_string, replace_all?}` | `{count}` 或 `{error}` | 字符串替换 |
| `POST /grep` | `{pattern, path?, glob?}` | `{matches: [{path, line, text}]}` | 文本搜索 |
| `POST /glob` | `{pattern, path?}` | `{matches: [{path, is_dir}]}` | 通配符匹配 |
| `POST /upload` | `{files: [{path, content_b64}]}` | `[{path, error?}]` | 批量上传 |
| `POST /download` | `{paths}` | `[{path, content_b64, error?}]` | 批量下载 |
| `POST /flush` | — | `{status}` | 刷新 rclone VFS 缓存 |

**所有文件操作的路径必须经过安全校验**：`normpath` 后检查 `startswith(WORKSPACE)`，防止路径穿越。

#### DockerSandboxBackend

实现 `SandboxBackendProtocol`，内部通过 httpx 同步 HTTP 客户端调用 sandbox-agent。

| 方法 | 对应 sandbox-agent 路由 | 返回类型 |
|------|------------------------|---------|
| `execute(command, timeout?)` | POST /execute | ExecuteResponse |
| `ls(path)` | POST /ls | LsResult |
| `read(file_path, offset, limit)` | POST /read | ReadResult |
| `write(file_path, content)` | POST /write | WriteResult |
| `edit(file_path, old, new, replace_all)` | POST /edit | EditResult |
| `grep(pattern, path, glob)` | POST /grep | GrepResult |
| `glob(pattern, path)` | POST /glob | GlobResult |
| `upload_files(files)` | POST /upload | list[FileUploadResponse] |
| `download_files(paths)` | POST /download | list[FileDownloadResponse] |
| `id` (property) | — | str |

构造参数：`addr: str`, `secret: str`, `sandbox_id: str`

#### SandboxManager

| 方法 | 说明 |
|------|------|
| `get_or_create(thread_id, user_id) → DockerSandboxBackend` | 查数据库映射 → 容器存活则复用 → 否则创建新容器 |
| `destroy(thread_id) → None` | flush 缓存 → 移除容器 → 更新数据库状态 |
| `gc_idle_containers() → int` | 扫描活跃映射，销毁超时容器 |
| `recover_on_startup() → None` | 加载所有活跃映射，检查容器存活状态 |

#### STS 签发

| 函数 | 说明 |
|------|------|
| `issue_sts_credentials(endpoint, ak, sk, bucket, user_id, duration) → dict` | 调用 STS AssumeRole，Policy 限定 `users/{user_id}/*`，返回临时 AK/SK/Token |

返回的 dict key 必须与 `entrypoint.sh` 中引用的环境变量名一致。

#### Docker 客户端封装

| 方法 | 说明 |
|------|------|
| `create_sandbox_container(thread_id, user_id, secret, sts_creds, s3_config) → ContainerInfo` | 创建容器、注入环境变量、设置资源限制和网络隔离 |
| `get_container_status(container_id) → str` | 查询容器状态（running / exited / not_found） |
| `destroy_container(container_id) → None` | `docker rm -f` |
| `flush_and_destroy(container_id, addr, secret) → None` | 先 POST /flush 刷新 rclone 缓存，再销毁 |
| `create_isolated_network(thread_id) → str` | 创建独立 bridge 网络 |
| `remove_network(network_id) → None` | 移除网络 |

容器创建参数（对应设计文档 6.3 节）：
- 资源限制：CPU=1, Memory=2GB, PIDs=100
- 安全：`cap_drop=ALL`, `cap_add=SYS_ADMIN`, `device=/dev/fuse`
- 重启策略：`OnFailure`（exit 0 不重启，非 0 自动重启）
- 标签：`type=sandbox`, `thread-id`, `user-id`

---

## 五、数据库设计

```sql
CREATE TABLE sandbox_mappings (
    id              SERIAL PRIMARY KEY,
    thread_id       VARCHAR(64) NOT NULL,
    user_id         VARCHAR(64) NOT NULL DEFAULT 'default',
    container_id    VARCHAR(128),
    container_addr  VARCHAR(256),
    sandbox_secret  VARCHAR(128),
    network_id      VARCHAR(128),
    status          VARCHAR(16) NOT NULL DEFAULT 'active',  -- active / destroyed
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    destroyed_at    TIMESTAMPTZ
);

CREATE INDEX idx_sandbox_thread ON sandbox_mappings(thread_id);
CREATE INDEX idx_sandbox_status ON sandbox_mappings(status);
```

**设计要点：**
- 永久记录不删除（审计追踪 + 启动恢复）
- GC 销毁容器时只更新 `status='destroyed'` 和 `destroyed_at`
- 查询活跃映射走 `status='active'` 索引

---

## 六、开发阶段与任务编排

### 阶段依赖图

```mermaid
graph LR
    P1["Phase 1<br/>开发环境"] --> P2["Phase 2<br/>sandbox-agent"]
    P2 --> P3["Phase 3<br/>DockerSandboxBackend"]
    P3 --> P4["Phase 4<br/>SandboxManager + STS"]
    P4 --> P5["Phase 5<br/>Agent 集成"]
    P5 --> P6["Phase 6<br/>集成测试"]
```

### Phase 1: 开发环境搭建（~2h）

> 目标：MinIO + PostgreSQL 就绪，配置扩展完成

| # | 任务 | 产出 | 验证标准 |
|---|------|------|---------|
| 1.1 | 编写 `deploy/docker-compose.yaml`（MinIO + PostgreSQL + init.sql） | docker-compose.yaml, init.sql | `docker compose up -d` 后两个服务 healthy |
| 1.2 | 在 MinIO 中创建 `agent-sandboxes` Bucket | — | `mc ls local/agent-sandboxes` 成功 |
| 1.3 | 扩展 `src/config/config.py`：新增 MinioConfig、SandboxConfig | config.py 改动 | `from config import sandbox_config, minio_config` 无报错 |
| 1.4 | 更新 `env.sample` 和 `.gitignore` | env.sample 改动 | — |

### Phase 2: sandbox-agent 容器内服务（~4h）

> 目标：sandbox-agent 可独立运行，通过 HTTP 提供文件操作和命令执行

| # | 任务 | 产出 | 验证标准 |
|---|------|------|---------|
| 2.1 | 创建 `sandbox_agent/` 项目结构（pyproject.toml） | 项目骨架 | `pip install -e .` 成功 |
| 2.2 | 实现 `auth.py`：Bearer Secret 鉴权（hmac.compare_digest） | auth.py | 无 Secret → 403，错误 Secret → 403，正确 Secret → 通过 |
| 2.3 | 实现 `watchdog.py`：超时自毁协程 | watchdog.py | 超时后 sys.exit(0) |
| 2.4 | 实现 `handlers.py`：全部 11 个 API 路由 | handlers.py | 单元测试全部通过 |
| 2.5 | 实现 `app.py`：FastAPI 入口，启动 watchdog | app.py | `/health` 返回 200 |
| 2.6 | 编写 sandbox-agent 单元测试 | tests/unit/test_sandbox_agent_handlers.py | `pytest` 全部 PASS |
| 2.7 | 编写 Dockerfile + entrypoint.sh | Dockerfile, entrypoint.sh | `docker build` 成功，容器可启动 |
| 2.8 | 构建 sandbox-agent 镜像并手动验证 | 镜像 sandbox-agent:latest | 容器内 curl /health → ok；带 rclone mount 参数启动 → workspace 目录可访问 |

**Task 2.4 的关键细节：**

- 文件操作使用 Python 标准库（os, pathlib），不走 subprocess
- `/execute` 使用 `asyncio.create_subprocess_shell`，支持 timeout
- 所有文件路径必须经过 `safe_path()` 校验（normpath + startswith(WORKSPACE)）
- `/upload` 和 `/download` 使用 base64 编码传输二进制内容

### Phase 3: DockerSandboxBackend（~3h）

> 目标：实现 SandboxBackendProtocol，通过 HTTP 调用 sandbox-agent

| # | 任务 | 产出 | 验证标准 |
|---|------|------|---------|
| 3.1 | 创建 `src/agent/sandbox/` 模块结构 + exceptions.py + models.py | 模块骨架 | import 无报错 |
| 3.2 | 实现 `backend.py`：DockerSandboxBackend 全部方法 | backend.py | 单元测试全部通过 |
| 3.3 | 编写 Backend 单元测试（httpx.MockTransport mock HTTP 响应） | tests/unit/test_backend.py | `pytest` 全部 PASS |

**Task 3.2 的关键细节：**

- 使用 `httpx.Client`（同步），timeout=30s
- 每个方法将 SandboxBackendProtocol 的参数翻译为 sandbox-agent 的 JSON 请求体
- 每个方法将 sandbox-agent 的 JSON 响应翻译为 Protocol 定义的数据类（LsResult, ReadResult 等）
- HTTP 错误（非 2xx）转为 SandboxError 异常

### Phase 4: SandboxManager + STS + Docker 客户端（~4h）

> 目标：完整的容器生命周期管理

| # | 任务 | 产出 | 验证标准 |
|---|------|------|---------|
| 4.1 | 实现 `docker_client.py`：Docker API 封装 | docker_client.py | 单元测试 PASS |
| 4.2 | 实现 `sts.py`：STS 临时凭证签发 | sts.py | 单元测试 PASS；MinIO 集成验证 PASS |
| 4.3 | 实现 `manager.py`：SandboxManager 四个核心方法 | manager.py | 单元测试 PASS |
| 4.4 | 编写 docker_client 单元测试（mock Docker SDK） | tests/unit/test_docker_client.py | PASS |
| 4.5 | 编写 sts 单元测试（mock boto3） | tests/unit/test_sts.py | PASS |
| 4.6 | 编写 manager 单元测试（mock DB + Docker） | tests/unit/test_manager.py | PASS |

**Task 4.3 get_or_create 流程：**

1. 查数据库 → 有活跃映射且容器存活 → 返回已有 Backend
2. 有映射但容器已死 → 标记 destroyed → 走新建流程
3. 无映射 → 新建流程：签发 STS → 生成 Secret → 创建隔离网络 → 创建容器 → 写数据库 → 返回 Backend

### Phase 5: Agent 集成改造（~2h）

> 目标：chat 接口使用 DockerSandboxBackend 替换默认 StateBackend

| # | 任务 | 产出 | 验证标准 |
|---|------|------|---------|
| 5.1 | 实现 `routes.py`：沙箱管理接口（/sandbox/health, /sandbox/status/{thread_id}, /sandbox/destroy/{thread_id}） | routes.py | 路由注册成功 |
| 5.2 | 改造 `agent.py`：实例化 SandboxManager 单例，chat() 中调用 get_or_create() 获取 backend 传给 create_deep_agent | agent.py 改动 | — |
| 5.3 | 修改 `main.py`：挂载 sandbox_router + startup event 触发 recover_on_startup | main.py 改动 | — |
| 5.4 | 手动验证完整流程 | — | 创建会话 → 发消息 → 容器创建 → Agent 可用文件工具 |

**Task 5.2 的关键改动点：**

- `agent.py` 中新增模块级 `sandbox_manager = SandboxManager()`
- `chat()` 中不再使用默认 backend，改为 `backend = await sandbox_manager.get_or_create(thread_id, user_id="default")`
- `create_deep_agent(model=..., backend=backend, ...)`
- `delete_session()` 中追加 `await sandbox_manager.destroy(thread_id)`

### Phase 6: 集成测试（~3h）

> 目标：端到端验证沙箱全部能力

| # | 任务 | 产出 | 验证标准 |
|---|------|------|---------|
| 6.1 | 编写 `tests/conftest.py`：SandboxManager fixture | conftest.py | — |
| 6.2 | 编写 Docker 集成测试（真实容器） | tests/integration/test_docker_integration.py | PASS |
| 6.3 | 编写 Agent E2E 测试（HTTP 接口 → 沙箱 → 文件操作） | tests/integration/test_sandbox_e2e.py | PASS |

**Task 6.2 集成测试场景：**

| 场景 | 验证点 |
|------|--------|
| 完整生命周期 | 创建 → ls(空) → write → read → execute → destroy → 容器已移除 |
| 数据持久化 | write → destroy → 重建（同 thread_id） → read 到之前写入的文件 |
| 会话隔离 | 两个 thread_id 各自 write，互相 read 不到 |
| 鉴权拒绝 | 错误 Secret 调用 → 403 |
| flush + destroy | write 后立即 destroy → 重建后 read 到数据（VFS 缓存已刷到 S3） |

**Task 6.3 E2E 测试前置条件：**
- 后端运行中（`uv run python src/main.py`）
- MinIO 运行中
- sandbox-agent 镜像已构建
- LLM API 可用

---

## 七、测试策略总览

```mermaid
graph TB
    subgraph "Unit Tests（无外部依赖）"
        U1["test_sandbox_agent_handlers<br/>mock 文件系统"]
        U2["test_backend<br/>mock HTTP (httpx.MockTransport)"]
        U3["test_manager<br/>mock DB + Docker"]
        U4["test_sts<br/>mock boto3"]
        U5["test_docker_client<br/>mock Docker SDK"]
    end

    subgraph "Integration Tests（需 Docker + MinIO）"
        I1["test_docker_integration<br/>真实容器 + 真实 MinIO"]
    end

    subgraph "E2E Tests（需全栈运行）"
        E1["test_sandbox_e2e<br/>HTTP 接口 → Agent → 沙箱"]
    end
```

| 层级 | 依赖 | 运行时机 | 覆盖范围 |
|------|------|---------|---------|
| Unit | 无 | 每次提交 | 各模块内部逻辑 |
| Integration | Docker + MinIO | 合入主分支前 | 容器创建/销毁/文件操作/数据持久化 |
| E2E | 全栈 + LLM | 发版前 | Agent 完整对话链路 |

---

## 八、风险与待确认项

| # | 风险/问题 | 影响 | 建议 |
|---|---------|------|------|
| 1 | Docker-in-Docker：如果后端本身也运行在容器中，需要 docker.sock 挂载或 TCP 连接 | 阻塞 | 开发环境后端直接跑宿主机，生产环境考虑 Docker Socket 或 K8s API |
| 2 | rclone mount 在某些内核版本需要 `--cap-add SYS_ADMIN` 和 `/dev/fuse`，部分容器运行时可能不支持 | 功能受限 | 提前在目标环境验证 |
| 3 | MinIO STS AssumeRole 的 RoleArn 配置（MinIO 需要预先创建 Role 和 Policy） | 阻塞 STS | Phase 1 中同步完成 MinIO IAM 配置 |
| 4 | httpx 同步客户端在 FastAPI async 路由中使用会阻塞事件循环 | 性能 | DockerSandboxBackend 的 SandboxBackendProtocol 接口是同步的，Protocol 提供了 `a*` 异步包装器（通过 `asyncio.to_thread`）自动处理 |
| 5 | Docker 网络隔离：每个沙箱独立 bridge 网络，大量会话时网络资源消耗 | 可扩展性 | Phase 1 不做限制，后续评估是否改为共享网络 + NetworkPolicy |

---

## 九、配置清单

需要在 `.env` 中新增的配置项：

| 变量名 | 示例值 | 说明 |
|--------|--------|------|
| `MINIO_ENDPOINT` | `http://localhost:9000` | MinIO 端点 |
| `MINIO_ACCESS_KEY` | `minioadmin` | MinIO 管理员 AK |
| `MINIO_SECRET_KEY` | `minioadmin123` | MinIO 管理员 SK |
| `MINIO_BUCKET` | `agent-sandboxes` | Bucket 名称 |
| `SANDBOX_DOCKER_IMAGE` | `sandbox-agent:latest` | sandbox-agent 镜像 |
| `SANDBOX_TIMEOUT_SECONDS` | `1800` | 容器空闲超时（30 分钟） |
| `SANDBOX_WORKSPACE_DIR` | `/home/agent/workspace` | 容器内工作区路径 |
| `DATABASE_URL` | `postgresql://agent:agent123@localhost:5432/agent_demo` | PostgreSQL 连接串 |

---

## 十、自检清单

### 设计文档需求覆盖

| docker-sandbox-design.md 需求 | 本计划覆盖 |
|------------------------------|----------|
| MinIO + STS 兼容接口 | Phase 1 + Task 4.2 |
| sandbox-agent 最小实现 | Phase 2 |
| 容器镜像 + rclone mount | Task 2.7, 2.8 |
| Docker 网络隔离 | Task 4.1 (create_isolated_network) |
| 数据库映射表（永久记录） | Phase 1 (init.sql) |
| DockerSandboxBackend | Phase 3 |
| SandboxManager | Phase 4 |
| sandbox-agent 完整 API | Task 2.4 |
| Agent 集成 backend_factory | Phase 5 |
| Ephemeral Secret 鉴权 | Task 2.2 |
| watchdog 自毁 | Task 2.3 |
| 容器销毁（rm）而非停止 | Task 4.1 (destroy_container) |
| flush + destroy 顺序 | Task 4.1 (flush_and_destroy) |
| 启动恢复 | Task 4.3 (recover_on_startup) |
| 纵深防御 5 层 | Phase 2 (auth, watchdog) + Phase 4 (network, STS, 容器加固) |

### 接口一致性

- `DockerSandboxBackend` 的每个方法入参/返回类型 → 与 `SandboxBackendProtocol` 定义一致
- `DockerSandboxBackend._post()` 的请求体 JSON key → 与 sandbox-agent handlers 期望的入参字段名一致
- `issue_sts_credentials()` 返回的 dict key → 与 `entrypoint.sh` 引用的环境变量名一致
- `ContainerInfo` 的字段 → 与 `sandbox_mappings` 表的列一致
