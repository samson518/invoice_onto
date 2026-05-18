# 聊天增强实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在现有聊天界面基础上，通过结构化 SSE 事件流实现 thinking、工具调用、Skill 使用、子 Agent、文件侧边栏 5 项增强功能，同时完整保留现有的 ECharts 图表渲染能力。

**Architecture:** 后端将 SSE 从纯文本流改为结构化事件流（event: thinking/tool_call/tool_result/skill_used/text/done）。前端采用双通道架构：TextContentBatcher 保留现有 content 拼接逻辑（保护图表渲染），StructuredEventBatcher 处理新增的有序 events 数组。两者互不干扰。

**Tech Stack:** Python 3.13 / FastAPI / LangGraph（后端），React 19 / TypeScript / Zustand / Ant Design（前端），pytest（后端测试），Vitest（前端测试）

**设计文档：** `docs/design/ui-design.md` — "聊天增强设计" 章节
**可行性报告：** `experiments/chat-enhancement/2026-05-06-chat-enhancement-feasibility.md`
**reasoning_content 问题：** `experiments/chat-enhancement/2026-05-06-reasoning-content-issue.md`

---

## 文件结构

### 后端（新建）

| 文件 | 职责 |
|------|------|
| `src/agent/sse_events.py` | TOOL_LABELS 工具名中文映射 + sse_event() 格式化辅助函数 |

### 后端（修改）

| 文件 | 改动范围 |
|------|----------|
| `src/agent/agent.py:236-246` | generator() 改为结构化 SSE 事件输出 |
| `src/agent/agent.py:177-207` | get_session_messages() 从 checkpoint 提取完整消息含 events 数组 |

### 后端（测试）

| 文件 | 职责 |
|------|------|
| `tests/test_sse_format.py` | SSE 事件格式、工具名映射、Skill 检测、帧完整性、JSON 转义 |
| `tests/test_message_recovery.py` | 消息恢复 API 含 events 数组、历史兼容性 |

### 前端（新建）

| 文件 | 职责 |
|------|------|
| `web/src/api/sse-parser.ts` | SSE 帧缓冲区解析器，处理跨 chunk 的帧边界 |
| `web/src/utils/toolLabels.ts` | 工具名 → 中文名映射 + 参数摘要提取函数 |
| `web/src/components/Chat/ThinkingBlock.tsx` | 思考过程折叠卡片，蓝色渐变背景，显示耗时 |
| `web/src/components/Chat/ToolCallBlock.tsx` | 工具调用卡片，参数摘要 + 可展开详情 + 成功/失败状态 |
| `web/src/components/Chat/SkillIndicator.tsx` | Skill 使用标签，绿色背景 |
| `web/src/components/Chat/SubAgentBlock.tsx` | 子 Agent 状态卡片，橙色背景，显示进行中/已完成 |
| `web/src/components/Chat/FilePanel.tsx` | 右侧文件面板，可收起，按时间正排 |

### 前端（修改）

| 文件 | 改动范围 |
|------|----------|
| `web/src/api/types.ts` | 新增 SSEEvent、StreamEvent 类型，ChatMessage 增加 events 可选字段 |
| `web/src/api/client.ts` | sendChat 改为使用 SSE 帧解析器，回调签名改为 onEvent |
| `web/src/store/chatStore.ts` | ChunkBatcher 拆分为 TextContentBatcher + StructuredEventBatcher |
| `web/src/components/Chat/AssistantBubble.tsx` | 两段式渲染：先渲染 events 数组，再渲染 content（text + chart） |
| `web/src/components/Layout/AppLayout.tsx` | 右侧增加 FilePanel |

### 前端（测试）

| 文件 | 职责 |
|------|------|
| `web/src/api/__tests__/sse-parser.test.ts` | SSE 帧边界、跨 chunk 拼接、畸形帧处理 |
| `web/src/store/__tests__/chatStore.test.ts` | 双通道分发、content 拼接、events 累积、done 时序 |
| `web/src/utils/__tests__/toolLabels.test.ts` | 工具名映射、参数摘要提取 |

---

## Task 1: 后端 SSE 事件辅助模块

**Files:**
- Create: `src/agent/sse_events.py`
- Test: `tests/test_sse_format.py`

