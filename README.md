# 反洗钱智能助手 (AML Intelligence Assistant)

银行反洗钱业务智能助手，基于 FastAPI + DeepAgents(LangChain) 实现与大模型的对话交互，支持代码执行沙箱、会话持久化、图表渲染等核心功能。

## 技术栈

| 层级 | 技术 |
|------|------|
| 后端 | FastAPI + DeepAgents 0.5.1 (LangChain) |
| 大模型 | 智谱 GLM (ChatOpenAI compatible) |
| 数据库 | PostgreSQL (会话持久化 + LangGraph Checkpoint) |
| 沙箱 | Docker 容器 (代码执行环境) |
| 对象存储 | RustFS / MinIO (S3 兼容，沙箱持久化存储) |
| 前端 | Vite + React 18 + TypeScript |
| UI 组件 | Ant Design 5 |
| 图表 | ECharts (via echarts-for-react) |
| Markdown | react-markdown + remark-gfm + rehype-highlight |

## 项目结构

```
agent_demo/
├── src/                    # 后端源码
│   ├── main.py            # FastAPI 入口
│   ├── config/            # 配置管理
│   └── agent/
│       ├── agent.py       # Agent 路由 & 核心逻辑
│       ├── session_repo.py # 会话 Repository
│       └── sandbox/       # Docker 沙箱相关
│           ├── backend.py      # SandboxBackendProtocol 实现
│           ├── manager.py      # 沙箱生命周期管理
│           ├── docker_client.py # Docker API 封装
│           └── db.py           # 沙箱会话映射 DB
├── web/                    # 前端源码 (React)
│   └── src/
│       ├── api/           # API 客户端
│       ├── components/    # React 组件
│       │   └── Chat/     # 聊天相关组件
│       ├── store/         # Zustand 状态管理
│       └── utils/         # 工具函数 (chartParser 等)
├── docs/                   # 设计文档
├── sandbox_agent/         # 沙箱内运行的 Agent 代码
└── tests/                  # 测试
```

## 快速启动

### 环境要求

- uv 使用它来管理python以及相关依赖
- Python 3.12+
- Node.js 18+
- Docker
- PostgreSQL
- RustFS 或 MinIO (S3 兼容存储)
- wls ubuntu 22+(注意需要开启root权限)
### 环境准备
- 安装docker，打开**WSL integration** 并给docker配置好科学上网代理,**否则无法正常下载镜像**,
- 下载 **rustfs/rustfs**, **postgres** 
```bash
cd sandbox_agent
docker build -t sandbox-agent .
cd deploy
docker compose up -d 
docker cp ./init.sql postgres:/init.sql
docker exec postgres psql -U myuser -d postgres -f /init.sql
```
### 后端

```bash
cd agent_demo
uv sync
source .venv/bin/activate
PYTHONPATH=src uvicorn src.main:app --host 0.0.0.0 --port 8000
```

### 前端

```bash
cd web
npm install
npm run dev
```

## 核心功能

### 对话与持久化

- 多会话支持，每个会话独立隔离
- 基于 PostgreSQL 的 LangGraph Checkpoint 持久化

### 沙箱执行

- Docker 容器隔离执行用户代码
- 工作空间持久化 (S3/RustFS)
- 支持 Python 代码执行、文件操作
- Per-Session 或 Per-Task 容器生命周期

### 图表渲染

- 大模型输出 ` ```chart {...} ``` ` 格式自动解析
- 支持折线图、柱状图、饼图、关系图
- 流式输出时图表渐进式渲染


## 设计文档

| 文档 | 内容 |
|------|------|
| `docs/deepagent-source-analysis.md` | DeepAgents 0.5.1 源码分析 |
| `docs/docker-sandbox-design.md` | Docker 沙箱架构设计 |
| `docs/api-design.md` | 后端 API 设计 |
| `docs/auth-design.md` | 鉴权设计 |

## AI开发规范

- 所有交互使用中文
- 动手前先出方案，用户确认后再实施
- 禁止在宿主机安装全局工具
- 架构图使用 Mermaid，禁止 ASCII art
