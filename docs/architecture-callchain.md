# 项目架构与调用链路

## 1. 设计分层

```mermaid
graph TB
    subgraph 前端层["🎨 前端层"]
        UI["React SPA<br/>web/"]
    end

    subgraph 入口层["🚪 入口 / 路由层"]
        main["FastAPI App<br/>src/main.py"]
        agent_router["Agent 路由<br/>src/agent/agent.py<br/>POST /agent/chat"]
        sandbox_router["沙箱路由<br/>src/agent/sandbox/routes.py<br/>GET/POST /sandbox/*"]
    end

    subgraph 智能体层["🧠 Agent 智能体层"]
        agent_build["Agent 构建<br/>_build_agent_with_streaming_task()"]
        middleware["中间件链<br/>SkillsMiddleware<br/>FilesystemMiddleware<br/>TodoListMiddleware<br/>PatchToolCallsMiddleware"]
        sse["SSE 流式推送<br/>sse_events.py"]
        llm["LLM 模型<br/>llm_patch.py<br/>PatchedChatOpenAI"]
        session["会话管理<br/>session_repo.py"]
    end

    subgraph 技能层["📋 Skill 技能层"]
        skill_dir["skills/ 目录"]
        invoice_skill["invoice-analysis<br/>SKILL.md"]
        hello_skill["hello-skill<br/>SKILL.md"]
    end

    subgraph 本体层["🔗 本体层 (Ontology)"]
        ttl_onto["invoice-ontology.ttl<br/>类/属性/Action 框架"]
        ttl_actions["invoice-actions.ttl<br/>6 个 AnalysisAction 实例"]
        fuseki["Apache Jena Fuseki<br/>SPARQL 端点 :3030"]
    end

    subgraph 执行层["⚡ Action 执行层"]
        action_discovery["Action 发现<br/>SPARQL 查询匹配"]
        action_exec["执行 :sparqlQuery<br/>数据提取"]
        action_reason[":reasoningPrompt<br/>推理分析"]
        action_output["生成报告<br/>Markdown + ECharts"]
    end

    subgraph 沙箱层["🔒 沙箱执行层"]
        sandbox_mgr["SandboxManager<br/>manager.py"]
        backend["DockerSandboxBackend<br/>backend.py"]
        docker["Docker 容器<br/>sandbox-agent"]
        handlers["handlers.py<br/>execute/ls/read/write"]
        bwrap["bwrap 沙箱<br/>安全隔离"]
    end

    subgraph 基础设施层["💾 基础设施层"]
        pg[("PostgreSQL<br/>:5432<br/>会话 & 沙箱映射")]
        s3[("RustFS/MinIO<br/>S3 :9000<br/>Skills + 文件存储")]
    end

    UI --> main
    main --> agent_router
    main --> sandbox_router
    agent_router --> agent_build
    agent_build --> middleware
    agent_build --> sse
    middleware --> llm
    middleware --> session
    middleware -.->|SkillsMiddleware 自动发现| skill_dir
    skill_dir --> invoice_skill
    skill_dir --> hello_skill
    invoice_skill -.->|curl SPARQL| fuseki
    fuseki --> ttl_onto
    fuseki --> ttl_actions
    ttl_actions --> action_discovery
    action_discovery --> action_exec
    action_exec --> action_reason
    action_reason --> action_output
    middleware --> sandbox_mgr
    sandbox_mgr --> backend
    backend --> docker
    docker --> handlers
    handlers --> bwrap
    sse --> pg
    sandbox_mgr --> pg
    sandbox_mgr --> s3
```

---

## 2. 完整调用链路（以"供应商采购排名"为例）

```mermaid
sequenceDiagram
    actor User as 👤 用户
    participant FE as 🎨 前端
    participant API as 🚪 POST /agent/chat
    participant Chat as 🧠 chat() 函数
    participant Build as 🧠 _build_agent_with_streaming_task
    participant SM as 📋 SkillsMiddleware
    participant Agent as 🧠 LLM Agent
    participant Sandbox as 🔒 Docker Sandbox
    participant Fuseki as 🔗 Fuseki SPARQL
    participant Onto as 🔗 本体 Action 实例

    Note over User,Onto: 示例查询："帮我分析一下哪个供应商开票金额最多"

    User->>FE: 输入问题
    FE->>API: POST /agent/chat {session_id, message}
    API->>Chat: chat(req)

    Chat->>Chat: 创建/获取沙箱容器
    Chat->>Build: _build_agent_with_streaming_task()
    Build->>Build: 注册中间件链
    Build->>SM: SkillsMiddleware(sources=["/skills"])
    Note over SM: 自动扫描 /skills/*/SKILL.md
    SM-->>Build: 发现 invoice-analysis 等技能

    Build->>Agent: create_agent(model, tools, middleware)
    Build-->>Chat: 返回 agent + 流式 task_tool

    Chat->>Agent: agent.astream(user_message)
    Note over Agent: 开始 SSE 流式响应

    rect rgb(240, 248, 255)
        Note over Agent,Onto: 📋 Phase 1 — Skill 触发 & Action 发现
        Agent->>Agent: 语义匹配 → 触发 invoice-analysis 技能
        Agent->>Sandbox: write_file("SKILL.md 内容")
        Note over Agent: 按 SKILL.md 指令执行 Phase 1

        Agent->>Sandbox: execute_command("curl Fuseki SPARQL")
        Sandbox->>Fuseki: SPARQL: SELECT ?action WHERE { ?action a :AnalysisAction }
        Fuseki->>Onto: 查询 invoice-actions.ttl
        Onto-->>Fuseki: 返回 6 个 Action 实例
        Fuseki-->>Sandbox: JSON 结果 ["action_supplier_ranking", ...]
        Sandbox-->>Agent: 输出结果

        Agent->>Agent: LLM 语义匹配<br/>"供应商采购排名" → action_supplier_ranking
        Note over Agent: 匹配依据：<br/>:actionDescription = "按供应商统计采购金额排名"<br/>:intentKeywords = "供应商, 采购, 排名"
    end

    rect rgb(255, 248, 240)
        Note over Agent,Onto: ⚡ Phase 2 — 执行 Action SPARQL
        Agent->>Sandbox: execute_command("curl Fuseki - :sparqlQuery")
        Sandbox->>Fuseki: Action 的 :sparqlQuery<br/>(按 supplier 聚合金额排名)
        Fuseki-->>Sandbox: JSON [{company:"A", total:500万}, ...]
        Sandbox-->>Agent: 查询结果数据
    end

    rect rgb(240, 255, 240)
        Note over Agent: 📊 Phase 3 — 推理 & 报告生成
        Agent->>Agent: 按 :reasoningPrompt 框架分析数据
        Note over Agent: 推理提示词："分析供应商集中度、<br/>识别主要供应来源、评估风险"
        Agent->>Agent: 生成 Markdown 报告内容
        Agent->>Sandbox: write_file("chart.html")
        Note over Sandbox: 写入 ECharts 饼图代码<br/>(按 :outputChartType = "pie")
    end

    Agent-->>Chat: SSE 事件流 (on_text, tool_call, skill_used...)
    Chat-->>API: StreamingResponse(SSE)
    API-->>FE: SSE 流式推送
    FE-->>User: 渲染报告 + 饼图
```

