"""
验证 SubAgent 流式输出可行性。

目标：
  1. 确认 subagent.ainvoke vs subagent.astream 的输出差异
  2. 验证 astream 能拿到哪些中间事件（thinking、tool_call、tool_result）
  3. 测试自定义 task 工具能否在流式执行中捕获中间步骤
"""

import asyncio
import sys

sys.path.insert(0, ".venv/lib/python3.13/site-packages")
sys.path.insert(0, "src")

from config import llm_config
from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware
from langchain.agents.middleware.types import ModelRequest, ModelResponse
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langgraph.checkpoint.memory import MemorySaver
from pydantic import BaseModel, Field

# 复用项目中的 PatchedChatOpenAI
from agent.llm_patch import PatchedChatOpenAI

THINKING_ENABLED = {"thinking": {"type": "enabled"}}


def make_llm(max_tokens=300):
    return PatchedChatOpenAI(
        model=llm_config.name,
        openai_api_key=llm_config.api_key,
        openai_api_base=llm_config.api_base,
        max_tokens=max_tokens,
        extra_body=THINKING_ENABLED,
    )


# ============================================================
# 场景 A：对比 ainvoke vs astream 的输出
# ============================================================
async def scenario_a():
    print("=" * 60)
    print("  场景 A：ainvoke vs astream 输出对比")
    print("=" * 60)

    # 创建一个简单的子 Agent
    sub_llm = make_llm(max_tokens=200)
    sub_agent = create_agent(
        sub_llm,
        system_prompt="你是一个助手，列出当前目录的文件。回答简短。",
    )

    sub_state = {"messages": [HumanMessage(content="列出当前目录有哪些文件")]}

    # A1: ainvoke（当前 SubAgentMiddleware 的做法）
    print("\n--- ainvoke 结果 ---")
    result = await sub_agent.ainvoke(sub_state)
    messages = result.get("messages", [])
    print(f"  返回消息数: {len(messages)}")
    for i, m in enumerate(messages):
        msg_type = type(m).__name__
        content_preview = (m.content or "")[:60] if hasattr(m, "content") else ""
        print(f"  [{i}] {msg_type}: {content_preview}...")

    # A2: astream（流式方式）
    print("\n--- astream 结果 ---")
    stream_events = []
    async for chunk in sub_agent.astream(
        sub_state,
        stream_mode="messages",
        version="v2",
    ):
        if chunk.get("type") == "messages":
            msg, metadata = chunk["data"]
            msg_type = type(msg).__name__
            event_info = {"type": msg_type}

            if isinstance(msg, AIMessage):
                reasoning = msg.additional_kwargs.get("reasoning_content", "")
                if reasoning:
                    event_info["reasoning"] = reasoning[:40]
                if msg.tool_calls:
                    event_info["tool_calls"] = [
                        {"name": tc.get("name", ""), "args_keys": list(tc.get("args", {}).keys())}
                        for tc in msg.tool_calls
                    ]
                if msg.content:
                    event_info["content"] = msg.content[:60]
            elif isinstance(msg, ToolMessage):
                event_info["tool_name"] = msg.name or ""
                event_info["content"] = (msg.content or "")[:60]

            stream_events.append(event_info)

    print(f"  流式事件总数: {len(stream_events)}")
    for i, ev in enumerate(stream_events):
        print(f"  [{i}] {ev}")

    return {"ainvoke_msgs": len(messages), "astream_events": len(stream_events)}


