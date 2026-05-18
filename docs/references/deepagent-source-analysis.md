# DeepAgent (deepagents) 框架源码分析

> 版本: 0.5.1 | 分析日期: 2026-04-20
> 项目路径: /root/agent_demo/.venv/lib/python3.13/site-packages/deepagents/

---

## 一、框架定位

DeepAgent (包名 deepagents) 是 LangChain 官方推出的一个 **高层 Agent 封装框架**，构建在 LangGraph 之上。
它的核心入口是 `create_deep_agent()`，内部调用 LangChain 的 `create_agent()`，最终返回一个 `CompiledStateGraph`。

依赖关系链：
```
DeepAgent (deepagents)
  └─ LangChain (langchain) — create_agent, AgentState, Middleware 体系
      └─ LangGraph (langgraph) — StateGraph, Checkpointer, Store, Runtime
          └─ LangChain Core (langchain_core) — 底层消息、工具、Runnable
```

## 二、核心概念与模块

### 2.1 Backend（文件存储后端）

**定位**: Backend 是 DeepAgent 提出的概念，是一个 **统一的文件操作抽象层**。
它为 Agent 提供读写文件的能力，定义在 `backends/protocol.py` 中的 `BackendProtocol`。

**核心接口**（BackendProtocol 抽象类）：
- `ls(path)` → LsResult           # 列目录
- `read(file_path, offset, limit)` → ReadResult  # 读文件
- `write(file_path, content)` → WriteResult      # 写文件
- `edit(file_path, old_string, new_string)` → EditResult  # 编辑文件
- `grep(pattern, path, glob)` → GrepResult       # 搜索
- `glob(pattern, path)` → GlobResult             # 模式匹配
- `upload_files(files)` / `download_files(paths)` # 批量操作

**具体实现**（6种）：

| 实现类 | 文件 | 存储位置 | 持久性 | 跨线程 |
|--------|------|----------|--------|--------|
| `StateBackend` | backends/state.py | LangGraph state 的 `files` channel | 随 checkpoint 持久化 | 否（线程隔离） |
| `StoreBackend` | backends/store.py | LangGraph 的 `BaseStore` | 持久化 | 是（跨线程共享） |
| `FilesystemBackend` | backends/filesystem.py | 真实磁盘文件系统 | 持久化 | 是 |
| `LocalShellBackend` | backends/local_shell.py | 本地 shell 执行环境 | 持久化 | 是 |
| `CompositeBackend` | backends/composite.py | 按路径前缀路由到不同 backend | 取决于路由 | 取决于路由 |
| `LangSmithSandbox` | backends/langsmith.py | LangSmith 远程沙箱 | 远程持久化 | 是 |

**默认行为**: 如果不传 `backend` 参数，`create_deep_agent()` 默认使用 `StateBackend()`。

### 2.2 StateBackend 的工作原理（重点）

StateBackend 是最常用的 backend，它的存储机制 **直接依赖 LangGraph 的 Checkpoint 系统**：

1. **读文件**: 通过 `CONFIG_KEY_READ`（Pregel 内部通道）读取 `files` channel 的值
   - 实际上就是读取当前 checkpoint 中的 `files` 字段
   - `fresh=False` 读取的是当前 superstep 开始时的快照

2. **写文件**: 通过 `CONFIG_KEY_SEND` 向 `files` channel 发送更新
   - 写入在 node 边界（checkpoint 保存点）才真正生效
   - `files` channel 使用 dict-merge reducer，只传变化的文件

3. **与 Checkpointer 的关系**: StateBackend 的文件数据存在 graph state 的 `files` 字段中，
   而 checkpointer 负责在每步执行后将整个 state（包含 messages、files、todos 等）保存为 checkpoint。
   **所以 StateBackend 的文件天然跟着 checkpoint 一起持久化和恢复**。

### 2.3 StoreBackend 的工作原理

StoreBackend 使用 LangGraph 的 `BaseStore`（独立于 checkpoint 的持久化存储）：

