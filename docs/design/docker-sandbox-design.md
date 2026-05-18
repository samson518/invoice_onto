# Docker + 对象存储沙箱方案设计

> 版本: v0.5 | 日期: 2026-05-08
> 基于 DeepAgents v0.5.1 源码分析

### 修订记录

| 版本 | 日期 | 变更 |
|------|------|------|
| v0.3 | 2026-04-27 | 新增 STS 临时凭证、简化沙箱鉴权、rclone 凭证续签策略、纵深防御架构图 |
| v0.4 | 2026-04-29 | **路径隔离重构**：移除 `_safe_path` 黑名单，改为白名单 + bwrap 职责分离。详见 [重构方案](plans/sandbox-path-isolation-plan.md) |
| v0.5 | 2026-05-08 | **Skills 挂载**：第二个 rclone mount 只读挂载 Skills，STS 策略扩展，白名单添加 /skills |

---

## 一、背景与目标

### 1.1 现状

当前项目使用 DeepAgents 的默认后端 `StateBackend`，存在以下局限：

- **文件存储在内存中**：Agent 创建的文件存在 LangGraph state 的 `files` channel，随 checkpoint 持久化到数据库。文件不能被真正的程序读写，也无法执行代码。
- **无命令执行能力**：`StateBackend` 不实现 `SandboxBackendProtocol`，Agent 无法使用 `execute` 工具运行 shell 命令。
- **无隔离**：如果切换到 `LocalShellBackend`，Agent 的命令直接在主机上执行，零隔离。

### 1.2 目标

用 **Docker 容器 + 对象存储（MinIO/S3）** 模拟 DeepAgents 官方的沙箱机制：

- 每个 Agent 会话（thread_id）对应一个独立的容器，提供隔离的执行环境
- 对象存储通过 rclone mount（FUSE）挂载到容器内，实现工作区持久化
- 会话历史（对话消息）通过 Checkpointer 存储到数据库，与文件存储分离
- 容器生命周期：会话创建时启动，30 分钟无活动自动销毁

### 1.3 部署形态

| 环境 | 编排平台 | 对象存储 | 说明 |
|------|---------|---------|------|
| 开发 | Docker 单机 | MinIO | 本机开发，无需考虑故障转移 |
| 生产 | K8s/CCE | S3 | 平台提供故障检测、自动恢复、调度 |

设计以 K8s 思路为主，Docker 环境简化处理。

---

## 二、DeepAgents 沙箱机制分析

### 2.1 后端协议层次

```mermaid
graph LR
    BP[BackendProtocol] --> SB[StateBackend]
    BP --> FB[FilesystemBackend]
    BP --> StB[StoreBackend]
    BP --> CB[CompositeBackend]
    BP --> SBP[SandboxBackendProtocol]

    SBP --> BS[BaseSandbox]
    BS --> LS["LangSmithSandbox (官方)"]
    BS --> LSh["LocalShellBackend (无隔离!)"]
    BS --> DS["DockerSandbox (我们要实现的)"]

    style DS fill:#e6f3ff,stroke:#1677ff,stroke-width:2px
```

### 2.2 BaseSandbox 的两种文件操作路径

源码揭示了两条截然不同的路径：

**路径 A：通过 execute() 代理（BaseSandbox 方式）**

`BaseSandbox` 的所有文件操作通过在远端执行 Python 脚本实现。子类只需实现 `execute()` 一个方法，就能获得全部文件操作能力。但每次文件操作都要启动一个新的 Python 进程，效率较低。适用于远程沙箱（如 LangSmith），通信通道受限的场景。

**路径 B：直接本地操作（FilesystemBackend 方式）**

`FilesystemBackend` 的文件操作直接走操作系统 syscall（Python `open()` / `os.scandir()`），效率极高。`LocalShellBackend` 继承 `FilesystemBackend`，文件操作走本地 syscall，只有 `execute()` 走 `subprocess.run`。

