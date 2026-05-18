## 前端重构规划（Vite + React + TypeScript）

> 修订记录
> - 2026-05-06 初始版本：项目骨架、组件架构、流式渲染、主题系统
> - 2026-05-07 增加聊天增强设计：结构化 SSE 事件流、ThinkingBlock/ToolCallBlock/SkillIndicator/SubAgentBlock/FilePanel

### 技术选型

| 类别 | 选型 | 版本 |
|------|------|------|
| 构建工具 | Vite | 5.x |
| 框架 | React + TypeScript | 18.x |
| UI 组件库 | Ant Design 5 | 5.x |
| 图表 | ECharts 5 + echarts-for-react | 5.x |
| Markdown | react-markdown + rehype-highlight | — |
| 状态管理 | Zustand | 4.x |
| SSE 通信 | 原生 fetch + ReadableStream | — |
| 样式 | Ant Design Token + CSS Modules | — |
| 项目位置 | `web/` 子目录，构建产物 `web/dist/` | — |

### 依赖清单

```
dependencies:
  react, react-dom                    ^18.3
  antd                                ^5.22
  @ant-design/icons                   ^5.5
  zustand                             ^4.5
  echarts                             ^5.5
  echarts-for-react                   ^3.0
  react-markdown                      ^9.0
  rehype-highlight                    ^7.0
  dayjs                               ^1.11

devDependencies:
  typescript                          ^5.6
  @types/react, @types/react-dom      ^18.3
  @vitejs/plugin-react                ^4.3
  vite                                ^5.4
```

### 三套配色主题

| 主题名 | 主色调 | 背景 | 适用 |
|--------|--------|------|------|
| 专业蓝（默认） | 深蓝 `#1677ff` + 金色 `#c4963c` | 浅灰白 | 日常办公 |
| 暗夜黑 | 青蓝 `#4a9eff` | `#141414` | 暗光环境 |
| 简约白 | 蓝灰 `#546e7a` | 纯白 | 轻量场景 |

### 组件架构

```
App
├── ThemeProvider                     # antd ConfigProvider + 3套 token
│
└── AppLayout (Flex Row)
    │
    ├── Sidebar (280px, 可折叠)
    │   ├── LogoArea                  # "反洗钱智能助手"
    │   ├── NewSessionButton          # "+ 新建会话"
    │   ├── SessionList               # 会话列表
    │   │   └── SessionItem           # 标题、时间、三点菜单(重命名/删除/导出)
    │   └── SidebarFooter             # 主题切换下拉
    │
    └── MainPanel (Flex Col, flex:1)
        ├── ChatHeader                # 当前会话标题 + 清空/导出
        ├── MessageList (滚动区)
        │   ├── WelcomeScreen         # 空会话引导
        │   └── MessageBubble[]
        │       ├── UserBubble        # 用户消息
        │       └── AssistantBubble   # AI 回复
        │           ├── MarkdownContent
        │           └── ChartBlock → ECharts
        └── InputArea                 # 自适应输入框 + 发送/停止按钮
```


### 流式渲染核心设计

#### SSE 接收 → Content 拼接

每次 chunk 到达 → 追加到 assistant message 的 content 字符串 → 触发 React 重渲染

#### Content 分段解析

每次 content 更新时，用解析函数将字符串拆为有序的 segments 数组：

```typescript
type Segment =
  | { type: "text"; content: string }
  | { type: "chart"; index: number; config: ChartConfig }
  | { type: "chart_incomplete"; index: number; raw: string }
```

解析规则：
1. 正则扫描 content，找到所有 ` ```chart ` 起始位置
2. 对每个起始位置，向后找闭合 ` ``` `
3. 闭合且 JSON 合法 → `{ type: "chart", config }`
4. 未闭合 → `{ type: "chart_incomplete", raw }`
5. 流式结束后仍有 incomplete → 降级为 text 段

#### 防闪烁策略

