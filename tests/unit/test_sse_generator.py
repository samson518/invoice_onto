"""测试 SSE generator 双源消费架构。

核心验证：
1. 主 Agent 流结束后 generator 产出 done 事件（sentinel 机制正确）
2. 子 Agent 事件通过 pump_sub 实时汇入 unified_queue
3. 子 Agent 事件以 subagent_tool_call/subagent_tool_result SSE 类型输出
4. 没有子 Agent 时 generator 也能正常结束
5. sentinel 缺失时 generator 会卡死（回归测试）

这些测试使用真正的 _build_streaming_task_tool 构建 task 工具，
sentinel 由 _streaming_atask 自己产出，不是测试框架注入的。
"""

import asyncio
import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain.tools import ToolRuntime

from agent.agent import _build_streaming_task_tool
from agent.sse_events import get_tool_label, sse_event


def _parse_sse(raw: str):
    """解析单条 SSE 字符串为 (event_type, data_dict)。"""
    lines = raw.strip().split("\n")
    event = lines[0].split(": ", 1)[1]
    data_str = lines[1].split(": ", 1)[1]
    return event, json.loads(data_str)


def _make_chunk(msg):
    return {"type": "messages", "data": (msg, {})}


def _make_sub_agent(chunks):
    """构造 mock 子 Agent，astream 返回给定的 chunks 列表。"""

    class MockSubAgent:
        async def astream(self, state, *, stream_mode=None, version=None):
            for c in chunks:
                yield c

    return MockSubAgent()


def _make_runtime(tool_call_id="task_tc", state=None):
    """构造 mock ToolRuntime。"""
    if state is None:
        state = {"messages": [HumanMessage(content="test")]}
    return ToolRuntime(
        tool_call_id=tool_call_id,
        state=state,
        config={},
        context=None,
        store=None,
        stream_writer=None,
        execution_info=None,
        server_info=None,
    )


async def _run_dual_source_with_real_task_tool(
    main_chunks: list,
    sub_agent_chunks: list,
):
    """使用真正的 _build_streaming_task_tool 构建双源消费。

    event_queue 和 sentinel 由 task 工具自己管理，
    不由测试框架注入。

    Args:
        main_chunks: 主 Agent astream 产出的 chunk 列表
        sub_agent_chunks: 子 Agent astream 产出的 chunk 列表
            （task 工具内部执行子 Agent 时产出的）

    Returns:
        generator yield 的所有 SSE 字符串列表
    """
    event_queue: asyncio.Queue = asyncio.Queue()
    unified_queue: asyncio.Queue = asyncio.Queue()
    results = []

    sub_agent = _make_sub_agent(sub_agent_chunks)
    task_tool = _build_streaming_task_tool(sub_agent, event_queue)

    async def pump_main():
        for c in main_chunks:
            await unified_queue.put(("main", c))
        await unified_queue.put(("main_end", None))

    async def pump_sub():
        while True:
            event = await event_queue.get()
            await unified_queue.put(("sub", event))
            if event is None:
                break

    main_task = asyncio.create_task(pump_main())
    sub_task = asyncio.create_task(pump_sub())

    # 后台执行 task 工具（模拟 tool_node 调用 task）
    async def run_task():
        runtime = _make_runtime()
        await task_tool.coroutine("测试任务", "general-purpose", runtime)

    task_coro = asyncio.create_task(run_task())

    main_done = False
    sub_done = False

    try:
        while not (main_done and sub_done):
            source, data = await asyncio.wait_for(unified_queue.get(), timeout=5.0)

            if source == "main_end":
                main_done = True
                continue
            if source == "main":
                chunk = data
                if chunk.get("type") != "messages":
                    continue
                msg, _ = chunk["data"]
                if isinstance(msg, AIMessage):
                    if msg.content:
                        results.append(sse_event("text", {"content": msg.content}))
                elif isinstance(msg, ToolMessage):
                    results.append(sse_event("tool_result", {
                        "tool_call_id": msg.tool_call_id,
                        "name": msg.name,
                        "label": get_tool_label(msg.name),
                        "status": msg.status,
                        "content": msg.content,
                    }))
            elif source == "sub":
                event = data
                if event is None:
                    sub_done = True
                    continue
                if event["type"] == "tool_call":
                    results.append(sse_event("subagent_tool_call", {
                        "parent_tool_call_id": "task_tc",
                        "id": event["id"],
                        "name": event["name"],
                        "args": event["args"],
                        "label": get_tool_label(event["name"]),
                    }))
                elif event["type"] == "tool_result":
                    results.append(sse_event("subagent_tool_result", {
                        "parent_tool_call_id": "task_tc",
                        "tool_call_id": event["tool_call_id"],
                        "name": event["name"],
                        "label": get_tool_label(event["name"]),
                        "status": event["status"],
                        "content": event["content"],
                    }))
    finally:
        if not main_task.done():
            main_task.cancel()
        if not sub_task.done():
            sub_task.cancel()
        if not task_coro.done():
            task_coro.cancel()

    results.append(sse_event("done", {}))
    return results