**我们的选择**：不继承 `BaseSandbox`，直接实现 `SandboxBackendProtocol`。在容器内运行 HTTP 服务（sandbox-agent），文件操作通过专用 API 高效完成，避免 execute 代理的额外间接层。

---

## 三、总体架构

```mermaid
graph TB
    subgraph Backend["FastAPI 后端进程"]
        direction LR
        SM["Session 管理"] --> SaM["SandboxManager"]
        CK["Checkpointer (PostgreSQL)"]
        DSB["DockerSandboxBackend"]
        DB[("映射表: thread_id ↔ 容器标识")]
        SaM --- DB
        SaM --- DSB
    end

    SaM -->|"容器网络 HTTP"| Containers

    subgraph Containers["沙箱容器 × N"]
        direction LR
        C1["容器 A<br/>sandbox-agent<br/>rclone mount"]
        C2["容器 B<br/>sandbox-agent<br/>rclone mount"]
        C3["容器 C<br/>sandbox-agent<br/>rclone mount"]
    end

    Containers -->|S3 API| S3[("MinIO / S3")]
```

### 各组件职责

| 组件 | 职责 | 不负责 |
|------|------|--------|
| **SandboxManager** | 创建容器、销毁容器、GC 超时回收、读写映射数据库 | 不管故障检测恢复 |
| **DockerSandboxBackend** | 实现 SandboxBackendProtocol，HTTP 调用容器内服务 | 不管容器生命周期 |
| **sandbox-agent**（容器内） | 提供文件操作和命令执行 HTTP API + watchdog 自毁 | 不管外部编排 |
| **数据库** | 持久化 thread_id ↔ 容器标识的映射（永久记录，不删除） | 不管时间戳、不管超时 |
| **编排平台** | 容器故障检测、自动重启 | 不管业务逻辑 |
| **rclone** | S3 前缀挂载为本地目录 | 不管容器生命周期 |

---

## 四、关键设计决策

### 4.1 文件操作通道：容器内 HTTP 服务

选择在容器内运行 sandbox-agent HTTP 服务，而非 docker exec。

**docker exec 的问题**：
- 每次操作（包括简单的 ls）都要在容器内创建新进程 + 启动 Python 解释器，延迟 200-500ms
- 所有通信经过 Docker Daemon（Unix Socket），Docker Daemon 成为单点
- 大文件传输受 ARG_MAX 限制

**HTTP 服务的优势**：
- 常驻进程，无进程创建开销，延迟 5-20ms
- 文件操作直接走 syscall
- 通信走容器网络，不经过 Docker Daemon
- HTTP 连接池复用，大文件走 HTTP body

### 4.2 容器生命周期与故障恢复

**核心原则：编排平台负责故障恢复，我们的代码只负责创建和销毁。**

| 场景 | 处理方式 | 执行者 |
|------|---------|--------|
| 容器内进程崩溃（非零退出码） | 自动重启 | 编排平台（restartPolicy: OnFailure） |
| 容器超时无活动 | 自毁（exit 0） | sandbox-agent watchdog |
| Agent 主动回收 | 销毁容器 | SandboxManager |
| Agent 进程故障重启 | 从数据库恢复映射 | SandboxManager |

**watchdog 自毁机制**：
- sandbox-agent 维护最后请求时间戳
- 30 分钟无任何 HTTP 请求 → sandbox-agent 以 exit 0 退出
- 容器 restartPolicy 设为 OnFailure：exit 0 不重启（正常退出），exit 非 0 自动重启（异常崩溃）
- 这样编排平台能区分"该死"和"出故障了"

**孤儿容器兜底**：
- 创建容器和写数据库是两个独立操作，无法做成原子事务
- 如果容器创建成功但数据库写入失败 → 孤儿容器
- watchddog 保证了：即使出现孤儿，30 分钟后容器也会自毁（exit 0），不会永远占用资源

### 4.3 数据库映射表（永久记录）

数据库存储 thread_id 与容器标识的映射关系，**永久记录，不删除**。