- 数据通过 `store.put(namespace, key, value)` / `store.get(namespace, key)` 操作
- 按 namespace 隔离，支持跨线程共享
- 适合存储需要在不同会话间共享的知识库、记忆等

### 2.4 Middleware（中间件）

DeepAgent 的中间件体系扩展了 LangChain 的 `AgentMiddleware`，为 Agent 添加各种能力：

| 中间件 | 功能 |
|--------|------|
| `FilesystemMiddleware` | 注入文件操作工具（ls, read_file, write_file, edit_file, glob, grep） |
| `SubAgentMiddleware` | 注入 `task` 工具，支持调用子 Agent |
| `SummarizationMiddleware` | 长对话自动摘要 |
| `MemoryMiddleware` | 加载 AGENTS.md 等记忆文件到 system prompt |
| `SkillsMiddleware` | 加载技能文件 |
| `TodoListMiddleware` | 注入 `write_todos` 工具 |
| `PatchToolCallsMiddleware` | 修复工具调用问题 |
| `HumanInTheLoopMiddleware` | 人工审核中断 |
| `AnthropicPromptCachingMiddleware` | Anthropic 缓存优化 |

### 2.5 graph.py — create_deep_agent() 流程

```
输入: model, tools, system_prompt, middleware, subagents, checkpointer, store, backend, ...

1. model 解析（默认 claude-sonnet-4-6）
2. backend 解析（默认 StateBackend()）
3. 构建通用子 Agent 的中间件栈
4. 处理 subagents 配置
5. 构建主 Agent 中间件栈:
   [TodoList] → [Skills] → [Filesystem(backend)] → [SubAgent] → [Summarization] 
   → [PatchToolCalls] → [AsyncSubAgent] → [用户中间件] → [AnthropicCache] → [Memory] → [HumanInTheLoop]
6. 拼接 system_prompt + BASE_AGENT_PROMPT
7. 调用 LangChain 的 create_agent()，传入 checkpointer 和 store
8. 设置 recursion_limit=9999
9. 返回 CompiledStateGraph
```

## 三、Backend vs Checkpoint 的关系与区别

### 3.1 Checkpoint（LangGraph 的概念）

**定义**: Checkpoint 是 LangGraph 的 **状态快照机制**。在 StateGraph 每个节点执行完毕后，
将整个 state（messages, files, todos 等）保存为一个 checkpoint。

**关键属性**:
- 按 `thread_id` 隔离（每个会话独立）
- 记录完整的状态历史（支持 time-travel 调试）
- 由 `Checkpointer` 实现（MemorySaver, SqliteSaver, PostgresSaver 等）
- 包含 messages、files、todos 等所有 state channel 的值

### 3.2 Backend（DeepAgent 的概念）

**定义**: Backend 是 DeepAgent 提出的 **文件操作抽象层**，为 Agent 提供统一的文件读写接口。

**关键属性**:
- 定义了 ls/read/write/edit/grep/glob 等文件操作接口
- 有多种实现（StateBackend, StoreBackend, FilesystemBackend 等）
- 是 DeepAgent 的 FilesystemMiddleware 工具的底层支撑

### 3.3 关系图