class TestDualSourceDoneWithRealTool:
    """使用真正的 task 工具验证 done 事件必达。"""

    @pytest.mark.asyncio
    async def test_done_emitted_no_subagent_output(self):
        """子 Agent 无输出时，done 正常发出。"""
        results = await _run_dual_source_with_real_task_tool(
            main_chunks=[],
            sub_agent_chunks=[],
        )
        events = [_parse_sse(r)[0] for r in results]
        assert events == ["done"]

    @pytest.mark.asyncio
    async def test_done_emitted_with_subagent_file_events(self):
        """子 Agent 有 write_file 事件时，done 在最后发出。"""
        sub_chunks = [
            _make_chunk(AIMessage(
                content="",
                tool_calls=[{"id": "wf1", "name": "write_file", "args": {"file_path": "/workspace/test.csv", "content": "data"}}],
            )),
            _make_chunk(ToolMessage(content="ok", tool_call_id="wf1", name="write_file", status="success")),
            _make_chunk(AIMessage(content="文件已写入")),
        ]
        results = await _run_dual_source_with_real_task_tool(
            main_chunks=[],
            sub_agent_chunks=sub_chunks,
        )

        events = [_parse_sse(r)[0] for r in results]
        assert events[-1] == "done"
        # 验证子 Agent 事件存在
        assert "subagent_tool_call" in events
        assert "subagent_tool_result" in events

    @pytest.mark.asyncio
    async def test_generator_does_not_hang(self):
        """generator 在 5 秒内必须完成——sentinel 缺失会导致超时。"""
        results = await asyncio.wait_for(
            _run_dual_source_with_real_task_tool(
                main_chunks=[_make_chunk(ToolMessage(content="done", tool_call_id="tc1", name="task", status="success"))],
                sub_agent_chunks=[_make_chunk(AIMessage(content="完成"))],
            ),
            timeout=5.0,
        )
        events = [_parse_sse(r)[0] for r in results]
        assert "done" in events


class TestDualSourceSubEventFormat:
    """验证子 Agent 事件的 SSE 格式正确。"""

    @pytest.mark.asyncio
    async def test_subagent_write_file_events(self):
        """write_file 的 tool_call 和 tool_result 格式正确。"""
        sub_chunks = [
            _make_chunk(AIMessage(
                content="",
                tool_calls=[{"id": "wf1", "name": "write_file", "args": {"file_path": "/workspace/report.csv", "content": "data"}}],
            )),
            _make_chunk(ToolMessage(content="写入成功", tool_call_id="wf1", name="write_file", status="success")),
            _make_chunk(AIMessage(content="完成")),
        ]
        results = await _run_dual_source_with_real_task_tool(
            main_chunks=[],
            sub_agent_chunks=sub_chunks,
        )

        # 提取子 Agent 事件
        sub_tc = [r for r in results if r.startswith("event: subagent_tool_call")]
        sub_tr = [r for r in results if r.startswith("event: subagent_tool_result")]

        assert len(sub_tc) == 1
        assert len(sub_tr) == 1

        _, tc_data = _parse_sse(sub_tc[0])
        assert tc_data["parent_tool_call_id"] == "task_tc"
        assert tc_data["id"] == "wf1"
        assert tc_data["name"] == "write_file"
        assert tc_data["args"]["file_path"] == "/workspace/report.csv"
        assert tc_data["label"] == "写入文件"

        _, tr_data = _parse_sse(sub_tr[0])
        assert tr_data["parent_tool_call_id"] == "task_tc"
        assert tr_data["tool_call_id"] == "wf1"
        assert tr_data["status"] == "success"
        assert tr_data["content"] == "写入成功"

    @pytest.mark.asyncio
    async def test_subagent_non_file_events_also_pushed(self):
        """非 write_file 工具（如 execute）也推送到前端。"""
        sub_chunks = [
            _make_chunk(AIMessage(
                content="",
                tool_calls=[{"id": "ex1", "name": "execute", "args": {"command": "ls"}}],
            )),
            _make_chunk(ToolMessage(content="file1.csv", tool_call_id="ex1", name="execute", status="success")),
            _make_chunk(AIMessage(content="完成")),
        ]
        results = await _run_dual_source_with_real_task_tool(
            main_chunks=[],
            sub_agent_chunks=sub_chunks,
        )

        sub_tc = [r for r in results if r.startswith("event: subagent_tool_call")]
        sub_tr = [r for r in results if r.startswith("event: subagent_tool_result")]
        assert len(sub_tc) == 1
        assert len(sub_tr) == 1

        _, tc_data = _parse_sse(sub_tc[0])
        assert tc_data["name"] == "execute"
        assert tc_data["label"] == "执行命令"
