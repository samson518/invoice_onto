# 聊天增强功能可行性调研报告

> 调研日期: 2026-05-06
> 验证完成: 2026-05-07
> 验证脚本: `experiments/verify_patched_chatopenai.py`
> 技术发现详情: `docs/references/deepagent-source-analysis.md` 第六节

## 需求概览

用户提出 5 个前端增强需求：

| # | 需求 | 说明 | 可行性 |
|---|------|------|--------|
| 1 | 思考信息展示 | 显示大模型 thinking 内容，可折叠/展开，带动态效果 | ✅ 已验证通过 |
| 2 | 工具调用展示 | 显示工具调用（中文名）、成功/失败状态、可折叠结果 | ✅ 已验证通过 |
| 3 | 文件侧边栏 | 右侧面板显示会话中生成的文件列表 | ✅ 可行（未单独验证） |
| 4 | Skill 使用展示 | 显示模型正在使用哪个 Skill | ✅ 已验证通过 |
| 5 | 子 Agent 调用展示 | 显示模型启动子 Agent 处理任务 | ✅ 已验证通过 |

---

## 一、当前系统数据流分析

### 当前 SSE 流处理（agent.py）

```python
async def generator():
    async for chunk in agent.astream(..., stream_mode="messages", version="v2"):
        if chunk["type"] == "messages":
            msg, _ = chunk["data"]
            if isinstance(msg, AIMessage) and msg.content:  # ← 只取 content
                yield msg.content
```

**问题**：只提取了 `msg.content`，丢弃了 `tool_calls`、`reasoning_content` 等全部元信息。

### 当前前端消息恢复（agent.py get_session_messages）

```python
for idx, m in enumerate(raw_msgs):
    role = "user" if isinstance(m, HumanMessage) else "assistant"
    messages.append({"content": m.content, ...})  # ← 只取 content
```

**问题**：同样只提取了 `content`，丢弃了 `tool_calls`、`reasoning_content`，且未区分 `ToolMessage`。

---

## 二、逐项验证结论

### 需求 1：思考信息（Thinking）—— ✅ 已验证通过

**问题**：`langchain-openai` 的 `ChatOpenAI` 有两个缺失——不捕获 `reasoning_content`（响应中被丢弃）、不回传 `reasoning_content`（请求中被过滤）。DeepSeek API 在工具调用场景下要求回传，否则返回 400 错误。

**解决**：`PatchedChatOpenAI`（`src/agent/llm_patch.py`），继承 `ChatOpenAI` 覆盖两个方法：
- `_convert_chunk_to_generation_chunk`：流式捕获 `delta.reasoning_content` 存入 `additional_kwargs`
- `_get_request_payload`：在父类转换前保存 `reasoning_content`，转换后按索引回填

不引入 `langchain-deepseek` 依赖，已集成到 `agent.py`。

**验证结果**（场景 A/B/C）：
- reasoning_content 捕获：✅
- 多轮工具调用无 400 错误：✅
- checkpoint 持久化：✅

---

### 需求 2：工具调用展示 —— ✅ 已验证通过

**数据源**：流中 AIMessageChunk.tool_calls 实时输出工具调用，ToolMessage 紧随其后输出工具结果。

**验证结果**（场景 C/E）：
- tool_calls 在流中捕获：✅
- ToolMessage 出现在流中：✅
- checkpoint 持久化：✅

**工具名映射**：

| 英文名 | 中文名 | | 英文名 | 中文名 |
|--------|--------|-|--------|--------|
| `ls` | 列出文件 | | `execute` | 执行命令 |
| `read_file` | 读取文件 | | `task` | 启动子 Agent |
| `write_file` | 写入文件 | | `start_async_task` | 启动异步任务 |
| `edit_file` | 编辑文件 | | `check_async_task` | 检查异步任务 |
| `glob` | 搜索文件 | | `update_async_task` | 更新异步任务 |
| `grep` | 搜索内容 | | `cancel_async_task` | 取消异步任务 |

---

### 需求 3：文件侧边栏 —— ✅ 可行

DeepAgents 使用 `StateBackend`，文件数据存储在 LangGraph State 的 `files` channel 中，随 checkpoint 自动持久化。

获取文件列表方式：
1. 从 checkpoint 的 `channel_values.files` 提取（历史会话）
2. 从 ToolMessage 中实时提取（流式中监听 write_file 的 ToolMessage）
3. 通过沙箱 API 查询

---

### 需求 4：Skill 使用展示 —— ✅ 已验证通过

**工作机制**：Skill 采用渐进式披露（progressive disclosure）模式。AI 在 system prompt 中看到所有 Skill 的名称、描述和文件路径，当决定使用某个 Skill 时，会先用 `read_file` 工具读取该 Skill 的 `SKILL.md` 完整内容，然后按其中的指引执行。

**检测方法**：监控流中的 `read_file` 工具调用，如果 `file_path` 参数匹配某个 Skill 的 `SKILL.md` 路径，说明 AI 正在读取该 Skill。

