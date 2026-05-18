# langchain-deepseek 多轮工具调用 reasoning_content 回传问题

> 创建日期: 2026-05-06

## 问题描述

使用 `langchain-deepseek`（v1.0.1）的 `ChatDeepSeek` 类，配合 LangGraph 的 `create_deep_agent` 创建 Agent 时，开启 DeepSeek thinking 模式后，**多轮工具调用场景下第二轮 API 调用会返回 400 错误**。

错误信息：
```
Error code: 400 - {'error': {'message': 'The reasoning_content in the thinking mode must be passed back to the API.', 'type': 'invalid_request_error'}}
```

## 环境

| 项目 | 值 |
|------|-----|
| Python | 3.13 |
| langchain-deepseek | 1.0.1 |
| langchain-openai | 0.3.x |
| langchain-core | 0.3.x |
| langgraph | 最新版 |
| DeepSeek 模型 | deepseek-chat（通过自定义 api_base 代理） |
| thinking 开启方式 | `extra_body={"thinking": {"type": "enabled"}}` |

## DeepSeek 官方要求

根据 DeepSeek 官方文档（https://api-docs.deepseek.com/zh-cn/guides/thinking_mode）：

> 在两个 `user` 消息之间，如果模型**进行了工具调用**，则中间 `assistant` 的 `reasoning_content` **必须回传给 API**。若未正确回传，API 会返回 400 报错。

官方示例代码的做法是直接使用 OpenAI SDK：
```python
# 官方示例：直接 append message 对象，reasoning_content 天然保留
messages.append(response.choices[0].message)
```

## 复现场景

### 场景 A：单轮无工具调用 —— 正常

```python
from langchain_deepseek import ChatDeepSeek

llm = ChatDeepSeek(
    model="deepseek-chat",
    api_key="...",
    api_base="...",
    extra_body={"thinking": {"type": "enabled"}},
)

async for chunk in llm.astream([HumanMessage(content="1+1=?")]):
    if chunk.additional_kwargs.get("reasoning_content"):
        # ✅ reasoning_content 正常捕获
        ...
```

**结果**：reasoning_content 被正确捕获到 `additional_kwargs["reasoning_content"]`。

### 场景 B：ChatDeepSeek 直接使用 + 绑定工具，单轮 —— 正常

```python
llm = ChatDeepSeek(..., extra_body=THINKING_ENABLED).bind_tools([get_weather])

async for chunk in llm.astream([HumanMessage(content="北京天气怎么样？")]):
    if chunk.additional_kwargs.get("reasoning_content"):
        # ✅ reasoning_content 正常捕获
        ...
    if hasattr(chunk, "tool_call_chunks") and chunk.tool_call_chunks:
        # ✅ tool_calls 正常捕获
        ...
```

**结果**：reasoning_content 和 tool_calls 都正常。

### 场景 C：ChatDeepSeek + LangGraph create_deep_agent —— 400 错误

```python
from langchain_deepseek import ChatDeepSeek
from deepagents import create_deep_agent
from langgraph.checkpoint.memory import MemorySaver

llm = ChatDeepSeek(
    model="deepseek-chat",
    api_key="...",
    api_base="...",
    extra_body={"thinking": {"type": "enabled"}},
)

agent = create_deep_agent(
    model=llm,
    checkpointer=MemorySaver(),
    system_prompt="你是一个助手。",
)

# 第一轮：模型思考 → 调用工具（如 ls）→ 正常
# 第二轮：模型收到工具结果后继续思考 → 400 错误
async for chunk in agent.astream(
    {"messages": [HumanMessage(content="列出当前目录文件")]},
    config={"configurable": {"thread_id": "test"}},
    stream_mode="messages",
    version="v2",
):
    ...
```

**结果**：第一轮工具调用成功，但 LangGraph agent loop 进行第二轮 API 调用时（将历史 AIMessage 重新发给 API），DeepSeek 返回 400 错误。

### 场景 D：ChatOpenAI + create_deep_agent（不开 thinking） —— 正常

```python
from langchain_openai import ChatOpenAI

llm = ChatOpenAI(
    model="deepseek-chat",
    api_key="...",
    api_base="...",
    # 不开 thinking
)

agent = create_deep_agent(model=llm, ...)
```

**结果**：工具调用多轮正常，无错误。

## 源码级分析

### ChatDeepSeek 如何捕获 reasoning_content

文件：`langchain_deepseek/chat_models.py`

**非流式**（第 275-278 行）：
```python
if choices and hasattr(choices[0].message, "reasoning_content"):
    rtn.generations[0].message.additional_kwargs["reasoning_content"] = \
        choices[0].message.reasoning_content
```

**流式**（第 310-313 行）：
```python
if (reasoning_content := top.get("delta", {}).get("reasoning_content")) is not None:
    generation_chunk.message.additional_kwargs["reasoning_content"] = reasoning_content
```

**结论**：ChatDeepSeek 正确地将 API 返回的 `reasoning_content` 存入 AIMessage 的 `additional_kwargs["reasoning_content"]`。

### ChatDeepSeek 如何构建请求（_get_request_payload）

文件：`langchain_deepseek/chat_models.py` 第 235-257 行：

```python
def _get_request_payload(self, input_, *, stop=None, **kwargs):
    payload = super()._get_request_payload(input_, stop=stop, **kwargs)
    for message in payload["messages"]:
        if message["role"] == "tool" and isinstance(message["content"], list):
            message["content"] = json.dumps(message["content"])
        elif message["role"] == "assistant" and isinstance(message["content"], list):
            text_parts = [
                block.get("text", "")
                for block in message["content"]
                if isinstance(block, dict) and block.get("type") == "text"
            ]
            message["content"] = "".join(text_parts) if text_parts else ""
    return payload
```