- 每个 segment 用稳定 key：`chart-${index}`
- ChartBlock 用 `React.memo` + `JSON.stringify` 浅比较
- 已完成的图表 config 不变 → 不重渲染 → ECharts 实例保持
- incomplete 段只渲染 Spin → 不影响 ECharts 实例
- 统一 key `chart-${index}`，incomplete → complete 时组件不卸载，Spin → 图表平滑过渡
- 只有 ` ```chart ` 开头的块识别为图表，其他代码块由 react-markdown 正常渲染

### 前端目录结构

```
web/src/
├── main.tsx
├── App.tsx
├── api/
│   ├── client.ts               # fetch 封装 + SSE 读取
│   └── types.ts                # API 类型
├── store/
│   ├── chatStore.ts            # 消息、loading、流式拼接
│   └── sessionStore.ts         # 会话列表、活跃会话
├── theme/
│   ├── themes.ts               # 3套 token 配置
│   └── ThemeProvider.tsx
├── components/
│   ├── Layout/
│   │   ├── AppLayout.tsx
│   │   ├── Sidebar.tsx
│   │   └── ChatHeader.tsx
│   ├── Chat/
│   │   ├── MessageList.tsx
│   │   ├── MessageBubble.tsx
│   │   ├── AssistantBubble.tsx
│   │   ├── MarkdownContent.tsx
│   │   ├── ChartBlock.tsx
│   │   ├── WelcomeScreen.tsx
│   │   └── InputArea.tsx
│   └── Session/
│       ├── SessionList.tsx
│       └── SessionItem.tsx
├── utils/
│   ├── chartParser.ts          # 解析 ```chart``` → ECharts option
│   └── export.ts               # 导出 Markdown
└── styles/
    └── global.css
```

### 执行步骤

| 步骤 | 内容 | 状态 |
|------|------|------|
| Step 1 | 初始化 Vite + React + TS 项目到 `web/`，安装依赖 | [ ] |
| Step 2 | 后端改造：添加 Session CRUD 接口，chat/clear 支持 thread_id | [ ] |
| Step 3 | 前端基础：ThemeProvider、AppLayout、Sidebar 骨架 | [ ] |
| Step 4 | 前端核心：chatStore、sessionStore、SSE 通信、MessageList + InputArea | [ ] |
| Step 5 | 前端增强：ChartBlock（折线图/柱状图/力导向图）、MarkdownContent | [ ] |
| Step 6 | Session 管理：SessionList、SessionItem、创建/删除/导出 | [ ] |
| Step 7 | 主题切换：3 套 token 配置 + 切换 UI | [ ] |

---

## 聊天增强设计

> 可行性报告：`experiments/chat-enhancement/2026-05-06-chat-enhancement-feasibility.md`
> reasoning_content 问题分析：`experiments/chat-enhancement/2026-05-06-reasoning-content-issue.md`
> 视觉样例：`docs/design/mockups/enhanced-v2.html`

### 需求概览

在现有聊天界面基础上增加 5 项增强功能，展示 AI 的推理过程和工具使用：

| # | 功能 | 说明 |
|---|------|------|
| 1 | 思考信息展示 | 显示 AI thinking 内容，蓝色渐变折叠卡片，显示耗时 |
| 2 | 工具调用展示 | 显示工具调用（中文名）、成功/失败状态、可折叠结果 |
| 3 | 文件侧边栏 | 右侧面板显示会话中生成的文件列表，按时间正排（最新在底部） |
| 4 | Skill 使用展示 | 绿色标签，显示当前使用的 Skill 名称 |
| 5 | 子 Agent 调用展示 | 橙色卡片，显示子 Agent 任务描述和运行状态 |

**不可破坏的约束：** 现有的 ECharts 图表渲染能力必须完整保留。

### 核心架构：双通道

改造的核心原则是**图表渲染链路完全不动**。新增结构化事件走独立通道：

```mermaid
flowchart LR
    SSE["SSE 结构化事件流"] --> Parser["SSE 帧解析器"]
    Parser --> Dispatcher["事件分发器"]
    Dispatcher --> TextChannel["TextContentBatcher\n（保留现有逻辑）"]
    Dispatcher --> StructChannel["StructuredEventBatcher\n（新增）"]
    TextChannel --> Content["message.content\n（纯字符串追加）"]
    Content --> ChartParser["chartParser"]
    ChartParser --> ChartBlock["ChartBlock → ECharts\n（完全不变）"]
    StructChannel --> NewFields["message.events[]\n（有序事件数组）"]
    NewFields --> NewComponents["ThinkingBlock\nToolCallBlock\nSkillIndicator\nSubAgentBlock"]