**验证策略：** 先写测试 → 运行确认失败 → 实现 → 运行确认通过

- [ ] **Step 1: 编写 test_sse_format.py — TOOL_LABELS 和 sse_event 测试**

测试内容：
- `test_sse_event_format` — 验证 sse_event("thinking", {"content": "思考中"}) 输出以 `event: thinking\n` 开头，`data: ` 后跟合法 JSON，以 `\n\n` 结尾
- `test_sse_event_chinese` — 验证 ensure_ascii=False，中文字符不被转义为 `\uXXXX`
- `test_sse_event_special_chars` — content 含引号、换行时 JSON 序列化正确
- `test_tool_labels_complete` — 验证所有已知工具名都有映射（ls, execute, read_file, write_file, edit_file, glob, grep, task, start_async_task, check_async_task, update_async_task, cancel_async_task）
- `test_get_tool_label_fallback` — 未知工具名返回原英文名

- [ ] **Step 2: 运行测试，确认失败**

Run: `cd /root/agent_demo && python -m pytest tests/test_sse_format.py -v`
Expected: FAIL — ModuleNotFoundError: No module named 'agent.sse_events'

- [ ] **Step 3: 创建 sse_events.py — TOOL_LABELS 映射和 sse_event 辅助函数**

`src/agent/sse_events.py` 包含：
- `TOOL_LABELS: dict` — 工具英文名到中文名的映射字典（参考设计文档中的映射表）
- `sse_event(event: str, data: dict) -> str` — 格式化为 `event: {event}\ndata: {json}\n\n`，使用 `json.dumps(data, ensure_ascii=False)` 确保中文不被转义
- `get_tool_label(name: str) -> str` — 查询 TOOL_LABELS，未匹配时返回原英文名

- [ ] **Step 4: 运行测试，确认通过**

Run: `cd /root/agent_demo && python -m pytest tests/test_sse_format.py -v`
Expected: 全部 PASS

- [ ] **Step 5: Commit**

```bash
git add src/agent/sse_events.py tests/test_sse_format.py
git commit -m "feat: 添加 SSE 事件辅助模块和工具名中文映射"
```

---

## Task 2: 后端 SSE generator 改造

**Files:**
- Modify: `src/agent/agent.py` (generator 函数，第 236-246 行)
- Test: `tests/test_sse_format.py`（扩展）

**验证策略：** 先写测试 → 确认失败 → 改造 generator → 确认通过 → curl 端到端验证

- [ ] **Step 1: 扩展 test_sse_format.py — generator 输出测试**

新增测试（通过 mock LangGraph 流输出验证 generator 行为）：
- `test_generator_thinking_event` — mock AIMessageChunk 含 reasoning_content，验证输出 thinking 事件
- `test_generator_tool_call_event` — mock AIMessageChunk 含 tool_calls，验证输出 tool_call 事件含中文 label
- `test_generator_text_event` — mock AIMessageChunk 含 content，验证输出 text 事件
- `test_generator_tool_result_event` — mock ToolMessage，验证输出 tool_result 事件含 status
- `test_generator_done_event` — 验证流结束后输出 done 事件
- `test_generator_full_flow` — mock 完整的多轮对话流（thinking → tool_call → tool_result → text → done），验证事件序列和顺序
- `test_generator_no_duplicate_events` — AIMessageChunk 同时含 reasoning_content 和 content 时，两者都应分别输出

- [ ] **Step 2: 运行测试，确认失败**

Run: `cd /root/agent_demo && python -m pytest tests/test_sse_format.py::test_generator -v`
Expected: FAIL — generator 仍然输出纯文本，测试断言 event 格式不匹配

- [ ] **Step 3: 改造 generator() — 按 AIMessage/ToolMessage 分类输出结构化 SSE 事件**

改造要点（对应 `src/agent/agent.py:236-246`）：
- 引入 `ToolMessage` 类型导入（来自 `langchain_core.messages`）
- 引入 `sse_event`, `get_tool_label`（来自 `src/agent/sse_events.py`）
- AIMessageChunk 处理：
  - `additional_kwargs.get("reasoning_content")` 非空 → yield `sse_event("thinking", {"content": ...})`
  - `tool_calls` 非空 → 遍历每个 tool_call，yield `sse_event("tool_call", {"id": ..., "name": ..., "args": ..., "label": get_tool_label(name)})`
  - `content` 非空 → yield `sse_event("text", {"content": ...})`
