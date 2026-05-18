# PostgreSQL Checkpointer 迁移设计

## 目标

将用户对话存储从内存（`InMemorySaver`）迁移到 PostgreSQL（`AsyncPostgresSaver`），同时将会话元数据从内存字典迁移到独立的 `sessions` 表，并将数据库驱动从 `psycopg2` 全面迁移到 `psycopg`（v3）。

## 当前问题

1. **服务重启丢失数据** — `InMemorySaver` 和 `_sessions` 字典都是纯内存存储
2. **直接操作内部 API** — `checkpointer.storage.pop()` 是 `InMemorySaver` 的私有实现细节
3. **依赖过时** — `psycopg2` 已不再积极维护，`psycopg`（v3）是官方推荐的替代

## 存储架构

```mermaid
graph TB
    subgraph PostgreSQL
        CP["checkpoint 相关表<br/>（LangGraph 自动管理）"]
        SES["sessions 表<br/>（项目自管）"]
        SM["sandbox_mappings 表<br/>（已有，迁移到 psycopg3）"]
    end

    subgraph 应用层
        APS["AsyncPostgresSaver<br/>管理对话消息"]
        SR["SessionRepository<br/>管理会话元数据"]
        SDB["SandboxMappingDB<br/>管理容器映射"]
    end

    APS --> CP
    SR --> SES
    SDB --> SM
```

三者共用一个 `AsyncConnectionPool`，在 FastAPI lifespan 中统一创建和销毁。

## 数据模型

### sessions 表（新建）

```sql
CREATE TABLE IF NOT EXISTS sessions (
    id          VARCHAR(64) PRIMARY KEY,
    title       VARCHAR(255) NOT NULL DEFAULT '新会话',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

### checkpoint 相关表（LangGraph 自动管理）

`AsyncPostgresSaver.setup()` 自动创建以下表，无需人工干预：

- `checkpoint_migrations` — 迁移版本跟踪
- `checkpoints` — 主 checkpoint 数据（包含 messages）
- `checkpoint_blobs` — 二进制大对象存储
- `checkpoint_writes` — 写入记录

## 依赖变更

### pyproject.toml

```diff
 dependencies = [
     "boto3>=1.42.96",
     "deepagents>=0.5.1",
     "docker>=7.1.0",
     "fastapi>=0.135.3",
     "httpx>=0.28.1",
     "langchain-openai>=1.1.12",
+    "langgraph-checkpoint-postgres>=2.0.0",
     "load-dotenv>=0.1.0",
-    "psycopg2-binary>=2.9.12",
+    "psycopg[binary]>=3.1.0",
+    "psycopg-pool>=3.1.0",
     "pydantic-settings>=2.13.1",
     "python-multipart>=0.0.27",
     "uvicorn>=0.44.0",
 ]
```

## 组件设计

### 初始化流程（lifespan）

```mermaid
sequenceDiagram
    participant App as FastAPI lifespan
    participant Pool as AsyncConnectionPool
    participant CP as AsyncPostgresSaver
    participant SR as SessionRepository
    participant SDB as SandboxMappingDB
    participant SM as SandboxManager

    App->>Pool: create(DATABASE_URL)
    App->>Pool: await pool.open()
    App->>CP: AsyncPostgresSaver(conn=pool)
    App->>CP: await setup()
    App->>SR: SessionRepository(pool)
    App->>SR: await setup()
    App->>SDB: SandboxMappingDB(pool)
    App->>SM: SandboxManager(db=SDB, ...)
    App->>SM: await recover_on_startup()
    Note over App: 应用运行中...
    App->>Pool: await pool.close()
```

在 `main.py` 的 lifespan 中完成所有初始化，将 `checkpointer`、`session_repo`、`sandbox_manager` 作为全局引用注入到 `agent.py`。

### SessionRepository

封装 `sessions` 表的 CRUD 操作：

```python
class SessionRepository:
    def __init__(self, pool: AsyncConnectionPool): ...

    async def setup(self) -> None:
        """建表（首次运行）"""

    async def list_all(self) -> list[SessionInfo]:
        """列出所有会话"""

    async def get(self, session_id: str) -> SessionInfo | None:
        """获取单个会话"""

    async def create(self, title: str | None = None) -> SessionInfo:
        """创建新会话"""

    async def update(self, session_id: str, **fields) -> None:
        """更新会话字段（如 title、updated_at）"""

    async def delete(self, session_id: str) -> bool:
        """删除会话记录，返回是否成功"""