```
┌─────────────────────────────────────────────────────────┐
│                     LangGraph 层                         │
│                                                          │
│  ┌──────────────┐    ┌──────────────────┐               │
│  │  Checkpointer │    │    BaseStore     │               │
│  │ (InMemorySaver)│    │ (MemoryStore/   │               │
│  │               │    │  PostgresStore)  │               │
│  │ 保存 state 快照: │    │ 持久化 KV 存储:  │               │
│  │ - messages    │    │ - 跨线程共享      │               │
│  │ - files       │    │ - namespace 隔离  │               │
│  │ - todos       │    │                  │               │
│  └──────┬───────┘    └────────┬─────────┘               │
│         │                      │                          │
└─────────┼──────────────────────┼──────────────────────────┘
          │                      │
┌─────────┼──────────────────────┼──────────────────────────┐
│         │    DeepAgent 层       │                          │
│         ▼                      ▼                          │
│  ┌──────────────┐    ┌──────────────────┐                │
│  │ StateBackend │    │   StoreBackend   │                │
│  │              │    │                  │                │
│  │ 通过 CONFIG_  │    │ 通过 BaseStore   │                │
│  │ KEY_READ/    │    │ 的 put/get/      │                │
│  │ KEY_SEND     │    │ search 操作      │                │
│  │ 读写 files   │    │                  │                │
│  │ channel      │    │                  │                │
│  └──────────────┘    └──────────────────┘                │
│         │                      │                          │
│         └──────────┬───────────┘                          │
│                    ▼                                      │
│          ┌──────────────────┐                             │
│          │ BackendProtocol  │  (统一文件操作抽象)           │
│          └────────┬─────────┘                             │
│                   ▼                                       │
│       ┌──────────────────────┐                            │
│       │ FilesystemMiddleware │  (ls,read,write,edit 工具)  │
│       └──────────────────────┘                            │
└───────────────────────────────────────────────────────────┘
```

### 3.4 核心区别总结

| 维度 | Checkpoint (LangGraph) | Backend (DeepAgent) |
|------|----------------------|---------------------|
| **层级** | LangGraph 底层机制 | DeepAgent 上层抽象 |
| **职责** | 保存完整状态快照 | 提供文件操作接口 |
| **存储内容** | messages + files + todos + 所有 state | 仅文件内容（files） |
| **使用者** | 开发者（通过 thread_id 恢复会话） | Agent（通过工具读写文件） |
| **粒度** | 每个节点执行后自动保存 | 按需调用 read/write/edit |
| **是否依赖对方** | 不依赖 Backend | StateBackend 依赖 Checkpoint |

### 3.5 在你项目中的协作关系

```python
# agent.py 中的使用方式：

# 1. 创建 Checkpointer — 负责保存会话状态
checkpointer = InMemorySaver()

# 2. 创建 Agent（默认 backend=StateBackend()）
agent = create_deep_agent(
    model=llm_model,
    checkpointer=checkpointer,   # ← 传给 LangGraph 的 create_agent
    # backend 不传，默认使用 StateBackend()
)

# 3. 调用时用 thread_id 区分会话
agent.astream(
    {"messages": [HumanMessage(content=req.message)]},
    config={"configurable": {"thread_id": req.thread_id}},  # ← Checkpointer 用这个隔离
)
```

数据流：
1. 用户发消息 → Agent 处理
2. Agent 调用 write_file 工具 → FilesystemMiddleware → StateBackend.write()
3. StateBackend 通过 CONFIG_KEY_SEND 写入 files channel
4. 节点执行完毕 → Checkpointer 自动保存 state（含 messages + files）
5. 下次用同一个 thread_id 调用 → Checkpointer 恢复 state → StateBackend 读到之前的文件

## 四、关键澄清：Backend 管的是"Agent 操作的文件"，不是"会话历史"

### 4.1 两套独立的数据

LangGraph 的 State 由多个 channel 组成，它们是 **完全独立** 的：

```
┌─────────────────────────────────────────────────────────┐
│              LangGraph State (由 Checkpointer 保存)       │
│                                                          │
│   messages channel:  [HumanMessage, AIMessage, ...]     │
│                     ↑ 这是"会话历史/对话内容"              │
│                                                          │
│   files channel:     {"/report.md": "内容...", ...}      │
│                     ↑ 这是 Agent 用工具创建的"虚拟文件"    │
│                                                          │
│   todos channel:     [{"id":"1", "content":"...", ...}]  │
│                     ↑ 这是待办事项                        │
└─────────────────────────────────────────────────────────┘
```

**会话历史（messages）** 和 **Agent 操作的文件（files）** 是两码事。

### 4.2 会话历史的保存和读取

**不管用哪种 Backend，会话历史的保存方式都完全一样——靠 Checkpointer。**