- ToolMessage 处理：yield `sse_event("tool_result", {"tool_call_id": ..., "name": ..., "label": get_tool_label(name), "status": msg.status, "content": msg.content})`
- 流结束后：yield `sse_event("done", {})`

**关键约束**：`isinstance(msg, AIMessage)` 判断需要同时匹配 `AIMessage` 和 `AIMessageChunk`（`AIMessageChunk` 是 `AIMessage` 的子类，isinstance 自然覆盖）。

- [ ] **Step 4: 运行测试，确认通过**

Run: `cd /root/agent_demo && python -m pytest tests/test_sse_format.py -v`
Expected: 全部 PASS

- [ ] **Step 5: curl 端到端验证**

Run: `curl -N -X POST http://localhost:8000/agent/chat -H "Content-Type: application/json" -d '{"message": "列出当前目录文件", "thread_id": "test-sse"}'`
Expected: 输出包含 `event: tool_call\ndata: {"id":...,"label":"列出文件"...}\n\n` 和 `event: text\ndata: {"content":...}\n\n` 等结构化事件

- [ ] **Step 6: Commit**

```bash
git add src/agent/agent.py tests/test_sse_format.py
git commit -m "feat: 改造 SSE generator 为结构化事件流"
```

---

## Task 3: 后端 Skill 使用检测

**Files:**
- Modify: `src/agent/agent.py` (generator 函数，在 tool_call 输出后增加 Skill 检测逻辑)
- Test: `tests/test_sse_format.py`（扩展）

**验证策略：** 先写测试 → 确认失败 → 实现 Skill 检测 → 确认通过

- [ ] **Step 1: 扩展测试 — Skill 使用检测**

- `test_generator_skill_used_event` — mock read_file tool_call 参数匹配 SKILL.md 路径，验证输出 skill_used 事件
- `test_generator_no_skill_for_non_skill_read` — mock read_file 参数不匹配任何 SKILL.md 路径，验证不输出 skill_used 事件

- [ ] **Step 2: 运行测试，确认失败**

Run: `cd /root/agent_demo && python -m pytest tests/test_sse_format.py::test_generator_skill -v`
Expected: FAIL — generator 尚未输出 skill_used 事件

- [ ] **Step 3: 在 generator 中增加 Skill 检测逻辑**

设计要点：
- 在 agent 创建后、generator 定义前，从 agent state 的 `skills_metadata` 构建路径映射：`{skill_sk_md_path: {"name": skill_name, "description": skill_description}}` — 具体取值方式参考可行性报告第四节
- generator 中输出 tool_call 事件后，检查该 tool_call 是否为 `read_file` 且 `args.file_path` 匹配某个 Skill 的 SKILL.md 路径
- 匹配时额外输出 `sse_event("skill_used", {"name": ..., "description": ...})`

- [ ] **Step 4: 运行测试，确认通过**

Run: `cd /root/agent_demo && python -m pytest tests/test_sse_format.py -v`
Expected: 全部 PASS

- [ ] **Step 5: Commit**

```bash
git add src/agent/agent.py tests/test_sse_format.py
git commit -m "feat: 添加 Skill 使用检测，输出 skill_used SSE 事件"
```

---

## Task 4: 后端消息恢复 API 改造

**Files:**
- Modify: `src/agent/agent.py` (get_session_messages 函数，第 177-207 行)
- Test: `tests/test_message_recovery.py`

**验证策略：** 先写测试 → 确认失败 → 改造 API → 确认通过

- [ ] **Step 1: 编写 test_message_recovery.py**