# ============================================================
# 场景 B：自定义流式 task 工具 — 用 astream 替代 ainvoke
# ============================================================
async def scenario_b():
    print("\n" + "=" * 60)
    print("  场景 B：自定义流式 task 工具")
    print("=" * 60)

    # 创建子 Agent
    sub_llm = make_llm(max_tokens=300)
    sub_agent = create_agent(
        sub_llm,
        system_prompt="你是一个数据分析助手。回答要详细，使用中文。",
    )

    # 收集中间事件的队列
    intermediate_events: list[dict] = []

    class TaskInput(BaseModel):
        description: str = Field(description="任务描述")

    def custom_task(description: str) -> str:
        """同步版本（不使用）"""
        raise NotImplementedError("Use async version")

    async def custom_atask(description: str) -> str:
        """流式版 task 工具：用 astream 捕获中间步骤，最终返回汇总结果"""
        sub_state = {"messages": [HumanMessage(content=description)]}
        final_messages = []

        async for chunk in sub_agent.astream(
            sub_state,
            stream_mode="messages",
            version="v2",
        ):
            if chunk.get("type") == "messages":
                msg, _ = chunk["data"]
                if isinstance(msg, AIMessage):
                    reasoning = msg.additional_kwargs.get("reasoning_content", "")
                    if reasoning:
                        intermediate_events.append({
                            "type": "sub_thinking",
                            "content": reasoning[:80],
                        })
                    if msg.tool_calls:
                        for tc in msg.tool_calls:
                            intermediate_events.append({
                                "type": "sub_tool_call",
                                "name": tc.get("name", ""),
                            })
                    if msg.content:
                        final_messages.append(msg.content)
                elif isinstance(msg, ToolMessage):
                    intermediate_events.append({
                        "type": "sub_tool_result",
                        "name": msg.name or "",
                        "content": (msg.content or "")[:80],
                    })

        # 返回最终结果
        return "".join(final_messages) if final_messages else "（无结果）"

    task_tool = StructuredTool.from_function(
        name="task",
        func=custom_task,
        coroutine=custom_atask,
        description="启动子 Agent 执行复杂任务",
        infer_schema=False,
        args_schema=TaskInput,
    )

    # 创建主 Agent，使用自定义 task 工具
    main_llm = make_llm(max_tokens=300)
    main_agent = create_agent(
        main_llm,
        tools=[task_tool],
        system_prompt="你是一个助手。当用户要求分析数据时，使用 task 工具委派子 Agent 完成。",
    )

    cp = MemorySaver()
    config = {"configurable": {"thread_id": "scenario-b"}}

    print("\n  执行主 Agent（含流式子 Agent）...")
    main_stream_events = []
    final_content = ""
    error = None

    try:
        async for chunk in main_agent.astream(
            {"messages": [HumanMessage(content="请分析以下交易是否可疑：张三向李四转账50000元")]},
            config=config,
            stream_mode="messages",
            version="v2",
        ):
            if chunk.get("type") == "messages":
                msg, _ = chunk["data"]
                msg_type = type(msg).__name__

                if isinstance(msg, AIMessage):
                    if msg.content:
                        final_content += msg.content
                    if msg.tool_calls:
                        for tc in msg.tool_calls:
                            main_stream_events.append({
                                "main_type": "tool_call",
                                "name": tc.get("name", ""),
                            })
                elif isinstance(msg, ToolMessage):
                    main_stream_events.append({
                        "main_type": "tool_result",
                        "name": msg.name or "",
                    })

    except Exception as e:
        error = str(e)[:200]

    print(f"\n  子 Agent 中间事件（{len(intermediate_events)} 个）:")
    for ev in intermediate_events:
        print(f"    {ev}")

    print(f"\n  主 Agent 流式事件（{len(main_stream_events)} 个）:")
    for ev in main_stream_events:
        print(f"    {ev}")

    print(f"\n  最终回复: {final_content[:100]}...")
    if error:
        print(f"  ❌ 错误: {error}")

    return {
        "intermediate_events": len(intermediate_events),
        "main_events": len(main_stream_events),
        "has_content": bool(final_content),
        "error": error,
    }


# ============================================================
# 场景 C：验证 subagent.astream 在 invoke 上下文中是否工作
# ============================================================
async def scenario_c():
    print("\n" + "=" * 60)
    print("  场景 C：subagent.astream 的完整事件类型分析")
    print("=" * 60)

    sub_llm = make_llm(max_tokens=300)
    sub_agent = create_agent(
        sub_llm,
        system_prompt="你是一个助手。先列出当前目录文件，然后读取 package.json 文件内容。",
    )

    sub_state = {"messages": [HumanMessage(content="帮我查看项目结构")]}

    # 使用双模式流获取更完整的事件
    event_types = {}
    async for chunk in sub_agent.astream(
        sub_state,
        stream_mode=["messages", "updates"],
        version="v2",
    ):
        ct = chunk.get("type", "")
        if ct not in event_types:
            event_types[ct] = 0
        event_types[ct] += 1

        if ct == "messages":
            msg, _ = chunk["data"]
            msg_type = type(msg).__name__

            if isinstance(msg, AIMessage):
                has_reasoning = bool(msg.additional_kwargs.get("reasoning_content"))
                has_tool_calls = bool(msg.tool_calls)
                has_content = bool(msg.content)
                if has_reasoning or has_tool_calls or has_content:
                    print(f"    AIMessage: reasoning={has_reasoning} tool_calls={has_tool_calls} content={has_content}")
            elif isinstance(msg, ToolMessage):
                print(f"    ToolMessage: name={msg.name} content_len={len(msg.content or '')}")

    print(f"\n  事件类型统计: {event_types}")
    return {"event_types": event_types}


async def main():
    print("╔════════════════════════════════════════════════════╗")
    print("║  SubAgent 流式输出可行性验证                       ║")
    print("║  模型: {}                    ".format(llm_config.name.ljust(36)) + "║")
    print("╚════════════════════════════════════════════════════╝")

    results = {}
    results["A"] = await scenario_a()
    results["B"] = await scenario_b()
    results["C"] = await scenario_c()

    # 汇总
    print("\n" + "=" * 60)
    print("  验证结论")
    print("=" * 60)
    print(f"  场景 A — ainvoke 返回 {results['A']['ainvoke_msgs']} 条消息，astream 产生 {results['A']['astream_events']} 个事件")
    print(f"  场景 B — 子 Agent 产生 {results['B']['intermediate_events']} 个中间事件，主 Agent 产生 {results['B']['main_events']} 个事件")
    print(f"  场景 C — 子 Agent 事件类型: {results['C']['event_types']}")
    print()

    if results["B"]["intermediate_events"] > 0:
        print("  ✅ 结论：用 astream 替代 ainvoke 可以捕获子 Agent 的中间步骤")
        print("  ✅ 自定义 task 工具可以在流式执行中收集中间事件")
        print("  📋 下一步：设计中间事件的 SSE 推送机制")
    else:
        print("  ❌ 中间事件为空，需要进一步排查")


if __name__ == "__main__":
    asyncio.run(main())
