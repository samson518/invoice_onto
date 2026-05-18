"""测试 _build_streaming_task_tool 的核心行为：

1. 子 Agent 事件通过 event_queue 实时推送
2. 执行结束后发送 None sentinel
3. write_file/edit_file 的 tool_call 和 tool_result 收集到 file_events_summary
4. 返回的 ToolMessage 包含 subagent_file_events
"""

import asyncio

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain.tools import ToolRuntime
from langgraph.types import Command

from agent.agent import _build_streaming_task_tool


def _make_sub_agent(chunks):
    """构造 mock 子 Agent，astream 返回给定的 chunks 列表。"""

    class MockSubAgent:
        async def astream(self, state, *, stream_mode=None, version=None):
            for c in chunks:
                yield c

    return MockSubAgent()


def _make_runtime(tool_call_id="tc-001", state=None):
    """构造 mock ToolRuntime。"""
    if state is None:
        state = {"messages": [HumanMessage(content="test")]}
    runtime = ToolRuntime(
        tool_call_id=tool_call_id,
        state=state,
        config={},
        context=None,
        store=None,
        stream_writer=None,
        execution_info=None,
        server_info=None,
    )
    return runtime


async def _invoke_task_tool(tool, description, subagent_type="general-purpose", runtime=None):
    """调用 task 工具的 coroutine。"""
    if runtime is None:
        runtime = _make_runtime()
    return await tool.coroutine(description, subagent_type, runtime)


class TestStreamingTaskToolSentinel:
    """验证 sentinel 机制。"""

    @pytest.mark.asyncio
    async def test_sentinel_sent_after_completion(self):
        """子 Agent 执行结束后，event_queue 收到 None sentinel。"""
        queue = asyncio.Queue()
        sub_agent = _make_sub_agent([])
        tool = _build_streaming_task_tool(sub_agent, queue)

        await _invoke_task_tool(tool, "空任务")

        # queue 中应该只有一个 None sentinel
        assert queue.qsize() == 1
        assert await queue.get() is None

    @pytest.mark.asyncio
    async def test_sentinel_sent_after_events(self):
        """子 Agent 有事件输出时，sentinel 在最后。"""
        chunks = [
            {"type": "messages", "data": (AIMessage(content="结果文本"), {})},
        ]
        queue = asyncio.Queue()
        sub_agent = _make_sub_agent(chunks)
        tool = _build_streaming_task_tool(sub_agent, queue)

        await _invoke_task_tool(tool, "有输出的任务")

        # 收集所有 queue 事件
        events = []
        while not queue.empty():
            ev = queue.get_nowait()
            events.append(ev)

        # 最后一个必须是 None sentinel
        assert events[-1] is None
        # 至少有一个 content 事件之前，sentinel 在最后
        assert len(events) >= 1


class TestStreamingTaskToolEventPush:
    """验证子 Agent 事件实时推送到 Queue。"""

    @pytest.mark.asyncio
    async def test_tool_call_pushed_to_queue(self):
        """子 Agent 的 tool_call 事件实时放入 queue。"""
        chunks = [
            {"type": "messages", "data": (AIMessage(
                content="",
                tool_calls=[{"id": "sub_tc_1", "name": "write_file", "args": {"file_path": "/workspace/test.csv", "content": "data"}}],
            ), {})},
            {"type": "messages", "data": (ToolMessage(
                content="写入成功",
                tool_call_id="sub_tc_1",
                name="write_file",
                status="success",
            ), {})},
        ]
        queue = asyncio.Queue()
        sub_agent = _make_sub_agent(chunks)
        tool = _build_streaming_task_tool(sub_agent, queue)

        await _invoke_task_tool(tool, "写文件")

        events = []
        while not queue.empty():
            ev = queue.get_nowait()
            events.append(ev)

        # 去掉最后的 sentinel
        assert events[-1] is None
        data_events = events[:-1]

        # 应该有 tool_call + tool_result
        assert len(data_events) == 2
        assert data_events[0]["type"] == "tool_call"
        assert data_events[0]["name"] == "write_file"
        assert data_events[0]["id"] == "sub_tc_1"
        assert data_events[1]["type"] == "tool_result"
        assert data_events[1]["name"] == "write_file"

    @pytest.mark.asyncio
    async def test_non_file_tool_events_also_pushed(self):
        """非 write_file/edit_file 的工具事件也推送到 queue。"""
        chunks = [
            {"type": "messages", "data": (AIMessage(
                content="",
                tool_calls=[{"id": "sub_tc_2", "name": "execute", "args": {"command": "ls"}}],
            ), {})},
            {"type": "messages", "data": (ToolMessage(
                content="file1.csv\nfile2.csv",
                tool_call_id="sub_tc_2",
                name="execute",
                status="success",
            ), {})},
        ]
        queue = asyncio.Queue()
        sub_agent = _make_sub_agent(chunks)
        tool = _build_streaming_task_tool(sub_agent, queue)

        await _invoke_task_tool(tool, "列文件")

        events = []
        while not queue.empty():
            ev = queue.get_nowait()
            events.append(ev)

        assert events[-1] is None
        data_events = events[:-1]
        assert len(data_events) == 2
        assert data_events[0]["name"] == "execute"
        assert data_events[1]["name"] == "execute"

    @pytest.mark.asyncio
    async def test_non_messages_chunks_ignored(self):
        """非 messages 类型的 chunk 不产生 queue 事件。"""
        chunks = [
            {"type": "updates", "data": {"some": "update"}},
            {"type": "messages", "data": (AIMessage(content="结果"), {})},
        ]
        queue = asyncio.Queue()
        sub_agent = _make_sub_agent(chunks)
        tool = _build_streaming_task_tool(sub_agent, queue)

        await _invoke_task_tool(tool, "混合任务")

        events = []
        while not queue.empty():
            ev = queue.get_nowait()
            events.append(ev)

        # 只有 sentinel，没有其他事件（AIMessage content 不产生 queue 事件）
        assert len(events) == 1
        assert events[0] is None