- `test_recovery_basic_messages` — 验证 HumanMessage + AIMessage 基本恢复
- `test_recovery_with_thinking` — AIMessage 含 reasoning_content 时，返回的 events 含 thinking 事件
- `test_recovery_with_tool_calls` — AIMessage 含 tool_calls 时，返回的 events 含 tool_call 事件，且 label 为中文
- `test_recovery_with_tool_result` — ToolMessage 回填到前一个 assistant 消息的 events 中，含 status 和 content
- `test_recovery_no_events_when_empty` — AIMessage 无 tool_calls 也无 reasoning_content 时，不返回 events 字段（向后兼容）
- `test_recovery_old_checkpoint_compatible` — 无 events 字段的历史消息仍可正常恢复，content 不受影响

- [ ] **Step 2: 运行测试，确认失败**

Run: `cd /root/agent_demo && python -m pytest tests/test_message_recovery.py -v`
Expected: FAIL — get_session_messages 尚未返回 events 字段

- [ ] **Step 3: 改造 get_session_messages() — 构建 events 数组**

改造要点（对应 `src/agent/agent.py:177-207`）：
- 引入 `ToolMessage` 类型导入
- HumanMessage：保持不变
- AIMessage：在原有 content 的基础上，提取 `additional_kwargs.reasoning_content` → 追加 thinking 事件到 events 数组，提取 `tool_calls` → 追加 tool_call 事件到 events 数组。events 为空时不返回该字段
- ToolMessage：不作为独立消息返回，而是将其 tool_result 信息回填到前一个 assistant 消息的 events 数组中

- [ ] **Step 4: 运行测试，确认通过**

Run: `cd /root/agent_demo && python -m pytest tests/test_message_recovery.py -v`
Expected: 全部 PASS

- [ ] **Step 5: 浏览器验证 — 历史会话恢复**

操作：打开前端，切换到改造前的历史会话
预期：消息正常显示无报错，content 和 chart 渲染不受影响（向后兼容验证）

- [ ] **Step 6: Commit**

```bash
git add src/agent/agent.py tests/test_message_recovery.py
git commit -m "feat: 改造消息恢复 API，支持 events 数组输出"
```

---

## Task 5: 前端类型扩展 + SSE 帧解析器

**Files:**
- Modify: `web/src/api/types.ts`
- Create: `web/src/api/sse-parser.ts`
- Test: `web/src/api/__tests__/sse-parser.test.ts`

**验证策略：** 先扩展类型 → 先写解析器测试 → 确认失败 → 实现解析器 → 确认通过

- [ ] **Step 1: 扩展 types.ts — 新增 SSEEvent 联合类型和 StreamEvent 类型**

在 `web/src/api/types.ts` 中新增：
- `SSEEvent` 联合类型：thinking | text | tool_call | tool_result | skill_used | done（每种含对应字段）
- `ToolCallInfo` 接口：id, name, args, label
- `ToolResultInfo` 接口：toolCallId, name, label, status, content
- `StreamEvent` 联合类型：ThinkingEvent | ToolCallEvent | ToolResultEvent | SkillUsedEvent
- `ChatMessage` 增加 `events?: StreamEvent[]` 可选字段

- [ ] **Step 2: 验证 TypeScript 编译通过**

Run: `cd /root/agent_demo/web && npx tsc --noEmit`
Expected: 无类型错误

- [ ] **Step 3: 编写 sse-parser.test.ts — 帧边界处理测试**

- `test_single_complete_frame` — 一个完整帧在一个 chunk 中，正确解析
- `test_frame_split_across_chunks` — 帧被拆成两个 chunk，正确拼接后解析
- `test_multiple_frames_in_one_chunk` — 一个 chunk 包含多个帧，全部解析
- `test_incomplete_frame_buffered` — 帧不完整，保留在 buffer 中等待后续 chunk
- `test_event_and_data_parsing` — 正确解析 event 类型和 data JSON
- `test_malformed_json_skipped` — data 行 JSON 解析失败时跳过该帧（不崩溃）
- `test_empty_data` — done 事件的 data 为 `{}`，正确解析

- [ ] **Step 4: 运行测试，确认失败**

Run: `cd /root/agent_demo/web && npx vitest run src/api/__tests__/sse-parser.test.ts`
Expected: FAIL — Cannot find module '../sse-parser'

- [ ] **Step 5: 创建 sse-parser.ts — SSE 帧缓冲区解析器**