映射表结构概念：

| 字段 | 说明 |
|------|------|
| thread_id | 会话标识 |
| container_id | 容器/Pod 标识 |
| status | 活跃 / 已销毁 |
| created_at | 创建时间 |

**永久记录的理由**：
- 审计追踪：保留完整的容器创建/销毁历史
- Agent 重启恢复：启动时从数据库加载所有映射，检查容器是否存活
  - 容器还活着 → 接着用，用户会话不中断
  - 容器已自毁 → 更新状态为已销毁，下次请求时重建
- GC 销毁容器时只更新 status，不删除记录

### 4.4 数据分离

| 数据类型 | 存储位置 | 管理者 |
|---------|---------|--------|
| 会话消息（messages） | PostgreSQL | Checkpointer |
| Agent 工作文件 | S3/MinIO | rclone mount |
| 会话-容器映射 | PostgreSQL | SandboxManager |
| 会话元数据（标题等） | 内存/数据库 | Session 管理 |

### 4.5 容器生命周期：销毁而非停止

**决策：容器用完即销毁（docker rm），不停止保留（docker stop）。**

容器有三种状态——Running（运行中）、Stopped（停止未销毁）、Removed（彻底删除）。在 FUSE 挂载 + STS 临时凭证的场景下，Stopped 状态有严重问题：

| 维度 | Stopped（停止保留） | Removed（销毁） |
|------|---------------------|-----------------|
| FUSE 挂载 | 进程被 kill，挂载点残留为僵尸状态（"Transport endpoint is not connected"），restart 后需重新挂载 | 挂载点随 namespace 自动清理 |
| STS 凭证 | 环境变量中的临时凭证可能已过期，Docker 不支持修改已停止容器的环境变量 | 无残留 |
| 磁盘 | 可写层保留（几 MB ~ 几 GB），100 个停止容器可占 10~100 GB | 可写层清除 |
| Docker 元数据 | `docker ps -a` 列表膨胀，影响 daemon 性能 | 干净 |
| 安全 | 环境变量中的临时凭证可通过 `docker inspect` 查看 | 一切随容器消失 |
| 恢复速度 | docker start 秒级，但需额外恢复逻辑 | docker create+start 3~5 秒 |

**结论**：FUSE 挂载的 stop/start 恢复逻辑复杂度远超重新创建容器的成本。销毁是正确选择。

重建成本（镜像已在本地缓存）：
- docker create + start ≈ 1~3 秒
- rclone mount ≈ 1~2 秒
- 总计 ≈ 3~5 秒，对新会话完全可接受

### 4.6 rclone 数据一致性

rclone mount 使用 VFS 缓存（`--vfs-cache-mode full`），数据先到缓存再异步上传到 S3。容器被销毁时缓存中未刷完的数据可能丢失。

**处理方式**：SandboxManager 销毁容器前，先通过 sandbox-agent 的 `/flush` API 触发 `rclone rc vfs/refresh` 强制刷新缓存，确保数据持久化后再销毁。对于 watchdog 自毁场景（Agent 已不在），少量数据丢失是可接受的边缘情况。

### 4.7 rclone 凭证续签策略

rclone mount 的 S3 凭证有 TTL，需要在容器生命周期内续签。

**验证结论**（rclone RC API 调研）：
- rclone **没有** `config/reconnect` 命令
- 凭证热更新的方法是 `config/update`（更新后端参数）+ `fscache/clear`（清除缓存的连接实例）
- 但这对运行中的 mount 是否真正生效需要实测验证

**分阶段策略**：

| 阶段 | STS TTL | 容器超时 | 是否需要续签 |
|------|---------|---------|-------------|
| Phase 1 | 2 小时 | 30 分钟 | 不需要（TTL >> 超时） |
| Phase 2+ | 1 小时 | 无限制（活跃用户） | 需要 |

**已验证**（2026-04-27，RustFS v1.0.0-alpha.90 + rclone v1.73.5）：