---

## 3. 分层职责详表

| 层次 | 目录 / 文件 | 核心职责 | 关键类/函数 |
|------|-------------|----------|-------------|
| **入口层** | `src/main.py` | FastAPI 应用组装、生命周期、GC | `lifespan()`, `_sandbox_gc_loop()` |
| **路由层** | `src/agent/agent.py` | REST API 暴露 (`/agent/*`) | `chat()` [L531], `create_session()` [L396] |
| **Agent 层** | `src/agent/agent.py` | LLM Agent 构建、SSE 流式 | `_build_agent_with_streaming_task()` [L279] |
| **LLM 层** | `src/agent/llm_patch.py` | DeepSeek thinking 模式适配 | `PatchedChatOpenAI` |
| **会话层** | `src/agent/session_repo.py` | PostgreSQL 会话 CRUD | `SessionRepository` |
| **SSE 层** | `src/agent/sse_events.py` | 事件格式化、工具中文映射 | `format_sse_event()` |
| **Skill 层** | `skills/` (S3 挂载) | 技能定义与自动发现 | `SkillsMiddleware` |
| **本体层** | `ontology/` + `jena/` | RDF 本体定义 + SPARQL 服务 | `:AnalysisAction`, `:sparqlQuery` |
| **沙箱层** | `src/agent/sandbox/` | Docker 容器生命周期、代码执行 | `SandboxManager`, `DockerSandboxBackend` |
| **沙箱执行层** | `sandbox_agent/` | 沙箱内 HTTP 服务 | `handlers.py` (execute/ls/read/write) |
| **配置层** | `src/config/` | Pydantic Settings 环境变量 | `LLMConfig`, `SandboxConfig` |

---

## 4. 本体 Action 实例对照（6 个预置 AnalysisAction）

| Action ID | 名称 | SPARQL 语义 | 图表 | 优先级 |
|-----------|------|-------------|------|--------|
| `action_overall_summary` | 整体汇总统计 | 统计总发票数、总金额、平均税额等 | none | 110 |
| `action_supplier_ranking` | 供应商采购排名 | 按销方聚合金额排序 | pie | 100 |
| `action_red_invoice_detect` | 发票异常检测 | 筛选红字发票 / 高风险发票 | bar | 90 |
| `action_monthly_trend` | 月度发票趋势 | 按月份聚合金额 | line | 85 |
| `action_company_trend` | 单公司采购趋势 | 按购方+月份聚合 | line | 80 |
| `action_top_invoices` | 大额发票 Top-N | 按金额降序 TOP N | bar | 70 |

---

## 5. Skill → Action 调用流程核心代码路径

```
用户输入 "供应商采购排名"
  │
  ├─ [1] src/agent/agent.py:chat()                     ← SSE 端点入口
  ├─ [2] src/agent/agent.py:_build_agent_with_streaming_task()
  │       └─ SkillsMiddleware(sources=["/skills"])      ← 自动发现技能
  ├─ [3] skills/invoice-analysis/SKILL.md               ← LLM 按 SysPrompt 匹配并加载
  │       Phase 1: curl Fuseki → 查询所有 :AnalysisAction
  ├─ [4] ontology/invoice-actions.ttl                   ← 返回 action_supplier_ranking
  │       :actionName "供应商采购排名"
  │       :intentKeywords "供应商, 采购, 排名, Top..."
  ├─ [5] LLM 语义匹配 → 选定 action_supplier_ranking
  │       Phase 2: 执行 :sparqlQuery → 数据提取
  ├─ [6] sandbox_agent/handlers.py:execute()            ← 沙箱内执行 curl
  ├─ [7] Fuseki SPARQL → 按 :reasoningPrompt 推理
  │       Phase 3: 生成 Markdown + ECharts pie 图
  └─ [8] src/agent/sse_events.py                        ← SSE 流式返回前端
```
