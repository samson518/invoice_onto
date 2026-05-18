流式事件系统重构方案（Timeline 版）
一、重构目标

当前系统已经不再是“单纯的流式文本聊天”，而是一个包含多种异步结构化事件的 AI Agent UI 系统。除了普通文本流之外，系统中已经同时存在：

tool_call / tool_result
skill_used
subagent_thinking
subagent_tool_call
subagent_tool_result
chart block
markdown/code block
thinking block

因此，当前系统真正的问题已经不再是“generator 太长”或者“if/else 太多”，而是：

流式文本与结构化事件已经共享同一个渲染层，但却没有共享统一的时间轴模型。

这会导致：

tool_call 插入位置不稳定
subagent block 漂移
文本 flush 时覆盖后续结构
markdown batching 与结构化事件 render 节奏冲突
React render 顺序与 Agent 实际执行顺序不一致

因此，本次重构的核心目标不是“完全统一所有事件”，而是：

统一协议入口、统一显示时间轴，但保留不同类型内容各自独立的渲染机制。

这是整个方案最核心的原则。

二、核心设计思想

整个系统拆分为四层：

LangGraph Stream
    ↓
Backend StreamEvent Pipeline
    ↓
Frontend Timeline Dispatcher
    ↓
Independent Render Pipelines

其中：

后端负责生成统一 StreamEvent
前端负责维护统一 Timeline
文本流与结构化事件分别进入不同渲染流水线
Timeline 只负责“显示顺序”
各 Pipeline 负责“内容更新”

这里必须强调：

Timeline 不负责内容拼装。
Timeline 只负责顺序稳定。

这是整个系统后续能稳定演进的关键。

三、后端重构方案
1. 引入统一 EventType

新增：

backend/event_types.py

定义：

from enum import StrEnum

class EventType(StrEnum):
    THINKING = "thinking"
    TEXT = "text"

    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"

    SKILL_USED = "skill_used"

    SUBAGENT_STARTED = "subagent_started"
    SUBAGENT_THINKING = "subagent_thinking"
    SUBAGENT_TEXT = "subagent_text"
    SUBAGENT_TOOL_CALL = "subagent_tool_call"
    SUBAGENT_TOOL_RESULT = "subagent_tool_result"

    DONE = "done"
    ERROR = "error"

目的：

消灭字符串散落
后端统一事件来源
前后端共享语义
降低新增事件时的修改范围

这里不引入 schema generation、OpenAPI 自动生成、zod codegen 等重型方案，因为当前事件规模并不值得建立完整 schema 编译链。

2. 定义统一 StreamEvent

新增：

backend/stream_events.py

定义：

from dataclasses import dataclass
from typing import Any

@dataclass
class StreamEvent:
    type: str
    payload: dict[str, Any]

注意：

这里不做复杂 inheritance，也不建立大量 Event Class。

因为：

后端主要作用是 transport
Python 侧并不需要复杂 domain model
事件最终还是会序列化成 JSON

保持轻量即可。

3. 提取 ToolCallAssembler

新增：

backend/tool_call_assembler.py

当前 generator() 中最大的复杂度来源之一，是：

tc_buf
tc_emitted_initial

以及：

partial JSON args 拼接
tool_call_chunk index 聚合
emit 时机控制

这些状态现在污染了整个 generator 生命周期。

重构后：

class ToolCallAssembler:

    def push_chunk(self, chunk) -> list[StreamEvent]:
        ...

它负责：

根据 chunk.index 聚合 args
缓冲 partial JSON
JSON parse
判断 emit/update 时机
返回标准 StreamEvent

generator 不再关心：

JSON 是否完整
chunk 是否结束
args 是否能 parse
是否第一次 emit

LangChain 的 weird streaming API 被彻底隔离。

4. 提取 SkillDetector

新增：

backend/skill_detector.py

当前主 Agent 与 SubAgent 中存在大量重复逻辑：

/skills/

路径检测。

统一提取：

def detect_skill_usage(...) -> SkillInfo | None:

统一：

skill path 检测
skill_name 提取
metadata 解析

主 Agent 与 SubAgent 共享。

彻底消灭重复。

5. 拆分 MainAgentAdapter

新增：

backend/main_agent_adapter.py

负责：

agent.astream(...)

消费。

输出：

StreamEvent

它内部：

使用 ToolCallAssembler
使用 SkillDetector
转换 LangChain Message → StreamEvent

这里有一个非常重要的原则：

LangChain message 不允许进入 generator 主逻辑。

否则 generator 永远会被 LangChain API 细节污染。

Adapter 的职责就是：

吸收框架复杂度。

6. 拆分 SubAgentAdapter

新增：

backend/subagent_adapter.py

当前：

_streaming_atask()

实际上已经是第二个 generator。

它同时负责：

updates/messages 双模式消费
skill 检测
event_queue forwarding
file summary
event conversion

职责严重混杂。

重构后：

class SubAgentAdapter:
    async def stream(self):

只输出：

StreamEvent

generator 不再知道 subagent 内部实现。

7. merge_async_streams()

新增：

backend/stream_utils.py

定义：

async def merge_async_streams(*streams):

内部：

asyncio.Queue

即可。

不引入 anyio。

因为当前项目全局 asyncio，没有必要增加运行时模型复杂度。

8. normalize_events()

新增：

backend/event_normalizer.py

作用：

统一事件后处理。

例如：

suppress duplicate events
parent binding
metadata cleanup
event shape normalize

这里不做 middleware framework。

只是：