在带 FUSE 的真实 Docker 容器中，通过 HTTP RC API 完成了凭证热更新全流程验证：

1. 容器带 `--cap-add SYS_ADMIN --device /dev/fuse` 启动
2. `rclone mount --rc --rc-addr 127.0.0.1:5572 --rc-no-auth` 挂载 RustFS 前缀
3. 第一组 STS 凭证通过挂载点正常读写文件
4. `rclone rc config/update`（HTTP 模式）注入第二组凭证 → 配置已更新
5. `rclone rc fscache/clear`（HTTP 模式）清除连接缓存
6. 第二组凭证直接 S3 连接（`rclone ls`）正常
7. 第二组凭证通过挂载点读写正常（新文件写入 + 旧文件读取）

---

## 五、对象存储设计

### 5.1 Bucket 与前缀（按用户隔离）

```
Bucket: agent-sandboxes

Prefix: users/{user_id}/tasks/{thread_id}/
    ├── input/          ← 任务输入
    ├── output/         ← 任务输出
    └── ...             ← Agent 工作文件
```

关键设计决策：
- **按用户隔离路径前缀**：每个用户的文件限定在 `users/{user_id}/` 下，STS 临时凭证的 Policy 只授权该前缀
- S3 是扁平 K-V 系统，前缀不需要预创建，**零初始化成本**
- rclone mount 时只挂载当前 thread_id 对应的前缀

### 5.2 STS 临时凭证

沙箱容器内运行用户代码，用户代码可以通过 `/proc/<pid>/environ` 读取所有环境变量。因此：
- **长期凭证（AK/SK）绝对不能注入容器**
- **STS 临时凭证**是唯一安全的方式

STS（Security Token Service）各云厂商均有实现：
- AWS: STS AssumeRole
- 阿里云: STS AssumeRole
- 华为云: IAM 获取临时访问密钥
- MinIO: 兼容 AWS STS 协议

**STS 凭证的三重保障**：

| 维度 | 限制 | 效果 |
|------|------|------|
| 时间 | 1~2 小时自动过期 | 即使被窃取，窗口有限 |
| 空间 | Policy 限定 `users/{user_id}/*` | 只能读写自己的数据 |
| 权限 | 只授予 s3:GetObject/PutObject/DeleteObject/ListBucket | 无法管理 Bucket |

**凭证签发流程**：

```
1. 用户请求创建/使用沙箱
2. SandboxManager 调用 STS AssumeRole：
   - RoleArn: sandbox-access-role（预配置的受限角色）
   - Policy: 限定 Resource = "arn:aws:s3:::agent-sandboxes/users/{user_id}/*"
   - DurationSeconds: 7200（Phase 1: 2小时）
3. 获得临时凭证：临时AK + 临时SK + SessionToken
4. 将临时凭证作为环境变量注入容器
5. entrypoint.sh 用这些凭证配置 rclone mount
```

### 5.3 MinIO vs S3

| 维度 | MinIO（开发） | S3（生产） |
|------|--------------|-----------|
| 部署 | Docker 容器 | 云托管（AWS/华为 OBS 等） |
| rclone 配置 | `provider = Minio` | `provider = AWS` |
| STS 支持 | 兼容 AWS 协议 | 原生支持 |
| 代码差异 | 仅 rclone.conf 和 STS endpoint 不同 | 无 |

---

## 六、容器设计

### 6.1 容器内服务

sandbox-agent 提供：

```
POST /execute         # 执行 shell 命令
POST /ls              # 列目录
POST /read            # 读文件（支持分页）
POST /write           # 写文件
POST /edit            # 编辑文件（精确字符串替换）
POST /grep            # 文本搜索
POST /glob            # 通配符匹配
POST /upload          # 批量上传文件（HTTP body）
POST /download        # 批量下载文件
POST /flush           # 刷新 rclone VFS 缓存
POST /refresh-creds   # 接收 STS 凭证续签（Phase 2）
GET  /health          # 健康检查
```