`web/src/api/sse-parser.ts` 导出 `createSSEParser()` 函数，返回一个对象：
- `feed(chunk: string): SSEEvent[]` — 追加 chunk 到内部 buffer，提取所有完整帧，返回解析后的事件数组
- 内部维护 `buffer: string`，每次 feed 追加 chunk，然后循环按 `\n\n` 提取完整帧
- 每个帧解析 `event:` 和 `data:` 行，JSON.parse(data)
- 未完整的帧保留在 buffer 中

- [ ] **Step 6: 运行测试，确认通过**

Run: `cd /root/agent_demo/web && npx vitest run src/api/__tests__/sse-parser.test.ts`
Expected: 全部 PASS

- [ ] **Step 7: Commit**

```bash
git add web/src/api/types.ts web/src/api/sse-parser.ts web/src/api/__tests__/sse-parser.test.ts
git commit -m "feat: 前端类型扩展和 SSE 帧解析器"
```

---

## Task 6: 前端 client.ts 改造 + 双通道 Batcher

**Files:**
- Modify: `web/src/api/client.ts`
- Modify: `web/src/store/chatStore.ts`
- Test: `web/src/store/__tests__/chatStore.test.ts`

**验证策略：** 先写双通道测试 → 确认失败 → 实现 → 确认通过 → 浏览器验证 chart 不受影响

- [ ] **Step 1: 编写 chatStore.test.ts — 双通道分发和 content 保护测试**

- `test_text_event_appends_to_content` — 连续 text 事件，content 严格追加无丢失
- `test_thinking_event_appends_to_events` — thinking 事件追加到 events 数组
- `test_consecutive_thinking_merged` — 连续多个 thinking chunk 拼接到同一个 thinking 条目
- `test_thinking_split_by_other_event` — thinking → tool_call → thinking，产生两个独立 thinking 条目
- `test_tool_call_and_result_added` — tool_call 和 tool_result 分别追加到 events
- `test_done_flushes_text_before_streaming_false` — done 事件触发 flush 后才设 isStreaming=false
- `test_events_empty_when_all_text` — 只有 text 事件时，events 不设置（或为空数组）
- `test_chart_content_not_broken` — content 含 ` ```chart ` 代码块时，text 拼接仍正确（content 保持完整字符串）

- [ ] **Step 2: 运行测试，确认失败**

Run: `cd /root/agent_demo/web && npx vitest run src/store/__tests__/chatStore.test.ts`
Expected: FAIL — 测试引用的 TextContentBatcher / StructuredEventBatcher 尚不存在

- [ ] **Step 3: 改造 client.ts — sendChat 使用 SSE 帧解析器**

改造要点：
- `sendChat` 回调签名从 `onChunk: (chunk: string) => void` 改为 `onEvent: (event: SSEEvent) => void`
- 内部创建 `createSSEParser()`，每次 `reader.read()` 得到 chunk 后调用 `parser.feed(text)`，遍历返回的事件数组调用 `onEvent`

- [ ] **Step 4: 改造 chatStore.ts — 拆分 ChunkBatcher 为双通道**

改造要点：
- `TextContentBatcher`：与现有 `ChunkBatcher` 逻辑相同，但只处理 `event.type === "text"` 的 content 拼接。100ms 批处理 + flush，追加到 `message.content`
- `StructuredEventBatcher`：即时更新（无批处理），按事件类型更新 `message.events`：
  - thinking：如果 events 末尾是 thinking 事件则追加 content，否则新增 thinking 条目
  - tool_call / tool_result / skill_used：直接追加新条目
- `sendMessage` 中：两个 batcher 并行工作。onEvent 回调中分发到对应 batcher
- done 事件处理：先 TextContentBatcher.flush()，再设 isStreaming = false
- 保留原有的错误处理和中断逻辑

**关键约束**：TextContentBatcher 的行为必须与现有 ChunkBatcher 完全等价，保证 content 的拼接粒度和时序不变。

- [ ] **Step 5: 运行测试，确认通过**

Run: `cd /root/agent_demo/web && npx vitest run src/store/__tests__/chatStore.test.ts`
Expected: 全部 PASS

- [ ] **Step 6: 浏览器验证 — chart 渲染不受影响**

操作：启动前后端，发送能触发 ```chart 图表的消息（如"画一个交易金额柱状图"）
预期：ECharts 图表正常渲染，无闪烁，chart_incomplete → chart 过渡平滑
**这是关键的回归验证——如果 chart 出问题，此 Task 的改造有 bug，必须修复后才能继续。**