数据流：
```
用户发消息 "帮我分析这笔交易"
    ↓
graph 节点执行 → 把 HumanMessage 追加到 messages channel
    ↓
LLM 回复 → 把 AIMessage 追加到 messages channel
    ↓
节点执行完毕 → Checkpointer 自动保存 state 快照
    ↓
InMemorySaver.storage[thread_id] = {
    "channel_values": {
        "messages": [HumanMessage("帮我分析..."), AIMessage("根据分析..."), ...],
        "files": {},     ← StateBackend 的文件在这里
        "todos": [],     ← 待办事项在这里
    }
}
```

读取历史会话：
```python
config = {"configurable": {"thread_id": session_id}}
checkpoint = checkpointer.get(config)                # 取最新 checkpoint
messages = checkpoint["channel_values"]["messages"]   # 拿 messages
```

列出所有会话：**需要自己维护一个会话列表**（如 `_sessions` 字典），
因为 Checkpointer 本身不提供"列出所有 thread_id"的完整列表能力。

### 4.3 Backend 选型只影响 Agent 文件，不影响会话历史

```
                    StateBackend           FilesystemBackend
                    ──────────             ─────────────────
会话历史(messages):  Checkpointer 保存      Checkpointer 保存 ← 一样！
Agent文件(files):    Checkpointer 保存      写到磁盘          ← 只有这里不同！
会话列表:           自己维护 _sessions      自己维护 _sessions ← 一样！
```

**一句话总结：Backend 选型只影响"Agent 用 write_file 工具创建的文件存在哪里"，
不影响"用户和 AI 的对话记录存在哪里"。对话记录永远由 Checkpointer 管理，跟 Backend 没有关系。**

## 五、源码文件索引

| 文件 | 行数 | 职责 |
|------|------|------|
| `__init__.py` | 20 | 包导出 |
| `graph.py` | 427 | create_deep_agent 主入口 |
| `_models.py` | - | 模型解析 |
| `_version.py` | - | 版本号 |
| `backends/protocol.py` | 811 | BackendProtocol 定义、文件操作数据结构 |
| `backends/state.py` | 364 | StateBackend — 基于 LangGraph state channel |
| `backends/store.py` | 717 | StoreBackend — 基于 LangGraph BaseStore |
| `backends/filesystem.py` | - | FilesystemBackend — 真实磁盘 |
| `backends/local_shell.py` | - | LocalShellBackend — 本地 shell |
| `backends/composite.py` | 738 | CompositeBackend — 路径路由组合 |
| `backends/langsmith.py` | - | LangSmithSandbox — 远程沙箱 |
| `backends/utils.py` | - | 共享工具函数 |
| `middleware/filesystem.py` | 1652 | 文件操作工具注入 |
| `middleware/memory.py` | - | 记忆加载中间件 |
| `middleware/skills.py` | - | 技能加载中间件 |
| `middleware/subagents.py` | - | 子 Agent 中间件 |
| `middleware/async_subagents.py` | - | 异步子 Agent 中间件 |
| `middleware/summarization.py` | - | 摘要中间件 |
| `middleware/patch_tool_calls.py` | - | 工具调用修复 |
| `middleware/_utils.py` | - | 中间件工具函数 |

## 六、事件感知与流式输出（验证日期: 2026-05-06）

### 6.1 Thinking 补丁原理

DeepSeek thinking 模式下，`reasoning_content` 与 `content` 同级返回。DeepSeek API 在**工具调用场景**中要求回传 `reasoning_content`，否则返回 400 错误。

`langchain-openai` 的 `ChatOpenAI` 有两个缺失：

1. **不捕获**：`_convert_chunk_to_generation_chunk` 不提取 `delta.reasoning_content`（被丢弃）
2. **不回传**：`_format_message_content` 主动过滤 `type="reasoning_content"` 的 content 块；`_convert_message_to_dict` 不处理 `additional_kwargs["reasoning_content"]`

解决方案：`PatchedChatOpenAI`（`src/agent/llm_patch.py`），继承 `ChatOpenAI` 覆盖两个方法：

- `_convert_chunk_to_generation_chunk`：流式捕获 `delta.reasoning_content` 存入 `additional_kwargs`
- `_get_request_payload`：在父类转换前保存 `reasoning_content`，转换后按索引回填到 assistant message