技术栈：Python + FastAPI/uvicorn

### 6.2 容器内文件系统布局

bwrap 构建的沙箱文件系统（sandbox-agent 进程运行在其中）：

```
/workspace/              ← S3 挂载点（可读写）— Agent 的工作空间（$SANDBOX_WORKSPACE_DIR，默认 /workspace）
│   ├── input/          ← 调度系统下发的输入文件
│   ├── output/         ← Agent 产出的结果文件
│   └── ...             ← Agent 工作区
/skills/                 ← S3 挂载点（只读）— Skills 技能库（rclone --read-only）
│   ├── hello-skill/
│   │   ├── SKILL.md    ← Skill 元数据 + 使用说明
│   │   └── hello.py    ← 可执行脚本
│   └── web-research/
│       └── SKILL.md
/tmp/                    ← tmpfs（可读写，不持久化）
/usr/                    ← 只读 — 命令执行需要
/lib/                    ← 只读 — 共享库
/bin/                    ← 只读 — 基础命令
/etc/                    ← 只读 — 配置文件
/home/agent/             ← 只读 — gosu 切换用户需要
/proc/                   ← procfs
/dev/                    ← devtmpfs
```

bwrap 外部（容器真实文件系统）：

```
/sandbox_workspace/      ← rclone mount (S3 用户前缀)，被 bwrap --bind 到 /workspace
/sandbox_skills/         ← rclone mount (S3 skills/ 前缀)，被 bwrap --ro-bind 到 /skills
/home/agent/             ← agent 用户 home 目录
    ├── .config/rclone/  ← rclone 配置
    └── .cache/rclone/   ← rclone VFS 缓存
/tmp/                    ← rclone 配置文件等临时文件
```

> **路径隔离设计决策**（v0.4）：bwrap 做安全（文件系统隔离），API 白名单做访问控制（暴露 `/workspace`、`/tmp` 和 `/skills`），两者互补。详见 [重构方案](plans/sandbox-path-isolation-plan.md)。

> **Skills 挂载设计决策**（v0.5）：Skills 通过第二个 rclone mount 以只读方式挂载 `s3://agent-sandboxes/skills/` 前缀到 `/skills`。容器所有用户共享同一份 Skills（节省资源），且只读挂载防止 AI 误修改 Skills 文件。

### 6.3 容器创建参数

```yaml
environment:
  SANDBOX_SECRET: "<随机256-bit CSPRNG>"           # 一次性鉴权密钥
  SANDBOX_WORKSPACE_DIR: "/workspace"              # bwrap 内工作空间路径（可配置）
  AWS_ACCESS_KEY_ID: "<STS临时AK>"                  # STS 临时凭证
  AWS_SECRET_ACCESS_KEY: "<STS临时SK>"
  AWS_SESSION_TOKEN: "<STS SessionToken>"
  S3_BUCKET: "agent-sandboxes"
  S3_PREFIX: "users/{user_id}/tasks/{thread_id}/"
  RCLONE_RC_ADDR: "localhost:5572"                  # rclone RC API 地址
resources:
  cpu: "1"
  memory: "2GB"
  pids: 100
security:
  cap_drop: ALL
  cap_add: SYS_ADMIN                                # FUSE 需要
  devices: /dev/fuse
mounts:
  - type: tmpfs
    target: /tmp
    tmpfs_size: 512M
restart_policy: OnFailure                            # exit 0 不重启，非 0 自动重启
labels:
  type: sandbox
  thread-id: "{thread_id}"
  user-id: "{user_id}"
```

### 6.4 容器入口流程

