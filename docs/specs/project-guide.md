# 项目结构与构建指南

## 技术栈

- 后端：Python 3.12+, FastAPI, Uvicorn, LangChain, DeepAgents, Pydantic Settings
- 前端：Vite 5, React 18, TypeScript, Ant Design 5, ECharts 5, Zustand
- 沙箱：Docker, sandbox-agent（独立 Python 服务）
- 存储：PostgreSQL, RustFS（MinIO 兼容）
- 包管理：后端 uv，前端 npm

## 项目结构

```
agent_demo/
├── .env                  # 环境变量（不纳入版本控制）
├── env.sample            # 环境变量示例
├── pyproject.toml        # Python 依赖配置
├── uv.lock               # uv 锁文件
├── AGENTS.md             # 代理记忆入口
├── docs/                 # 设计文档
├── web/                  # 前端 Vite 项目
│   ├── package.json
│   ├── vite.config.ts
│   ├── tsconfig.json
│   ├── index.html
│   └── src/
│       ├── main.tsx
│       ├── App.tsx
│       ├── api/          # HTTP/SSE 封装
│       ├── store/        # Zustand 状态管理
│       ├── theme/        # 主题配置
│       ├── components/   # React 组件
│       ├── utils/        # 工具函数
│       └── styles/       # 全局样式
├── src/                  # 后端 Python
│   ├── main.py           # FastAPI 应用入口
│   ├── config/
│   │   ├── __init__.py
│   │   └── config.py     # Pydantic Settings 配置
│   ├── agent/
│   │   ├── __init__.py
│   │   ├── agent.py      # Agent 核心逻辑 + Session 管理
│   │   └── sandbox/      # Docker 沙箱管理
│   │       ├── backend.py     # DockerSandboxBackend (SandboxBackendProtocol)
│   │       ├── manager.py     # SandboxManager 容器生命周期
│   │       ├── docker_client.py  # Docker API 封装
│   │       ├── db.py          # PostgreSQL 映射表
│   │       ├── routes.py      # 沙箱管理 HTTP 接口
│   │       ├── sts.py         # STS 临时凭证
│   │       ├── models.py      # ContainerInfo 数据模型
│   │       └── exceptions.py  # 自定义异常
│   └── static/           # 旧前端（已废弃）
├── sandbox_agent/        # 容器内沙箱 Agent（独立项目）
│   ├── pyproject.toml
│   ├── Dockerfile
│   ├── sandbox_agent/
│   │   ├── app.py        # FastAPI 入口
│   │   ├── handlers.py   # 文件/命令 API
│   │   ├── auth.py       # Bearer 鉴权
│   │   ├── watchdog.py   # 超时自毁
│   │   └── entrypoint.sh # rclone mount + 启动
├── skills/               # Skills 技能库（上传到 S3 供沙箱挂载）
├── scripts/              # 运维脚本
│   ├── upload_skills.py  # 同步 skills/ 到 S3
│   └── reset_system.py   # 用于清除测试数据（谨慎使用，它会删除所有数据）
├── deploy/               # 开发环境部署
│   ├── docker-compose.yaml
│   └── init.sql
└── tests/                # 测试
    ├── conftest.py
    └── unit/
        ├── test_sandbox_agent.py
        ├── test_manager.py
        └── test_sts.py
```

### 目录用途规范

| 目录 | 用途 | 说明 |
|------|------|------|
| `docs/plans/` | 计划和规划说明书 | 实施计划、开发规划等正式文档 |
| `docs/design/` | 设计文档 | 含 `mockups/` 子目录存放 UI 样例 |
| `docs/specs/` | 规格说明 | 项目结构、编码标准等规范文档 |
| `docs/standards/` | 开发标准 | 编码风格等 |
| `docs/references/` | 参考资料 | 框架源码分析等参考文档 |
| `experiments/` | 验证和探索 | 按功能模块创建子目录（如 `chat-enhancement/`），存放验证脚本、调研报告、可行性分析等 |
| `skills/` | Agent Skills 技能库 | 每个 Skill 是一个子目录，包含 `SKILL.md`（元数据+使用说明）和可选的脚本文件。通过 `scripts/upload_skills.py` 同步到 S3，沙箱容器启动时 rclone 只读挂载到 `/skills` |
| `scripts/` | 运维脚本 | `upload_skills.py` 将 skills/ 同步到 S3（支持 hash 去重） |
| `.superpowers/` | 工具临时文件 | 不纳入 git，已确认的内容需复制到 `docs/design/` 等正式目录 |

## 构建与运行命令

### 后端

```bash
uv sync                                          # 安装依赖
uv run python src/main.py                        # 启动服务
uv run uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload
```

### 前端

```bash
cd web/
npm install                                       # 安装依赖
npm run dev                                       # 开发模式（代理到后端 8000）
npm run build                                     # 构建产物到 web/dist/
```

### 环境变量

复制 `env.sample` 为 `.env` 并填写实际值：

```
LLM_NAME=glm-5
LLM_API_BASE="https://open.bigmodel.cn/api/paas/v4/"
LLM_API_KEY="your-api-key-here"
```

开发环境 RustFS/PostgreSQL 配置参见 `deploy/docker-compose.yaml`。

## 代码检查与测试

```bash
uv run ruff check src/                     # 后端 lint
uv run ruff format src/                    # 后端格式化
cd web/ && npx tsc --noEmit                # 前端类型检查
uv run pytest tests/ -v                    # 运行测试
```