- [ ] **Step 7: Commit**

```bash
git add web/src/api/client.ts web/src/store/chatStore.ts web/src/store/__tests__/chatStore.test.ts
git commit -m "feat: 前端 SSE 解析和双通道 Batcher 改造"
```

---

## Task 7: 前端工具名映射 + 参数摘要

**Files:**
- Create: `web/src/utils/toolLabels.ts`
- Test: `web/src/utils/__tests__/toolLabels.test.ts`

**验证策略：** 先写测试 → 确认失败 → 实现 → 确认通过

- [ ] **Step 1: 编写 toolLabels.test.ts**

- `test_all_tools_have_labels` — 所有已知工具名都有中文映射
- `test_get_summary_read_file` — read_file 返回文件路径 basename
- `test_get_summary_execute` — execute 返回命令文本（截断到 60 字符）
- `test_get_summary_task` — task 返回任务描述
- `test_get_summary_unknown_tool` — 未知工具返回空字符串

- [ ] **Step 2: 运行测试，确认失败**

Run: `cd /root/agent_demo/web && npx vitest run src/utils/__tests__/toolLabels.test.ts`
Expected: FAIL — Cannot find module '../toolLabels'

- [ ] **Step 3: 创建 toolLabels.ts**

导出：
- `TOOL_LABELS: Record<string, string>` — 工具英文名 → 中文名映射（与后端一致）
- `getToolSummary(name: string, args: Record<string, unknown>): string` — 根据工具名提取关键参数摘要：
  - read_file / write_file / edit_file → 返回文件路径（args.file_path 的 basename）
  - execute → 返回命令文本（args.command，截断到 60 字符）
  - task → 返回任务描述（args.description）
  - glob → 返回搜索路径（args.path 或 args.pattern）
  - grep → 返回搜索内容（args.pattern）
  - ls → 返回目录路径（args.path）
  - 其他 → 返回空字符串

- [ ] **Step 4: 运行测试，确认通过**

Run: `cd /root/agent_demo/web && npx vitest run src/utils/__tests__/toolLabels.test.ts`
Expected: 全部 PASS

- [ ] **Step 5: Commit**

```bash
git add web/src/utils/toolLabels.ts web/src/utils/__tests__/toolLabels.test.ts
git commit -m "feat: 前端工具名映射和参数摘要提取"
```

---

## Task 8: 前端增强组件

**Files:**
- Create: `web/src/components/Chat/ThinkingBlock.tsx`
- Create: `web/src/components/Chat/ToolCallBlock.tsx`
- Create: `web/src/components/Chat/SkillIndicator.tsx`
- Create: `web/src/components/Chat/SubAgentBlock.tsx`

**验证策略：** 每个组件创建后立即在浏览器中单独验证，不堆到最后

- [ ] **Step 1: 创建 ThinkingBlock.tsx**

Props: `{ content: string, isStreaming?: boolean }`
- 蓝色渐变背景（`linear-gradient(135deg, #e6f7ff, #f0f5ff)`），蓝色边框
- 默认折叠，点击展开/折叠，带过渡动画（max-height transition）
- 折叠态显示 "💭 思考过程" + 箭头图标
- 展开态显示完整思考内容，文本用较小字号
- isStreaming 时显示闪烁指示器

- [ ] **Step 2: 浏览器验证 ThinkingBlock**

操作：临时在 AssistantBubble 中硬编码一个 ThinkingBlock 测试数据
预期：蓝色卡片，默认折叠，点击展开有动画，内容正确显示

- [ ] **Step 3: 创建 ToolCallBlock.tsx**

Props: `{ toolCall: ToolCallInfo, toolResult?: ToolResultInfo, isStreaming?: boolean }`
- 浅灰背景，圆角卡片
- 头部行：工具中文名（label） + 关键参数摘要（getToolSummary） + 状态图标（✓成功 / ✗失败 / loading）
- 参数摘要行：默认显示，用淡色文字
- 可展开区域：点击展开完整参数（JSON 格式）和工具执行结果（如果 toolResult 存在）
- 子 Agent（task 工具）用橙色样式区分
- 无 toolResult 时显示 loading spinner