```
entrypoint.sh:
  1. 生成 rclone 配置（使用环境变量中的 STS 临时凭证）
  2. 创建挂载点 /sandbox_workspace
  3. rclone mount S3 前缀到 /sandbox_workspace（启用 --rc 用于后续凭证续签）
  4. 等待挂载就绪（探测目录可访问）
  5. bwrap 构建沙箱环境：
     - --bind /sandbox_workspace → $SANDBOX_WORKSPACE_DIR（默认 /workspace）
     - 系统目录只读挂载（/usr /lib /bin /etc /home）
     - --chdir $SANDBOX_WORKSPACE_DIR
  6. sandbox-agent HTTP 服务在 bwrap 内启动（前台进程）
     ├── 监听 0.0.0.0:8000（文件操作/命令执行 API）
     ├── 路径白名单：只允许 $SANDBOX_WORKSPACE_DIR 和 /tmp
     ├── watchdog 协程：30 分钟无请求 → exit 0
     └── 鉴权中间件：比对 Bearer token 与 SANDBOX_SECRET
```

---

## 七、异常场景覆盖

| 场景 | 结果 | 机制 |
|------|------|------|
| Agent 正常运行，容器超时无活动 | GC 协程销毁容器，刷新缓存，更新数据库 status | SandboxManager |
| Agent 正常运行，容器进程崩溃 | 容器自动重启（exit 非 0） | 编排平台 |
| Agent 崩溃重启，容器还活着 | 从数据库恢复映射，接着用 | SandboxManager |
| Agent 崩溃重启，容器已自毁 | 从数据库恢复映射，连接失败 → 更新 status，下次请求重建 | SandboxManager |
| 容器创建成功，数据库写入失败 | 孤儿容器 → 30 分钟后 watchdog 自毁（exit 0） | sandbox-agent |
| 数据库写入成功，容器创建失败 | Agent 检测到容器不存在 → 更新 status | SandboxManager |
| Agent 长时间不可用 | 所有容器最终被 watchdog 自毁 | sandbox-agent |
| STS 凭证过期（Phase 1） | 不会发生（TTL 2h > 容器超时 30min） | — |
| STS 凭证即将过期（Phase 2） | Backend 推送新凭证到 sandbox-agent，调用 rclone RC 更新 | SandboxManager |
| 凭证热更新失败（Phase 2） | 销毁旧容器，创建新容器（3~5 秒） | SandboxManager |
| 用户代码窃取环境变量 | Secret 无法外传（网络隔离），STS 凭证限定路径+TTL，影响有限 | 多层防御 |

---

## 八、安全设计

### 8.1 纵深防御架构（5 层）

```mermaid
graph LR
    User["👤 用户浏览器"] -->|"HTTPS"| L1

    subgraph L1["① Nginx"]
        N["JWT 验证 + 速率限制"]
    end

    L1 -->|"内部 HTTP"| L2

    subgraph L2["② FastAPI 后端"]
        B["用户认证 / 权限校验<br/>STS 签发 / Secret 管理"]
    end

    L2 -->|"隔离网络"| L3

    subgraph L3["③ 网络隔离"]
        Net["独立 bridge / NetworkPolicy<br/>仅允许 Backend → 沙箱"]
    end

    L3 --> L4

    subgraph L4["④ Ephemeral Secret"]
        S["256-bit 随机 Secret<br/>hmac.compare_digest"]
    end

    L4 --> L5

    subgraph L5["⑤ 容器加固"]
        H["非 root / cap-drop=ALL<br/>bwrap 文件系统隔离 / API 白名单 / STS 限定"]
    end
```

### 8.2 容器 API 鉴权：Ephemeral Secret + NetworkPolicy

**核心原则：沙箱不需要知道"用户是谁"，只需确认"请求来自合法的控制面"。**

用户认证和沙箱授权是两段独立的信任关系：

```
用户 ←──(JWT/Cookie)──→ Agent App ←──(Ephemeral Secret)──→ 沙箱
      第 1 段：用户身份                  第 2 段：服务授权
```

**为什么不用 JWT 透传到沙箱**：
- 沙箱是极其简单的一对一信任关系（一个 Backend 对一个容器），不需要 JWT 的复杂性
- Agent App 必须维护 thread_id → 容器地址的映射，多存一个 Secret 的边际成本为零
- JWT 解析库增加沙箱攻击面，时钟同步问题影响过期判断