```

### 后端改造

#### SSE 事件流格式

**设计决策**：将当前 generator 的纯文本 yield 改为标准 SSE 事件格式（`event: xxx\ndata: JSON\n\n`）。

**为什么**：当前 SSE 流只传递 `msg.content` 纯文本，丢弃了 `reasoning_content`、`tool_calls` 等所有元信息。改为结构化事件后，前端可以根据事件类型分别处理不同内容，实现 thinking、工具调用等功能的展示。

**事件类型与输出方式**：

| 事件 | 输出方式 | 说明 |
|------|----------|------|
| `thinking` | **流式**（逐 token） | reasoning_content 随 AIMessageChunk 逐步到达，每个 chunk 输出一个 thinking 事件，前端拼接显示 |
| `tool_call` | **一次性** | LangGraph 的 AIMessageChunk 会逐步输出 tool_calls 的 name 和 args，但需等 args 完整（收到完整 JSON）后才能一次性输出，否则前端无法使用不完整的 args |
| `tool_result` | **一次性** | ToolMessage 是工具执行完成后一次性返回的，不是流式 |
| `skill_used` | **一次性** | 检测到 read_file 匹配 SKILL.md 路径时立即输出 |
| `text` | **流式**（逐 token） | 与当前行为相同，每个 content chunk 输出一个 text 事件，前端通过 TextContentBatcher 拼接 |
| `done` | **一次性** | 流结束时输出 |

**为什么 thinking 和 text 是流式而 tool_call 是一次性**：thinking 和 text 是大模型的生成内容，逐 token 产出，用户需要实时看到"正在思考"和"正在输出"的过程。tool_call 的 args 是结构化参数（如 `{file_path: "/some/path"}`），在未完整时没有展示意义，且前端需要完整的 args 才能关联 tool_result。

**thinking 的前端处理**：thinking 事件追加到 events 数组中最后一个 type 为 thinking 的事件的 content 字段（拼接），而非每次新增一个 thinking 事件。当中间插入其他事件（tool_call/skill_used）后再次收到 thinking 事件时，才新增一个 thinking 事件条目。这样前端可以展示多段独立的思考过程，每段内是流式增长的文本。

**工具名中文映射**：后端维护 `TOOL_LABELS` 字典（如 `read_file → 读取文件`、`task → 启动子 Agent`），在 `tool_call` 和 `tool_result` 事件中同时输出英文 `name` 和中文 `label`，前端直接使用 `label` 展示。

**Skill 使用检测机制**：Skill 采用渐进式披露——AI 用 `read_file` 读取 SKILL.md 时才表示使用该 Skill。后端从 `skills_metadata` 预构建 SKILL.md 路径到 Skill 名称的映射，流中检测到匹配路径时额外输出 `skill_used` 事件。

**为什么在后端做映射而非前端**：后端已有 `skills_metadata` 和工具名称信息，由后端统一映射可减少前端维护成本，且消息恢复 API 也需要同样的映射逻辑。

#### 消息恢复 API 改造

**设计决策**：`get_session_messages` 从 checkpoint 提取完整消息信息，将 AIMessage 中的 thinking/tool_calls 和 ToolMessage 中的 tool_result 统一归入 `events` 有序数组。

**为什么**：当前恢复 API 只提取 `content`，历史会话无法展示 thinking 和工具调用。改造后，前端无论是流式接收还是从历史恢复，都使用同一套 `events` 数据结构渲染，避免两套渲染逻辑。

**ToolMessage 归属策略**：LangGraph 的 checkpoint 中，ToolMessage 是独立消息。设计上将 ToolMessage 的 `tool_result` 信息回填到前一个 assistant 消息的 `events` 数组中，使前端每个 assistant 消息自包含其所有增强信息。

### 前端改造

#### 数据模型：events 有序数组

**设计决策**：在 ChatMessage 上新增 `events?: StreamEvent[]` 可选字段，按时间顺序记录所有非文本事件（thinking、tool_call、tool_result、skill_used）。

**为什么用有序数组而非分字段**：AI 的推理流程是交错的——思考→Skill→再思考→工具→子Agent→文本回复。如果按字段分开存储（`thinking: string`、`toolCalls: []`），会丢失这种交错关系，无法还原 AI 的推理时间线。有序数组保留了每个事件出现的先后顺序，前端按数组顺序渲染即可。

**向后兼容**：`events` 为可选字段，旧数据中不存在时，AssistantBubble 只渲染 `content` 部分（与当前行为完全一致）。

#### SSE 帧解析器

**设计决策**：在 `client.ts` 中实现帧缓冲区，维护一个 `buffer` 字符串累积原始 chunk，按 `\n\n` 提取完整 SSE 事件帧后再解析。

**为什么**：ReadableStream 的 `reader.read()` 返回的 chunk 是任意字节边界切割的原始数据，一个 SSE 事件帧（`event: ...\ndata: ...\n\n`）可能跨越多个 chunk。如果直接按 chunk 解析，跨帧的 JSON 会解析失败，导致包含 chart 代码块的文本片段丢失，破坏图表渲染。

**回调签名变更**：从 `onChunk(chunk: string)` 改为 `onEvent(event: SSEEvent)`，将 SSE 帧解析的复杂性封装在 `client.ts` 内部，store 层只处理结构化事件。

#### 双通道 Batcher

**设计决策**：将现有 `ChunkBatcher` 拆分为两个独立的处理器：

- **TextContentBatcher**：只处理 `text` 事件的 content 拼接，100ms 批处理，追加到 `message.content`
- **StructuredEventBatcher**：处理 thinking/tool_call/tool_result/skill_used 事件，即时更新 `message.events` 数组。对于流式的 thinking 事件，拼接逻辑为：如果 events 末尾已是 thinking 事件则追加 content，否则新增 thinking 事件条目。对于一次性的 tool_call/tool_result/skill_used，直接追加新条目。

**为什么拆分而非改造现有 Batcher**：这是保护图表渲染的核心设计。当前 chart 渲染链路（content 追加 → chartParser 解析 → ChartBlock 渲染）隐式依赖 `message.content` 是一个单调递增的字符串。将文本处理和结构化事件处理解耦后，chart 渲染链路完全不受影响，新增功能的 bug 也不会波及图表。

**done 事件时序**：收到 `done` 事件时，必须先触发 TextContentBatcher flush（确保最后的 text content 写入），然后再设 `isStreaming = false`。如果顺序颠倒，chartParser 会在 `isStreaming=false` 的状态下解析不完整的 content，把未完成的 chart 降级为文本。

#### 组件架构变更

AssistantBubble 改造为两段式渲染：

1. **增强段**：遍历 `events` 数组，按时间顺序渲染 ThinkingBlock（折叠卡片）、ToolCallBlock（状态卡片）、SkillIndicator（标签）、SubAgentBlock（子 Agent 卡片）
2. **文本段**：渲染 `content` 中的 MarkdownContent 和 ChartBlock（与当前完全相同）

**渲染顺序与 AI 推理流程一致**：思考 → Skill → 思考 → 工具调用 → 工具结果 → 子Agent → 最终文本（含图表）。

**tool_call 与 tool_result 的关联**：`tool_result` 通过 `toolCallId` 与对应的 `tool_call` 关联。当 tool_call 出现但尚未收到 tool_result 时，ToolCallBlock 显示 loading 状态；tool_result 到达后更新为成功/失败状态并显示可折叠的结果内容。

**ToolCallBlock 参数展示策略**：默认折叠，显示工具中文名 + 关键参数摘要；点击展开后显示完整参数和执行结果。不同工具的摘要规则：

| 工具 | 折叠态摘要 | 展开态内容 |
|------|-----------|-----------|
| read_file | `读取文件` + 文件路径 | 完整路径 + 文件内容 |
| write_file | `写入文件` + 文件路径 | 完整路径 + 写入内容 |
| execute | `执行命令` + 命令文本 | 完整命令 + 输出结果 |
| task | `启动子 Agent` + 任务描述 | 完整描述 + 子 Agent 类型 |
| ls / glob / grep | 工具名 + 搜索路径/关键词 | 完整参数 + 结果列表 |
| 其他 | 工具中文名 | 完整 args JSON + 结果 |

**为什么用摘要而非全部展示**：部分工具参数很长（如 execute 的完整命令、write_file 的文件内容），默认平铺会影响阅读节奏。摘要提供上下文，展开满足细节需求。

#### AppLayout 改造

**设计决策**：在 MessageList 右侧增加可收起的 FilePanel（200px），通过 ChatHeader 的按钮切换显示/隐藏。

**文件列表数据来源**：监听 `tool_result` 事件中 `name === "write_file"` 的调用，从 `args` 中提取文件路径和名称，按时间正排（最新在底部）。

**为什么监听事件而非调用沙箱 API**：流式场景下，文件信息已经随事件到达，无需额外 API 调用。历史会话恢复时，文件信息从 checkpoint 的 ToolMessage 中提取。

### 测试验证策略

#### pytest 自动化测试（后端）

| 测试项 | 测试内容 | 文件位置 |
|--------|----------|----------|
| SSE 事件格式 | 验证 generator 输出的每个事件符合 `event: xxx\ndata: {...}\n\n` 格式 | `tests/test_sse_format.py` |
| thinking 事件 | 模拟 AIMessage 含 reasoning_content，验证输出 `event: thinking` | `tests/test_sse_format.py` |
| tool_call 事件 | 模拟 AIMessage 含 tool_calls，验证输出正确的 `event: tool_call` 含中文 label | `tests/test_sse_format.py` |
| tool_result 事件 | 模拟 ToolMessage，验证输出 `event: tool_result` 含 status | `tests/test_sse_format.py` |
| skill_used 事件 | 模拟 read_file 调用匹配 SKILL.md 路径，验证输出 `event: skill_used` | `tests/test_sse_format.py` |
| done 事件 | 验证流结束时输出 `event: done` | `tests/test_sse_format.py` |
| 消息恢复 API | 验证 get_session_messages 返回含 events 数组的完整消息（thinking/toolCall/toolResult 按顺序排列） | `tests/test_message_recovery.py` |
| 历史兼容性 | 验证无 events 字段的历史 checkpoint 消息仍能正确恢复（events 为空则不返回该字段） | `tests/test_message_recovery.py` |
| 帧完整性 | 快速连续发送多个事件，验证无丢帧、无截断 | `tests/test_sse_format.py` |
| JSON 转义 | content 含特殊字符（引号、换行、中文）时 JSON 序列化正确 | `tests/test_sse_format.py` |

#### Vitest 自动化测试（前端）

| 测试项 | 测试内容 | 文件位置 |
|--------|----------|----------|
| SSE 帧解析 | 验证帧缓冲区正确处理跨 chunk 的 SSE 事件帧 | `web/src/api/__tests__/sse-parser.test.ts` |
| 帧边界 | 模拟 chunk 在 event/data/data 之间任意位置断裂，验证正确恢复 | `web/src/api/__tests__/sse-parser.test.ts` |
| 事件分发 | 验证 text 事件走 TextContentBatcher、其他事件走 StructuredEventBatcher | `web/src/store/__tests__/chatStore.test.ts` |
| content 拼接 | 连续多个 text 事件，验证 message.content 严格追加、无丢失 | `web/src/store/__tests__/chatStore.test.ts` |
| 结构化字段更新 | 验证 events 数组按顺序追加 thinking/toolCall/skillUsed 事件 | `web/src/store/__tests__/chatStore.test.ts` |
| done 时序 | 验证收到 done 后先 flush 再设 isStreaming=false | `web/src/store/__tests__/chatStore.test.ts` |
| chartParser 不受影响 | 含 ```chart 代码块的 content 仍能正确解析为 chart segment | `web/src/utils/__tests__/chartParser.test.ts` |
| 历史消息兼容 | 无新字段的 ChatMessage 仍能正确渲染 | `web/src/components/Chat/__tests__/AssistantBubble.test.tsx` |
| 工具名映射 | 验证英文工具名正确映射为中文 | `web/src/utils/__tests__/toolLabels.test.ts` |
| 类型安全 | SSEEvent 联合类型的窄化和默认值处理 | 编译期 TypeScript 检查 |