**验证场景**（场景 D）：配置 weather-query 和 file-counter 两个 Skill，用户只问天气。

**验证结果**：
- 加载的 Skill 列表: `['my-skill', 'file-counter', 'weather-query']`（全部加载）
- AI 通过 read_file 读取的路径: `['/tmp/test_skills/weather-query/SKILL.md']`
- **检测到使用的 Skill: `['weather-query']`**（只读了 weather-query，没读 file-counter）
- Skill 在 AI 回复之前出现（updates 流第一个事件）：✅
- checkpoint 持久化：✅

**前端使用方式**：
1. 后端从 `skills_metadata` 构建 SKILL.md 路径 → Skill 名称的映射
2. 流中检测到 `read_file` 工具调用时，提取 `file_path` 匹配映射得到当前使用的 Skill 名称
3. 通过 SSE 输出 `event: skill_used` 事件

---

### 需求 5：子 Agent 调用展示 —— ✅ 已验证通过

子 Agent 调用通过 `AIMessageChunk.tool_calls` 中 `name="task"` 检测，参数包含 `description`（任务描述）和 `subagent_type`（子 Agent 类型，默认 `"general-purpose"`）。

**验证结果**（场景 E）：
- task 工具调用在流中捕获：✅
- ToolMessage 出现：✅
- 最终回复正常：✅

---

## 三、Checkpoint 持久化

所有事件数据通过 Checkpoint 完整持久化，可从历史会话恢复：

| 数据 | 存储位置 | 持久化 |
|------|----------|--------|
| messages（含 reasoning_content、tool_calls） | state.values.messages | ✅ |
| skills_metadata | state.values.skills_metadata | ✅ |
| files | state.values.files | ✅ |

恢复方式：

```python
ckpt = await checkpointer.aget_tuple(config)
cv = ckpt.checkpoint.get("channel_values", {})
messages = cv.get("messages", [])
skills_metadata = cv.get("skills_metadata", [])
files = cv.get("files", {})

for m in messages:
    if isinstance(m, AIMessage):
        reasoning = m.additional_kwargs.get("reasoning_content")
        tool_calls = m.tool_calls
        content = m.content
    elif isinstance(m, ToolMessage):
        tool_call_id = m.tool_call_id
        content = m.content
        status = m.status  # "success" / "error"
```

---

## 四、后端改造方案

### SSE 事件结构

将当前纯文本流改为结构化 JSON 事件流：

```
event: skill_loaded
data: {"skills": [{"name": "weather-query", "description": "查询天气"}]}

event: skill_used
data: {"name": "weather-query", "description": "查询天气"}

event: thinking
data: {"content": "让我分析一下..."}

event: tool_call
data: {"id": "call_123", "name": "read_file", "args": {"file_path": "..."}, "label": "读取文件"}

event: tool_result
data: {"tool_call_id": "call_123", "name": "read_file", "label": "读取文件", "status": "success", "content": "..."}

event: text
data: {"content": "根据分析结果..."}

event: done
data: {}
```

### 需要的后端改造

1. **PatchedChatOpenAI 已集成**（`src/agent/llm_patch.py` 已创建，`agent.py` 已引用）
2. **改造 SSE generator**：`stream_mode` 从 `"messages"` 改为 `["messages", "updates"]`，结构化输出上述事件
3. **改造消息恢复 API**：从 checkpoint 提取完整消息（含 tool_calls、reasoning、ToolMessage）
4. **新增文件列表 API**：返回会话关联的文件列表

### 需要的前端改造

1. **ChatMessage 类型扩展**：增加 `thinking`、`toolCalls`、`toolResults`、`skillUsed` 字段
2. **ThinkingBlock 组件**：可折叠/展开的思考内容，带动画
3. **ToolCallBlock 组件**：工具调用卡片，显示名称/状态/结果
4. **SkillIndicator 组件**：显示当前使用的 Skill
5. **FileSidebar 组件**：右侧文件面板
6. **SSE 解析器**：解析结构化 JSON 事件
7. **chatStore 改造**：存储和管理新的消息结构

---

## 五、可行性总评

| 需求 | 可行性 | 复杂度 | 已验证 |
|------|--------|--------|--------|
| 1. 思考信息展示 | ✅ 可行 | 中 | ✅ 5 场景全通过 |
| 2. 工具调用展示 | ✅ 可行 | 中 | ✅ 流式捕获 + 持久化 |
| 3. 文件侧边栏 | ✅ 可行 | 中 | 未单独验证（机制明确） |
| 4. Skill 使用展示 | ✅ 可行 | 低 | ✅ 通过 read_file 路径匹配精确检测 |
| 5. 子 Agent 展示 | ✅ 可行 | 低 | ✅ task 工具调用捕获 |

**结论**：5 项需求全部可行，核心改造集中在前端消息组件和后端 SSE 格式。