**Ephemeral Secret 方案**：

```
创建阶段：
  Backend:
    1. secret = CSPRNG(32 bytes)  # 生成 256-bit 随机密钥
    2. 创建容器，注入 SANDBOX_SECRET=secret
    3. 在内存/Redis 中维护映射：thread_id → {container_addr, secret}

调用阶段：
  Backend:
    1. 查找 thread_id 对应的容器地址和 secret
    2. HTTP POST http://{container_addr}:8000/execute
       Header: Authorization: Bearer {secret}

  sandbox-agent:
    1. 取出 Authorization header 中的 token
    2. hmac.compare_digest(token, os.environ["SANDBOX_SECRET"])
    3. 匹配 → 放行，不匹配 → 403
```

**安全性分析**：

SANDBOX_SECRET 存储在环境变量中，用户代码可以通过 `os.environ` 读取。但这不构成安全威胁：
1. Secret 只能访问本容器自身——沙箱间网络隔离，无法用此 Secret 访问其他容器
2. 容器外发流量被 NetworkPolicy 限制为只能到对象存储端点——无法将 Secret 外传
3. Secret 随容器销毁自动失效
4. 即使以上防线全部被突破，STS 凭证也限定了只能访问该用户自己的数据

### 8.3 网络隔离实现

**Docker 环境**：

```bash
# 为每个沙箱创建独立的 bridge network
docker network create --internal sandbox-net-{thread_id}
# --internal: 禁止外网访问，只允许容器间通信
# 但由于每个沙箱独占一个 network，沙箱间也不可互访

# 需要访问 S3 时，通过 --add-host 或额外网络接口配置
```

**K8s 环境（NetworkPolicy）**：

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: default-deny-all-sandbox
  namespace: sandboxes
spec:
  podSelector:
    matchLabels:
      type: sandbox
  policyTypes:
    - Ingress
    - Egress
  ingress:
    - from:
        - podSelector:
            matchLabels:
              role: agent-app
      ports:
        - protocol: TCP
          port: 8000
  egress:
    - to:
        - ipBlock:
            cidr: 10.0.0.0/8    # S3 内网地址
      ports:
        - protocol: TCP
          port: 443
```

> **注意**：K8s NetworkPolicy 需要 CNI 插件支持。Calico / Cilium 支持，Flannel **不支持**。

---

## 九、实施路线图

### Phase 1：基础设施搭建

- [x] MinIO 部署（Docker Compose），启用 STS 兼容接口
- [x] sandbox-agent 最小实现（`/execute` + `/health` + watchdog + Bearer 鉴权）
- [x] 容器镜像构建（Dockerfile + entrypoint.sh + rclone + bwrap）
- [x] rclone mount 验证（STS 临时凭证挂载指定前缀）
- [x] Docker 网络隔离验证（独立 bridge network）

### Phase 2：核心后端实现

- [x] 数据库映射表设计
- [x] DockerSandboxBackend 实现（SandboxBackendProtocol）
- [x] SandboxManager 实现（创建/获取/销毁/GC/数据库读写/启动恢复/STS 签发）
- [x] sandbox-agent 完整 API（ls/read/write/edit/grep/glob/upload/download/flush）
- [x] Agent 集成改造（backend_factory）
- [x] 路径隔离重构（bwrap + API 白名单，v0.4）

### Phase 3：生产化

- [ ] K8s 部署配置（Pod 模板、Service、NetworkPolicy）
- [ ] STS 凭证续签机制（rclone RC config/update + fscache/clear）
- [ ] 安全加固（seccomp profile、网络策略、非 root 用户）
- [ ] 监控和日志方案
- [ ] 性能测试与优化

---

## 十、Skills 挂载设计

### 10.1 背景

DeepAgents 的 SkillsMiddleware 通过 `backend.ls()` + `backend.download_files()` 扫描和加载 Skills 文件（SKILL.md）。为了使这一机制在 Docker 沙箱环境中正常工作，需要在容器内提供 Skills 文件的访问路径。

### 10.2 设计方案

在沙箱容器中启动**第二个 rclone mount 进程**，将 S3 的 `skills/` 前缀以只读方式挂载到容器内，通过 bwrap 绑定到 `/skills` 路径。

```mermaid
graph TB
    subgraph Host["宿主机"]
        SK["skills/ 目录<br/>（项目工程）"]
        US["scripts/upload_skills.py<br/>（同步到 S3）"]
    end

    subgraph S3["对象存储"]
        SP["s3://agent-sandboxes/skills/<br/>hello-skill/SKILL.md<br/>web-research/SKILL.md"]
    end

    subgraph Container["沙箱容器"]
        subgraph bwrap["bwrap 沙箱"]
            WS["/workspace ← S3 用户前缀<br/>（可读写）"]
            SKM["/skills ← S3 skills/ 前缀<br/>（只读）"]
        end
        RC1["rclone mount #1<br/>用户工作区"]
        RC2["rclone mount #2<br/>Skills 只读"]
    end

    SK --> US --> SP
    SP --> RC1 --> WS
    SP --> RC2 --> SKM