#### 浏览器手动验证（不可自动化）

| 验证项 | 操作步骤 | 预期效果 |
|--------|----------|----------|
| thinking 折叠动画 | 发送触发 AI 思考的消息 | 蓝色渐变卡片，点击展开/折叠有过渡动画 |
| tool_call 实时展示 | 发送触发工具调用的消息 | 工具调用卡片按顺序出现，状态从 loading 变为 成功/失败 |
| tool_result 折叠 | 点击工具调用的"查看结果" | 展开/折叠工具结果内容 |
| skill_used 标签 | 配置 Skill 后发送匹配请求 | 绿色标签出现，显示 Skill 名称 |
| 子 Agent 状态 | 发送触发子 Agent 的请求 | 橙色卡片显示"进行中"动画，完成后变为"已完成" |
| 文件面板 | 生成文件后打开文件面板 | 文件列表按时间正排，点击文件可查看 |
| 图表渲染 | 发送生成 ```chart 代码块的请求 | ECharts 图表正常渲染，无闪烁 |
| 流式中断 | 流式传输中点击停止按钮 | 已有的 thinking/toolCalls 保留，content 截止到当前位置 |
| 多主题兼容 | 分别在专业蓝/暗夜黑/简约白下测试 | 增强组件在三套主题下样式正确 |
| 历史会话恢复 | 切换到有历史的会话 | 历史消息中的 thinking/toolCalls 正确显示 |
| 长对话性能 | 连续多轮对话 | 消息列表滚动流畅，无卡顿 |