async for event in stream:

顺序处理。

因为当前复杂度还不值得引入完整 pipeline abstraction。

9. SSE Encoder

新增：

backend/sse_encoder.py

作用：

StreamEvent -> SSE Frame

例如：

event: tool_call
data: {...}

generator 不再拼接字符串。

10. generator 最终形态

最终 generator：

async def generator():

    streams = [
        MainAgentAdapter(...).stream(),
        SubAgentAdapter(...).stream(),
    ]

    merged = merge_async_streams(*streams)

    async for event in normalize_events(merged):
        yield encode_sse(event)

    yield encode_sse(done_event())

此时 generator 的职责只剩：

stream orchestration
lifecycle management
SSE output

不再维护业务状态。

四、前端重构方案

这是整个系统真正最重要的部分。

当前问题并不是：

TextContentBatcher 不好

而是：

文本流与结构化事件的 render 时机不同，但系统中没有统一 Timeline。

五、保留并升级 TextContentBatcher

当前 TextContentBatcher 不应该删除。

因为它解决的是：

流式 markdown 的结构完整性问题。

这是必要层。

它应该被正式升级为：

StreamingRichTextAssembler

职责：

token buffering
markdown integrity
code fence stability
chart block extraction
render throttling

它不再是临时 patch。

而是正式架构层。

六、引入 Timeline 模型（核心）

新增：

timelineStore.ts

定义：

timelineIds: string[]
itemsById: Record<string, TimelineItem>

Timeline 的职责：

只负责显示顺序。

它不负责：

markdown 拼装
chart parsing
tool state
token buffering

这是整个架构最关键的边界。

七、Timeline 的核心规则

这是整个系统最重要的状态机。

规则如下：

规则一：连续 text event 合并到同一个 text block

例如：

text
text
text

没有其它结构化事件插入。

则：

text-1.content += delta

持续更新。

规则二：任何新的结构化可视事件都会打断当前 text block

例如：

text
tool_call
text

则：

第二段 text 必须创建 text-2

不能继续写 text-1。

因为：

tool_call 已经成为 timeline 中的新节点。

规则三：位置 append，内容 mutate

这是整个系统最重要的原则。

timeline：

timeline.push(...)

只发生一次。

后续：

item.content += delta

持续更新内容。

不允许：

reorder
splice
insertBefore

否则 UI 顺序一定失控。

八、Timeline 实际运行例子

这是最关键部分。

假设后端真实事件顺序如下：

第一帧：

{
  "type": "text",
  "delta": "我现在开始分析"
}

此时：

系统发现：

当前没有 activeTextBlock

于是：

创建：

text-1

timeline：

[text-1]

并设置：

activeTextBlockId = text-1

第二帧：

{
  "type": "text",
  "delta": "用户上传的数据"
}

因为：

activeTextBlock 仍存在

所以：

继续更新：

text-1.content += delta

timeline 完全不变。

第三帧：

{
  "type": "tool_call",
  "tool": "python"
}

此时：

tool_call 是新的可视结构。

所以：

第一步：

关闭：

activeTextBlockId

第二步：

创建：

tool-1

timeline：

[text-1, tool-1]

第四帧：

{
  "type": "text",
  "delta": "分析完成"
}

此时：

因为：

activeTextBlock 已被 tool_call 打断

所以：

必须创建：

text-2

timeline：

[text-1, tool-1, text-2]

后续 token：

持续更新：

text-2.content

整个过程中：

timeline 顺序从未发生变化。

因此：

React 不会 reorder
tool_call 不会漂移
subagent 不会乱飞
markdown flush 不会覆盖后续节点

这才是 Timeline 的真正价值。

九、为什么不会导致下面内容重新渲染

这是一个非常容易误解的问题。

当：

text-2.content += delta

时。

React 确实会重新 render：

<TextBlock text-2 />

但是：

timeline：

[text-1, tool-1, text-2]

完全没有变化。

因此：

<ToolCallBlock tool-1 />

不会重新挂载。

因为：

key={item.id}

稳定。

所以：

真正需要避免的不是 render。

React render 是正常行为。

真正需要避免的是：

timeline reorder

只要 timeline 稳定，React diff 成本其实很低。

十、最终前端结构

最终：

SSE Parser
    ↓
StreamEvent Dispatcher
    ├── Text Pipeline
    ├── Structured Event Pipeline
    └── System Pipeline

Text Pipeline：

StreamingRichTextAssembler

负责：

markdown stability
chart extraction
batching

Structured Pipeline：

负责：

tool_call
subagent
skill_used

Timeline：

负责：

UI 顺序稳定

React：

只负责：

timeline.map(renderItem)
十一、推荐落地顺序
Phase 1（优先级最高）
EventType
ToolCallAssembler
SkillDetector
merge_async_streams()
Phase 2
MainAgentAdapter
SubAgentAdapter
generator 精简
Phase 3（最重要）
Timeline Store
activeTextBlock 状态机
StreamingRichTextAssembler
Phase 4
structured event registry
replay/debug tooling
十二、最终总结

这个方案最核心的思想其实只有一句话：

文本流和结构化事件应该共享“统一时间轴”，但不应该共享“内容组装机制”。

因此：

Timeline 负责“显示顺序”
Assembler 负责“文本稳定性”
Structured Event Store 负责“结构化事件状态”
React 只负责 render timeline

而 Timeline 真正解决的问题，并不是“统一渲染”，而是：

让所有可视内容从第一次出现开始，就拥有稳定且不可漂移的位置。