不引入 `langchain-deepseek` 依赖，通过补丁同时解决捕获和回传两个问题。

### 6.2 事件感知方式

| 事件 | 感知方式 | 出现时机 | Checkpoint 持久化 |
|------|----------|----------|-------------------|
| 思考信息 (reasoning_content) | `messages` 流，AIMessageChunk.additional_kwargs | AI 每个 token 实时输出 | ✅ additional_kwargs 随 AIMessage 保存 |
| 工具调用 (tool_calls) | `messages` 流，AIMessageChunk.tool_calls | AI 决定调用工具时 | ✅ AIMessage.tool_calls 完整保存 |
| 工具结果 (ToolMessage) | `messages` 流，ToolMessage | 工具执行完毕后 | ✅ ToolMessage 完整保存 |
| Skill 加载 | `updates` 流，SkillsMiddleware.before_agent | **AI 回复之前**（第一个事件） | ✅ skills_metadata LastValue channel |
| 子 Agent 调用 | `messages` 流，tool_calls name="task" | AI 决定委派时 | ✅ 与普通工具调用一致 |

### 6.3 Skill 使用检测（渐进式披露机制）

**原理**：Skill 采用渐进式披露（progressive disclosure）模式。AI 在 system prompt 中看到所有 Skill 的名称、描述和文件路径，当决定使用某个 Skill 时，会先用 `read_file` 工具读取该 Skill 的 `SKILL.md` 完整内容，然后按其中的指引执行。

system prompt 中注入的格式（源码 `skills.py` 第 686-701 行）：

```
- **weather-query**: 查询城市天气的技能
  -> Read `/tmp/test_skills/weather-query/SKILL.md` for full instructions
- **file-counter**: 统计文件数量的技能
  -> Read `/tmp/test_skills/file-counter/SKILL.md` for full instructions
```

**检测方法**：监控流中的 `read_file` 工具调用，如果 `file_path` 参数匹配某个 Skill 的 `SKILL.md` 路径，说明 AI 正在读取该 Skill。

**验证场景**：配置 weather-query 和 file-counter 两个 Skill，用户只问天气。

**验证结果**：

```
加载的 Skill 列表: ['my-skill', 'file-counter', 'weather-query']
Skill 在 AI 回复之前出现: ✅
read_file 调用路径: ['/tmp/test_skills/weather-query/SKILL.md']
✅ 检测到使用的 Skill: ['weather-query']    ← 只读了 weather-query，没读 file-counter
checkpoint 中 Skill 持久化: ['my-skill', 'file-counter', 'weather-query']
```

**结论**：AI 只读取了 weather-query 的 SKILL.md，没有读取 file-counter 的。通过检测 `read_file` 的 `file_path` 参数匹配 SKILL.md 路径，可以**精确判断 AI 使用了哪个 Skill**。

**前端使用方式**：

1. 后端维护一个 `skill_path_map`（SKILL.md 路径 → Skill 名称的映射），从 `skills_metadata` 的 `path` 字段构建
2. 在流式处理中，当检测到 `tool_calls name="read_file"` 时，提取 `args.file_path`，匹配 `skill_path_map` 即可得到当前使用的 Skill 名称
3. 通过 SSE 输出自定义事件 `event: skill_used data: {"name": "weather-query", "description": "查询城市天气的技能"}`
4. 注意：流式 chunk 中 `tool_calls` 的 `args` 可能不完整（逐 chunk 传递），需要累积或从 checkpoint 的完整消息中读取

### 6.4 各事件在流中的数据结构

使用 `stream_mode=["messages", "updates"]` 时：

**updates 事件**（state 变更，在 AI 回复之前输出）：

```
chunk["type"] == "updates"
chunk["data"] = {
    "SkillsMiddleware.before_agent": {
        "skills_metadata": [
            {"name": "weather-query", "description": "查询城市天气的技能...",
             "path": "/tmp/test_skills/weather-query/SKILL.md", "allowed_tools": [...]},
        ]
    },
    "PatchToolCallsMiddleware.before_agent": { ... },
    "model": { "messages": [AIMessage(...)] },
}
```