**问题**：这里只处理了两件事：
1. tool 消息的 content 从 list 序列化为 string
2. assistant 消息的 content 从 list 拼接为 string

**没有处理 `reasoning_content` 的回传。**

### 父类 BaseChatOpenAI 的消息转换链路

文件：`langchain_openai/chat_models/base.py`

`_get_request_payload` 调用链：

```
_get_request_payload (1539-1543行)
  → 对 AIMessage 调用 _convert_from_v1_to_chat_completions
  → 然后调用 _convert_message_to_dict
    → 内部调用 _format_message_content
```

**`_convert_from_v1_to_chat_completions`**（`langchain_openai/_compat.py:156-174`）：
```python
def _convert_from_v1_to_chat_completions(message: AIMessage) -> AIMessage:
    if isinstance(message.content, list):
        new_content = []
        for block in message.content:
            if isinstance(block, dict):
                block_type = block.get("type")
                if block_type == "text":
                    new_content.append({"type": "text", "text": block["text"]})
                elif block_type in ("reasoning", "tool_call"):
                    pass  # ← 直接跳过 reasoning 块
                else:
                    new_content.append(block)
        return message.model_copy(update={"content": new_content})
    return message
```

**`_format_message_content`**（`base.py:260-281`）：
```python
if (
    isinstance(block, dict)
    and "type" in block
    and (
        block["type"] in ("tool_use", "thinking", "reasoning_content")
        # ↑ reasoning_content 被列入过滤名单
    )
):
    continue  # ← 直接跳过
```

**`_convert_message_to_dict`**（`base.py:321-400`）：
- 构建 `{"role": "assistant", "content": ..., "tool_calls": ...}` 格式
- **没有处理 `additional_kwargs["reasoning_content"]`**
- 没有将 reasoning_content 加回请求的任何逻辑

### LangChain 内部的 reasoning 转换机制

LangChain Core 中有一个函数 `_extract_reasoning_from_additional_kwargs`，会自动将 `additional_kwargs["reasoning_content"]` 转为 content 列表中的 `{"type": "reasoning", "reasoning": "..."}` 块。但这个块在上面的转换链路中被过滤掉了。

## 完整的问题链路

```
第 1 轮 API 调用:
  DeepSeek API 返回 reasoning_content
  → ChatDeepSeek._create_chat_result 捕获到 additional_kwargs["reasoning_content"] ✅
  → LangGraph 将 AIMessage 存入 checkpoint（完整保留）✅

第 2 轮 API 调用（agent loop 继续）:
  LangGraph 从 checkpoint 恢复历史 AIMessage
  → BaseChatOpenAI._get_request_payload 开始构建请求
    → _convert_from_v1_to_chat_completions: 过滤 "reasoning" 块 ❌
    → _convert_message_to_dict: 不处理 additional_kwargs["reasoning_content"] ❌
      → _format_message_content: 过滤 "reasoning_content" 块 ❌
  → ChatDeepSeek._get_request_payload: 只处理 content list→string，不处理 reasoning ❌
  → 发给 DeepSeek API 的请求中缺少 reasoning_content
  → DeepSeek API 返回 400 ❌
```

## 我们的验证尝试

1. **verify_chat_enhancement.py**：5 项验证脚本，确认了单轮场景下 reasoning_content 捕获正常，但完整 agent 流中报错。

2. **verify_chat_comparison.py**：4 场景对照实验：
   - A（直接无工具）✅
   - B（直接有工具）✅
   - C（DeepAgents + thinking）❌ 400 错误
   - D（DeepAgents 不开 thinking）✅

## 疑问

1. **langchain-deepseek 1.0.1 是否有更新版本修复了此问题？**

2. **是否有其他使用方式可以绕过这个问题？** 比如通过某种配置让 ChatDeepSeek 自动回传 reasoning_content。

3. **其他基于 LangChain 的 Agent 框架（如 LangGraph、LangChain Agent Executor）是如何处理 DeepSeek thinking 模式的？** 如果这个 bug 真的存在，那所有使用 LangChain + DeepSeek thinking 的 Agent 都会有这个问题。

4. **是否需要我们自行补丁 `ChatDeepSeek._get_request_payload`**，在 assistant message 转换后将 `additional_kwargs["reasoning_content"]` 加回请求？类似：

```python
def _get_request_payload(self, input_, *, stop=None, **kwargs):
    payload = super()._get_request_payload(input_, stop=stop, **kwargs)

    for i, message in enumerate(payload["messages"]):
        # 已有逻辑...
        if message["role"] == "tool" and isinstance(message["content"], list):
            message["content"] = json.dumps(message["content"])
        elif message["role"] == "assistant" and isinstance(message["content"], list):
            text_parts = [...]
            message["content"] = "".join(text_parts) if text_parts else ""

        # 补丁：回传 reasoning_content
        # 但问题是：此时原始 AIMessage 的 additional_kwargs 信息已经丢失
        # payload["messages"] 是 dict 列表，不包含 additional_kwargs

    return payload
```

这里有个关键难点：当 `_get_request_payload` 拿到的 `payload["messages"]` 已经是 dict 列表了，`additional_kwargs` 信息在父类的转换过程中已被丢弃。所以需要在父类转换**之前**从原始 AIMessage 中提取 reasoning_content。

## 相关文件路径

| 文件 | 说明 |
|------|------|
| `langchain_deepseek/chat_models.py` | ChatDeepSeek 实现 |
| `langchain_openai/chat_models/base.py` | BaseChatOpenAI 实现 |
| `langchain_openai/_compat.py` | v1 消息格式转换 |
| `experiments/verify_chat_comparison.py` | 4 场景对照验证脚本 |
| `experiments/verify_chat_enhancement.py` | 5 项功能验证脚本 |