- [ ] **Step 4: 浏览器验证 ToolCallBlock**

操作：临时硬编码一个含 toolCall + toolResult 的测试数据
预期：卡片显示中文名 + 参数摘要（如"读取文件 /tmp/test.csv ✓"），点击展开显示完整参数和结果

- [ ] **Step 5: 创建 SkillIndicator.tsx**

Props: `{ name: string; description: string }`
- 绿色背景（`#f6ffed`），绿色边框（`#b7eb8f`）
- ⚡ 图标 + "使用 Skill: " + Skill 名称
- 鼠标悬停显示 description（Tooltip）

- [ ] **Step 6: 创建 SubAgentBlock.tsx**

Props: `{ description: string; isRunning: boolean; result?: string }`
- 橙色渐变背景（`linear-gradient(135deg, #fff7e6, #fffbe6)`），橙色边框
- 🤖 图标 + "子 Agent: " + 任务描述
- 运行中：显示闪烁的点 + "进行中"
- 完成：显示 ✓ + "已完成"，可展开查看结果

- [ ] **Step 7: 浏览器验证 SkillIndicator 和 SubAgentBlock**

操作：临时硬编码测试数据
预期：SkillIndicator 显示绿色标签 + tooltip；SubAgentBlock 显示橙色卡片 + 状态

- [ ] **Step 8: Commit**

```bash
git add web/src/components/Chat/ThinkingBlock.tsx web/src/components/Chat/ToolCallBlock.tsx web/src/components/Chat/SkillIndicator.tsx web/src/components/Chat/SubAgentBlock.tsx
git commit -m "feat: 添加 ThinkingBlock、ToolCallBlock、SkillIndicator、SubAgentBlock 组件"
```

---

## Task 9: 前端 AssistantBubble 改造

**Files:**
- Modify: `web/src/components/Chat/AssistantBubble.tsx`

**验证策略：** 改造后立即验证历史兼容和 chart 渲染

- [ ] **Step 1: 改造 AssistantBubble — 两段式渲染**

改造要点：
- 新增 Props 接收 events 数组（或从 message.events 读取）
- **增强段渲染**：遍历 `message.events`，按事件类型分发到对应组件：
  - thinking → ThinkingBlock
  - tool_call → ToolCallBlock（查找匹配的 tool_result 传入）
  - tool_result → 如果前面没有匹配的 tool_call（单独出现），也渲染为 ToolCallBlock
  - skill_used → SkillIndicator
- **文本段渲染**：保留现有的 `parseContent(message.content)` → MarkdownContent + ChartBlock 逻辑完全不变
- events 为 undefined 或空数组时，只渲染文本段（向后兼容）
- isEmpty（content 为空且 isStreaming）时显示 Spin（保留现有行为）
- streaming cursor 保留在文本段末尾

**关键约束**：parseContent 和 ChartBlock 的调用方式完全不变。content 字段的含义和行为不变。

- [ ] **Step 2: 浏览器验证 — 历史消息兼容（无 events 数据）**

操作：切换到改造前的历史会话（无 events 字段）
预期：消息正常显示，无报错，content 和 chart 渲染与改造前完全一致

- [ ] **Step 3: 浏览器验证 — 完整增强消息**

操作：发送能触发 thinking + tool_call + text 的消息
预期：按推理顺序显示 thinking 折叠卡片 → 工具调用卡片 → 最终文本回复

- [ ] **Step 4: 浏览器验证 — chart 渲染回归**