`SkillsMiddleware.before_agent` 是流中的**第一个** updates 事件，出现在 AI 开始生成回复之前。

**messages 事件**（逐 token 实时输出）：

```
chunk["type"] == "messages"
chunk["data"] = (AIMessageChunk, metadata)

AIMessageChunk.additional_kwargs["reasoning_content"]  → 思考内容
AIMessageChunk.tool_calls                               → 工具调用（name, args, id）
AIMessageChunk.content                                  → 正式回复
ToolMessage.content                                     → 工具结果
ToolMessage.status                                      → "success" / "error"
```

### 6.5 Checkpoint 持久化机制

`skills_metadata` 字段使用 `PrivateStateAttr`（即 `OmitFromSchema(input=True, output=True)`）标注。经过验证确认：

- `PrivateStateAttr` **只影响 schema 可见性**（从输入/输出 schema 中排除），不影响 channel 类型
- 实际 channel 类型为 `LastValue`（非 `UntrackedValue`），**会被正常持久化到 checkpoint**
- 从 checkpoint 的 `channel_values.skills_metadata` 可以完整读回 skill 列表

**从 checkpoint 恢复完整数据的方式**：

```python
ckpt = await checkpointer.aget_tuple(config)
cv = ckpt.checkpoint.get("channel_values", {})
messages = cv.get("messages", [])
skills_metadata = cv.get("skills_metadata", [])

for m in messages:
    if isinstance(m, AIMessage):
        reasoning = m.additional_kwargs.get("reasoning_content")  # 思考内容
        tool_calls = m.tool_calls                                  # 工具调用
        content = m.content                                        # 正文
    elif isinstance(m, ToolMessage):
        tool_call_id = m.tool_call_id    # 关联的 tool call ID
        content = m.content              # 工具结果
        status = m.status                # "success" / "error"
```

### 6.6 stream_mode 选择

当前后端使用 `stream_mode="messages"`，只能获取 AIMessage 和 ToolMessage。

建议改为 `stream_mode=["messages", "updates"]`，可同时获取：
- `messages` 事件：thinking、tool_calls、ToolMessage（实时逐 token）
- `updates` 事件：Skill 加载（在 AI 回复之前输出）

### 6.7 验证脚本

完整验证脚本位于 `experiments/verify_patched_chatopenai.py`，包含 5 个场景：

| 场景 | 内容 | 验证项 |
|------|------|--------|
| A | 单轮无工具 | reasoning_content 捕获 |
| B | 单轮有工具 | reasoning_content + tool_calls 同时捕获 |
| C | 基础 Agent | 多轮工具调用不报 400 |
| D | 两个 Skill，用户只触发一个 | Skill 加载列表、通过 read_file 检测使用的 Skill、流式时序、checkpoint 持久化 |
| E | 子 Agent | task 工具调用捕获 |

## 七、SubAgent 流式输出分析（验证日期: 2026-05-07）

### 7.1 问题根因

SubAgentMiddleware 的 `_build_task_tool` 函数（`subagents.py` 第 298-389 行）中的 `atask` 方法使用了 `ainvoke`：

```python
# subagents.py 第 378 行
async def atask(description, subagent_type, runtime):
    ...
    result = await subagent.ainvoke(subagent_state)  # ← 阻塞调用
    return _return_command_with_state_update(result, runtime.tool_call_id)
```

`ainvoke` 是阻塞调用，等待子 Agent 完整执行完毕后才返回。子 Agent 的所有中间步骤（thinking、tool_call、tool_result）都被丢弃，只提取最后一条消息作为 ToolMessage 返回给主 Agent。

**这不是 LangGraph 框架的限制**，而是 DeepAgents 封装层的选择。LangGraph 的 `CompiledGraph.astream()` 本身支持流式输出子图的中间消息。

### 7.2 验证结果

验证脚本位于 `experiments/chat-enhancement/verify_subagent_streaming.py`，三个场景的对比：