```

### 10.3 修改清单

| 文件 | 修改内容 |
|------|----------|
| `sandbox_agent/entrypoint.sh` | 添加第二个 rclone mount（`skills/` → `/sandbox_skills`），bwrap 添加 `--ro-bind /sandbox_skills /skills` |
| `sandbox_agent/handlers.py` | `_ALLOWED_PREFIXES` 添加 `/skills`（只读路径） |
| `src/agent/sandbox/sts.py` | STS 策略添加 `skills/*` 的 `s3:GetObject` + `s3:ListBucket` 只读权限 |
| `skills/` | 项目 Skills 目录，通过 `scripts/upload_skills.py` 同步到 S3 |
| `scripts/upload_skills.py` | 递归上传 Skills 到 S3，MD5 hash 去重 |

### 10.4 STS 策略变更

Skills 挂载使用与用户工作区相同的 STS 凭证，需要在策略中额外授权 `skills/` 前缀的只读权限：

```json
{
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject", "s3:ListBucket"],
      "Resource": ["arn:aws:s3:::agent-sandboxes/users/{user_id}/*", "arn:aws:s3:::agent-sandboxes"]
    },
    {
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:ListBucket"],
      "Resource": ["arn:aws:s3:::agent-sandboxes/skills/*", "arn:aws:s3:::agent-sandboxes"]
    }
  ]
}
```

### 10.5 Skills 管理流程

1. 开发者在项目 `skills/` 目录下创建/修改 Skill
2. 运行 `scripts/upload_skills.py` 同步到 S3
3. 新启动的沙箱容器自动挂载最新的 Skills
4. 已运行的容器需要重启才能获取更新的 Skills

### 10.6 验证结果

2026-05-08 完成验证，全部 6 项测试通过：

| 测试项 | 结果 | 说明 |
|--------|------|------|
| `/workspace` 读写 | ✅ | 原有功能不受影响 |
| `/skills` 目录列举 | ✅ | `backend.ls("/skills")` 返回所有 Skill 目录 |
| `/skills` 读取 SKILL.md | ✅ | `backend.read()` 正常读取 Skill 文件内容 |
| `/skills` 只读验证 | ✅ | `--read-only` 挂载生效，写入被拒绝 |
| Skills 脚本执行 | ✅ | 直接执行 `/skills/hello-skill/hello.py` 成功 |
| download_files 兼容 | ✅ | SkillsMiddleware 依赖的 `download_files` 接口正常 |

验证脚本位于 `experiments/sandbox_skills/`：
- `verify_s3_skills_read.py` — 从 S3 直接读取 Skills 文件
- `verify_sandbox_skills_mount.py` — 沙箱挂载完整验证（6 项测试）
- `verify_fused_skills.py` — 融合方案端到端验证（4 项测试）