class TestStreamingTaskToolFileSummary:
    """验证 file_events_summary 收集和 ToolMessage 传递。"""

    @pytest.mark.asyncio
    async def test_file_events_summary_in_tool_message(self):
        """write_file/edit_file 事件收集到 file_events_summary 并通过 additional_kwargs 传递。"""
        chunks = [
            {"type": "messages", "data": (AIMessage(
                content="",
                tool_calls=[
                    {"id": "wf1", "name": "write_file", "args": {"file_path": "/workspace/a.csv", "content": "data"}},
                    {"id": "ef1", "name": "edit_file", "args": {"file_path": "/workspace/b.csv", "old_string": "x", "new_string": "y"}},
                ],
            ), {})},
            {"type": "messages", "data": (ToolMessage(content="ok", tool_call_id="wf1", name="write_file", status="success"), {})},
            {"type": "messages", "data": (ToolMessage(content="ok", tool_call_id="ef1", name="edit_file", status="success"), {})},
            {"type": "messages", "data": (AIMessage(content="完成"), {})},
        ]
        queue = asyncio.Queue()
        sub_agent = _make_sub_agent(chunks)
        tool = _build_streaming_task_tool(sub_agent, queue)

        result = await _invoke_task_tool(tool, "写文件任务")

        assert isinstance(result, Command)
        tool_msg = result.update["messages"][0]
        assert isinstance(tool_msg, ToolMessage)

        summary = tool_msg.additional_kwargs.get("subagent_file_events", [])
        # 2 个 tool_call + 2 个 tool_result = 4
        assert len(summary) == 4
        tool_call_names = [e["name"] for e in summary if e["type"] == "tool_call"]
        assert tool_call_names == ["write_file", "edit_file"]
        tool_result_names = [e["name"] for e in summary if e["type"] == "tool_result"]
        assert tool_result_names == ["write_file", "edit_file"]

    @pytest.mark.asyncio
    async def test_non_file_tools_not_in_summary(self):
        """非 write_file/edit_file 的工具事件不在 file_events_summary 中。"""
        chunks = [
            {"type": "messages", "data": (AIMessage(
                content="",
                tool_calls=[{"id": "ex1", "name": "execute", "args": {"command": "ls"}}],
            ), {})},
            {"type": "messages", "data": (ToolMessage(content="files", tool_call_id="ex1", name="execute", status="success"), {})},
            {"type": "messages", "data": (AIMessage(content="完成"), {})},
        ]
        queue = asyncio.Queue()
        sub_agent = _make_sub_agent(chunks)
        tool = _build_streaming_task_tool(sub_agent, queue)

        result = await _invoke_task_tool(tool, "执行命令")

        tool_msg = result.update["messages"][0]
        summary = tool_msg.additional_kwargs.get("subagent_file_events", [])
        assert len(summary) == 0

    @pytest.mark.asyncio
    async def test_final_text_in_tool_message(self):
        """子 Agent 的文本输出正确拼接到 ToolMessage content。"""
        chunks = [
            {"type": "messages", "data": (AIMessage(content="第一步 "), {})},
            {"type": "messages", "data": (AIMessage(content="第二步 "), {})},
            {"type": "messages", "data": (AIMessage(content="完成 "), {})},
        ]
        queue = asyncio.Queue()
        sub_agent = _make_sub_agent(chunks)
        tool = _build_streaming_task_tool(sub_agent, queue)

        result = await _invoke_task_tool(tool, "多步任务")

        tool_msg = result.update["messages"][0]
        assert tool_msg.content == "第一步 第二步 完成"

    @pytest.mark.asyncio
    async def test_no_tool_call_id_raises(self):
        """runtime 没有 tool_call_id 时抛出 ValueError。"""
        queue = asyncio.Queue()
        sub_agent = _make_sub_agent([])
        tool = _build_streaming_task_tool(sub_agent, queue)

        runtime = _make_runtime(tool_call_id="")
        with pytest.raises(ValueError, match="Tool call ID is required"):
            await tool.coroutine("任务", "general-purpose", runtime)