操作：发送能触发 ```chart 图表的消息
预期：ECharts 图表正常渲染，无闪烁，thinking/toolCall 出现在图表之前

- [ ] **Step 5: Commit**

```bash
git add web/src/components/Chat/AssistantBubble.tsx
git commit -m "feat: AssistantBubble 两段式渲染，支持 events 增强 + 保留 chart"
```

---

## Task 10: 前端 FilePanel + AppLayout 改造

**Files:**
- Create: `web/src/components/Chat/FilePanel.tsx`
- Modify: `web/src/components/Layout/AppLayout.tsx`
- Modify: `web/src/components/Layout/ChatHeader.tsx`

**验证策略：** 每个文件修改后立即验证

- [ ] **Step 1: 创建 FilePanel.tsx — 右侧文件面板**

- 面板宽度 200px，右侧显示
- 标题 "会话文件" + 文件数量
- 文件列表：每项显示文件图标 + 文件名 + 时间
- 按时间正排（最新在底部）
- 文件数据来源：从当前会话消息的 events 中提取 tool_result（name === "write_file"）的文件信息
- 点击文件项可展开查看文件内容（调用 read_file 或显示 tool_result 中的 content）

- [ ] **Step 2: 改造 ChatHeader.tsx — 增加文件面板开关按钮**

- 在头部右侧增加 "📁 文件 (N)" 按钮
- 点击切换 FilePanel 显隐
- N 为当前会话的文件数量

- [ ] **Step 3: 浏览器验证 — 文件按钮**

操作：打开聊天界面
预期：ChatHeader 右侧显示文件按钮，无文件时显示 "文件 (0)"

- [ ] **Step 4: 改造 AppLayout.tsx — 增加文件面板**

- 在 ContentArea 中增加 FilePanel（Flex Row）
- 增加 `showFilePanel` 状态控制面板显隐
- 将 showFilePanel 传递给 ChatHeader 和 FilePanel

- [ ] **Step 5: 浏览器验证 — 文件面板完整流程**

操作：发送触发 write_file 的请求（如"创建一个分析报告文件"）
预期：
- ChatHeader 文件数量增加
- 点击文件按钮，右侧出现 FilePanel
- 文件按时间正排（最新在底部）
- 点击文件可展开查看内容

- [ ] **Step 6: Commit**

```bash
git add web/src/components/Chat/FilePanel.tsx web/src/components/Layout/AppLayout.tsx web/src/components/Layout/ChatHeader.tsx
git commit -m "feat: 添加文件侧边栏和 AppLayout 布局改造"
```

---

## Task 11: 端到端集成验证

**Files:** 无新文件，纯验证步骤

**验证策略：** 逐项执行设计文档中的浏览器手动验证表

- [ ] **Step 1: 运行全部自动化测试**

Run: `cd /root/agent_demo && python -m pytest tests/ -v`
Run: `cd /root/agent_demo/web && npx vitest run`
Expected: 全部 PASS

- [ ] **Step 2: 浏览器手动验证清单**

| # | 验证项 | 操作 | 预期 |
|---|--------|------|------|
| 1 | thinking 折叠动画 | 发送触发 AI 思考的消息 | 蓝色渐变卡片，点击展开/折叠有过渡动画 |
| 2 | tool_call 实时展示 | 发送触发工具调用的消息 | 卡片按顺序出现，loading → 成功/失败 |
| 3 | tool_call 参数摘要 | 观察 tool_call 卡片 | 折叠态显示中文名 + 关键参数，展开显示完整参数 |
| 4 | tool_result 折叠 | 点击"查看结果" | 展开/折叠工具结果内容 |
| 5 | skill_used 标签 | 配置 Skill 后发送匹配请求 | 绿色标签出现，显示 Skill 名称 |
| 6 | 子 Agent 状态 | 发送触发子 Agent 的请求 | 橙色卡片，"进行中" → "已完成" |
| 7 | 文件面板 | 生成文件后打开面板 | 文件按时间正排，点击可查看 |
| 8 | 图表渲染 | 发送生成 ```chart 的请求 | ECharts 图表正常渲染，无闪烁 |
| 9 | 流式中断 | 传输中点停止 | thinking/toolCalls 保留，content 截止 |
| 10 | 多主题 | 三套主题切换 | 增强组件样式正确 |
| 11 | 历史恢复 | 切换到有历史的会话 | thinking/toolCalls 正确显示 |
| 12 | 长对话 | 连续多轮 | 滚动流畅无卡顿 |

- [ ] **Step 3: 修复发现的问题并提交**

如有问题，修复后提交：
```bash
git add -A
git commit -m "fix: 端到端验证问题修复"
```