```

### SandboxMappingDB 改造

从同步 `psycopg2` 改为异步 `psycopg`（v3）：

| 变更点 | psycopg2 | psycopg3 |
|--------|----------|----------|
| 导入 | `import psycopg2` | `import psycopg` |
| 连接 | `psycopg2.connect(dsn)` | 从共享 `AsyncConnectionPool` 获取 |
| 游标 | `conn.cursor()` | `await conn.execute(sql, params)` |
| Dict 游标 | `psycopg2.extras.RealDictCursor` | `psycopg.rows.dict_row` |
| 事务 | 手动 commit/rollback | `pool.connection()` 自动管理 |
| 全部方法 | 同步 | 异步（`async def`） |

方法签名变更：

```python
# 改造前
def get_active(self, thread_id: str) -> ContainerInfo | None

# 改造后
async def get_active(self, thread_id: str) -> ContainerInfo | None
```

所有 5 个方法（`get_active`、`insert`、`mark_destroyed`、`get_all_active`、建表）都需改为异步。由于调用方（`SandboxManager`）已经在 `async def` 中，改造是直接兼容的。

## agent.py 变更

### 全局变量替换

```python
# 改造前
checkpointer = InMemorySaver()
sandbox_manager = None
_sessions: dict[str, SessionInfo] = {}

# 改造后
checkpointer: AsyncPostgresSaver | None = None
session_repo: SessionRepository | None = None
sandbox_manager: SandboxManager | None = None
```

### startup() 函数扩展

```python
async def startup(dsn: str) -> None:
    global checkpointer, session_repo

    pool = AsyncConnectionPool(dsn)
    await pool.open()

    checkpointer = AsyncPostgresSaver(conn=pool)
    await checkpointer.setup()

    session_repo = SessionRepository(pool)
    await session_repo.setup()

    init_sandbox_manager(pool)  # 传入 pool 而非 dsn
    if sandbox_manager:
        await sandbox_manager.recover_on_startup()
```

### API 端点变更

| 端点 | 变更内容 |
|------|----------|
| `GET /sessions` | `_sessions.values()` → `await session_repo.list_all()` |
| `POST /sessions` | `_sessions[sid] = info` → `await session_repo.create(title)` |
| `DELETE /sessions/{id}` | `del _sessions[id]` + `storage.pop()` → `await session_repo.delete(id)` + `await checkpointer.adelete_thread(id)` |
| `GET /sessions/{id}/messages` | `checkpointer.get(config)` → `await checkpointer.aget_tuple(config)` |
| `POST /chat` | `_sessions[tid].updated_at = ...` → `await session_repo.update(tid, updated_at=...)` |
| `POST /clear` | `storage.pop(tid)` → `await checkpointer.adelete_thread(tid)` |

### 消息读取改造

`checkpointer.get()` 返回的是 `CheckpointTuple`（NamedTuple），不是 dict。当前代码用 `.get("channel_values", {})` 访问实际是误用（碰巧因为某些版本内部是 dict）。改为 `aget_tuple()` 后需要正确访问属性：

```python
# 改造前
checkpoint = checkpointer.get(config)
channel_values = checkpoint.get("channel_values", {})

# 改造后
result = await checkpointer.aget_tuple(config)
if not result:
    return []
channel_values = result.checkpoint.get("channel_values", {})
```

## 删除的代码

- `InMemorySaver` 导入和使用
- `_sessions` 字典及其所有操作
- `_init_default_session()` 函数
- `checkpointer.storage.pop()` 调用（2 处）
- `psycopg2` 相关导入

## 文件变更清单

| 文件 | 变更类型 | 说明 |
|------|----------|------|
| `pyproject.toml` | 修改 | 替换 psycopg2 为 psycopg3 + 新增 langgraph-checkpoint-postgres |
| `src/main.py` | 修改 | lifespan 中初始化 pool/checkpointer/session_repo，传递给 agent |
| `src/agent/agent.py` | 修改 | 全局变量替换、startup 扩展、所有端点改用异步存储 |
| `src/agent/sandbox/db.py` | 修改 | psycopg2 → psycopg3 异步改造 |
| `src/agent/session_repo.py` | **新建** | SessionRepository 类 |

## 风险与注意事项

1. **首次启动** — `checkpointer.setup()` 会创建 checkpoint 相关表，`session_repo.setup()` 会创建 sessions 表。需确保 PostgreSQL 数据库 `agent_demo` 已存在。
2. **默认会话** — 当前代码启动时自动创建 "default" 会话。迁移后应在 `session_repo.setup()` 后检查是否有 sessions 数据，若无则自动创建默认会话。
3. **`chat()` 中更新 `updated_at`** — 每次聊天都 `UPDATE sessions SET updated_at=NOW()` 可能产生不必要的数据库写入。可考虑延迟更新或在流结束时批量更新。
4. **`psycopg` 连接池参数** — 生产环境应配置 `min_size`、`max_size`、`timeout` 等参数。
5. **向后兼容** — API 接口（路径、请求/响应格式）保持不变，前端无需修改。