| 场景 | 对比项 | ainvoke | astream |
|------|--------|---------|---------|
| A | 子 Agent 执行"列出文件" | 2 条消息 | 311 个流式事件（含 reasoning + content） |
| B | 自定义 task 工具替换 ainvoke 为 astream | — | 252 个中间事件成功捕获 |
| C | 子 Agent 完整事件类型分析 | — | messages: 523, updates: 1 |

场景 B 的关键发现：自定义 task 工具在 `astream` 执行子 Agent 时，能够捕获以下类型的中间事件：

- `sub_thinking`：子 Agent 的推理过程（reasoning_content）
- `sub_tool_call`：子 Agent 的工具调用
- `sub_tool_result`：子 Agent 的工具执行结果

### 7.3 解决方案：自定义流式 task 工具

核心思路：不使用框架内置的 SubAgentMiddleware，而是自定义 `task` 工具，用 `astream` 替代 `ainvoke`。

```python
async def custom_atask(description: str) -> str:
    sub_state = {"messages": [HumanMessage(content=description)]}
    final_messages = []

    async for chunk in sub_agent.astream(sub_state, stream_mode="messages", version="v2"):
        if chunk.get("type") == "messages":
            msg, _ = chunk["data"]
            if isinstance(msg, AIMessage):
                # 捕获中间事件 → 通过 asyncio.Queue 推送到 SSE generator
                reasoning = msg.additional_kwargs.get("reasoning_content", "")
                if reasoning:
                    intermediate_events.append({"type": "sub_thinking", ...})
                if msg.content:
                    final_messages.append(msg.content)
            elif isinstance(msg, ToolMessage):
                intermediate_events.append({"type": "sub_tool_result", ...})

    return "".join(final_messages)  # 返回最终结果
```

**SSE 推送机制设计**：

子 Agent 的中间事件需要通过 SSE 推送到前端。需要解决的关键问题是：子 Agent 在 task 工具内部执行，而 SSE generator 在外部等待 tool_result。两者之间需要一个通信通道。

方案：使用 `asyncio.Queue` 作为通信通道：

1. SSE generator 在 `agent.astream()` 的主循环中，同时监控两个数据源：
   - 主 Agent 的 `astream` 输出
   - 子 Agent 中间事件的 `asyncio.Queue`
2. 自定义 task 工具在执行子 Agent 时，将中间事件放入 Queue
3. SSE generator 从 Queue 中读取事件并格式化为 SSE 推送

### 7.4 新增 SSE 事件类型

为子 Agent 中间步骤定义新的事件类型：

| 事件类型 | 数据结构 | 前端渲染 |
|---------|---------|---------|
| `subagent_thinking` | `{tool_call_id, content}` | 在 SubAgentBlock 内显示思考过程 |
| `subagent_tool_call` | `{tool_call_id, name, args, label}` | 在 SubAgentBlock 内显示工具调用 |
| `subagent_tool_result` | `{tool_call_id, name, content, status}` | 在 SubAgentBlock 内显示工具结果 |

### 7.5 SubAgent 与主 Agent 共享沙箱

源码确认（`graph.py` 第 296 行和第 333 行）：构建子 Agent 时注入的 `FilesystemMiddleware` 使用的是主 Agent 的同一个 `backend` 参数。

```python
# general-purpose subagent（第 296 行）
FilesystemMiddleware(backend=backend)  # ← 主 Agent 的 backend

# 自定义 subagent（第 333 行）
FilesystemMiddleware(backend=backend)  # ← 同一个 backend
```

在我们的项目中，backend 是 `DockerSandboxBackend`，连接到主 Agent 的沙箱容器。所以子 Agent 调用 `ls`、`read_file`、`write_file` 等文件操作工具时，操作的是**同一个沙箱容器的同一个 `/workspace` 目录**。

这意味着：
- 主 Agent 写的文件子 Agent 能看到，反之亦然
- 子 Agent 不需要独立的沙箱环境
- 子 Agent 的文件操作和主 Agent 完全共享同一个 S3 存储路径
