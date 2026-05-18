"""测试 get_session_messages API 的消息恢复逻辑。

验证从 checkpoint 恢复的消息能正确提取 thinking、tool_calls、ToolMessage，
并构建前端可用的 events 有序数组。
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage


def _make_checkpoint_tuple(messages, ts="2025-01-01T00:00:00Z"):
    """构造一个模拟的 checkpoint tuple 对象。

    Args:
        messages: LangChain 消息对象列表。
        ts: 模拟的时间戳。

    Returns:
        包含模拟 checkpoint 数据的 MagicMock 对象。
    """
    result = MagicMock()
    result.checkpoint = {
        "channel_values": {"messages": messages},
        "ts": ts,
    }
    return result


def _make_checkpointer(checkpoint_tuple):
    """构造一个模拟的 checkpointer，其 aget_tuple 返回指定结果。

    Args:
        checkpoint_tuple: aget_tuple 应该返回的对象（或 None）。

    Returns:
        配置好 aget_tuple 的 AsyncMock。
    """
    checkpointer = AsyncMock()
    checkpointer.aget_tuple = AsyncMock(return_value=checkpoint_tuple)
    return checkpointer


# ---- 辅助：通过 monkey-patch 调用 get_session_messages ----


async def _call_get_session_messages(messages, ts="2025-01-01T00:00:00Z"):
    """直接调用 get_session_messages 内部逻辑（绕过 FastAPI 依赖注入）。

    使用 mock 替换模块级别的 checkpointer 和 session_repo，
    返回 API 的响应结果。
    """
    import agent.agent as agent_mod

    checkpoint_tuple = _make_checkpoint_tuple(messages, ts)
    mock_checkpointer = _make_checkpointer(checkpoint_tuple)

    # mock session_repo.get 返回一个非 None 值表示会话存在
    mock_session_repo = AsyncMock()
    mock_session_repo.get = AsyncMock(return_value={"id": "test-session"})

    # 临时替换模块级变量
    orig_checkpointer = agent_mod.checkpointer
    orig_session_repo = agent_mod.session_repo

    agent_mod.checkpointer = mock_checkpointer
    agent_mod.session_repo = mock_session_repo

    try:
        from agent.agent import get_session_messages

        result = await get_session_messages(session_id="test-session")
    finally:
        agent_mod.checkpointer = orig_checkpointer
        agent_mod.session_repo = orig_session_repo

    return result


# ---- 测试用例 ----


@pytest.mark.asyncio
async def test_recovery_basic_messages():
    """测试 HumanMessage + AIMessage 基本恢复，content 正确。"""
    messages = [
        HumanMessage(content="你好"),
        AIMessage(content="你好！有什么可以帮助你的吗？"),
    ]

    result = await _call_get_session_messages(messages)

    assert len(result) == 2
    assert result[0]["role"] == "user"
    assert result[0]["content"] == "你好"
    assert result[1]["role"] == "assistant"
    assert result[1]["content"] == "你好！有什么可以帮助你的吗？"


@pytest.mark.asyncio
async def test_recovery_with_thinking():
    """测试 AIMessage 含 reasoning_content 时，events 包含 thinking 事件。"""
    messages = [
        HumanMessage(content="分析一下"),
        AIMessage(
            content="",
            additional_kwargs={"reasoning_content": "我在分析这个问题..."},
        ),
    ]

    result = await _call_get_session_messages(messages)

    assert len(result) == 2
    assistant_msg = result[1]
    assert assistant_msg["role"] == "assistant"
    assert "events" in assistant_msg

    thinking_events = [e for e in assistant_msg["events"] if e["type"] == "thinking"]
    assert len(thinking_events) == 1
    assert thinking_events[0]["content"] == "我在分析这个问题..."


@pytest.mark.asyncio
async def test_recovery_with_tool_calls():
    """测试 AIMessage 含 tool_calls 时，events 包含 tool_call 事件及中文标签。"""
    messages = [
        HumanMessage(content="读取文件"),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "id": "c1",
                    "name": "read_file",
                    "args": {"file_path": "/tmp/a.txt"},
                }
            ],
        ),
    ]

    result = await _call_get_session_messages(messages)

    assert len(result) == 2
    assistant_msg = result[1]
    assert "events" in assistant_msg

    tool_call_events = [
        e for e in assistant_msg["events"] if e["type"] == "tool_call"
    ]
    assert len(tool_call_events) == 1
    tc_data = tool_call_events[0]["data"]
    assert tc_data["id"] == "c1"
    assert tc_data["name"] == "read_file"
    assert tc_data["args"] == {"file_path": "/tmp/a.txt"}
    assert tc_data["label"] == "读取文件"


@pytest.mark.asyncio
async def test_recovery_with_tool_result():
    """测试 ToolMessage 归属到前一个 assistant 消息的 events 中。"""
    messages = [
        HumanMessage(content="读取文件"),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "id": "c1",
                    "name": "read_file",
                    "args": {"file_path": "/tmp/a.txt"},
                }
            ],
        ),
        ToolMessage(
            content="文件内容",
            tool_call_id="c1",
            name="read_file",
            status="success",
        ),
    ]

    result = await _call_get_session_messages(messages)

    # ToolMessage 不产生独立消息，只有 2 条结果
    assert len(result) == 2
    assistant_msg = result[1]
    assert "events" in assistant_msg

    # 检查 tool_call 和 tool_result 都在 events 中
    tool_call_events = [
        e for e in assistant_msg["events"] if e["type"] == "tool_call"
    ]
    tool_result_events = [
        e for e in assistant_msg["events"] if e["type"] == "tool_result"
    ]
    assert len(tool_call_events) == 1
    assert len(tool_result_events) == 1

    tr_data = tool_result_events[0]["data"]
    assert tr_data["toolCallId"] == "c1"
    assert tr_data["name"] == "read_file"
    assert tr_data["label"] == "读取文件"
    assert tr_data["status"] == "success"
    assert tr_data["content"] == "文件内容"


@pytest.mark.asyncio
async def test_recovery_no_events_when_empty():
    """测试 AIMessage 无 tool_calls 也无 reasoning_content 时，不包含 events 字段。"""
    messages = [
        HumanMessage(content="你好"),
        AIMessage(content="你好！"),
    ]

    result = await _call_get_session_messages(messages)

    assert len(result) == 2
    assistant_msg = result[1]
    assert "events" not in assistant_msg


@pytest.mark.asyncio
async def test_recovery_old_checkpoint_compatible():
    """测试旧 checkpoint 只有基本消息时，content 正确且无 events 字段（向后兼容）。"""
    messages = [
        HumanMessage(content="请分析交易记录"),
        AIMessage(content="我已分析了交易记录，未发现异常。"),
        HumanMessage(content="谢谢"),
        AIMessage(content="不客气！"),
    ]

    result = await _call_get_session_messages(messages)

    assert len(result) == 4
    assert result[0]["role"] == "user"
    assert result[0]["content"] == "请分析交易记录"
    assert result[1]["role"] == "assistant"
    assert result[1]["content"] == "我已分析了交易记录，未发现异常。"
    assert result[2]["role"] == "user"
    assert result[2]["content"] == "谢谢"
    assert result[3]["role"] == "assistant"
    assert result[3]["content"] == "不客气！"

    # 所有消息都不应包含 events 字段
    for msg in result:
        assert "events" not in msg


@pytest.mark.asyncio
async def test_recovery_with_subagent_file_events():
    """测试 task ToolMessage 的 additional_kwargs.subagent_file_events 被正确恢复。

    场景：主 Agent 调用 task 工具 → 子 Agent 执行 write_file → 结果保存在
    ToolMessage.additional_kwargs.subagent_file_events 中。

    恢复时，subagent_file_events 应被展开为 subagent_tool_call 和
    subagent_tool_result 事件，追加到 assistant 消息的 events 数组中。
    """
    messages = [
        HumanMessage(content="分析并生成报告"),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "id": "task_call_1",
                    "name": "task",
                    "args": {"description": "分析数据并生成CSV报告"},
                }
            ],
        ),
        ToolMessage(
            content="报告已生成",
            tool_call_id="task_call_1",
            name="task",
            additional_kwargs={
                "subagent_file_events": [
                    {
                        "type": "tool_call",
                        "id": "sub_write_1",
                        "name": "write_file",
                        "args": {"file_path": "/tmp/report.csv"},
                    },
                    {
                        "type": "tool_result",
                        "tool_call_id": "sub_write_1",
                        "name": "write_file",
                        "status": "success",
                        "content": "文件已写入 /tmp/report.csv",
                    },
                ]
            },
        ),
        AIMessage(content="分析完成，报告已生成到 /tmp/report.csv"),
    ]

    result = await _call_get_session_messages(messages)

    # 3 条结果：user, assistant(tool_call + tool_result + subagent events), assistant(text)
    assert len(result) == 3

    # 第二条消息（assistant）应包含 subagent 事件
    assistant_with_events = result[1]
    assert "events" in assistant_with_events

    events = assistant_with_events["events"]

    # 主 tool_call（task）
    task_call_events = [e for e in events if e["type"] == "tool_call" and e["data"]["name"] == "task"]
    assert len(task_call_events) == 1

    # 主 tool_result（task）
    task_result_events = [e for e in events if e["type"] == "tool_result" and e["data"]["name"] == "task"]
    assert len(task_result_events) == 1

    # subagent_tool_call（write_file）
    sub_tc_events = [e for e in events if e["type"] == "subagent_tool_call"]
    assert len(sub_tc_events) == 1
    assert sub_tc_events[0]["data"]["parentToolCallId"] == "task_call_1"
    assert sub_tc_events[0]["data"]["id"] == "sub_write_1"
    assert sub_tc_events[0]["data"]["name"] == "write_file"
    assert sub_tc_events[0]["data"]["label"] == "写入文件"

    # subagent_tool_result（write_file）
    sub_tr_events = [e for e in events if e["type"] == "subagent_tool_result"]
    assert len(sub_tr_events) == 1
    assert sub_tr_events[0]["data"]["parentToolCallId"] == "task_call_1"
    assert sub_tr_events[0]["data"]["toolCallId"] == "sub_write_1"
    assert sub_tr_events[0]["data"]["name"] == "write_file"
    assert sub_tr_events[0]["data"]["status"] == "success"


@pytest.mark.asyncio
async def test_recovery_task_without_name_no_subagent_events():
    """测试 ToolMessage 缺少 name='task' 时，subagent 事件不会被恢复（回归保护）。

    这是一个反向测试：确保如果 ToolMessage.name 不是 'task'，
    subagent_file_events 不会被展开。
    """
    messages = [
        HumanMessage(content="分析"),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "id": "task_call_2",
                    "name": "task",
                    "args": {"description": "子任务"},
                }
            ],
        ),
        ToolMessage(
            content="子任务完成",
            tool_call_id="task_call_2",
            # name 缺失 — 模拟 _streaming_task_tool 未设置 name 的 bug
            additional_kwargs={
                "subagent_file_events": [
                    {
                        "type": "tool_call",
                        "id": "sub_2",
                        "name": "write_file",
                        "args": {"file_path": "/tmp/out.txt"},
                    },
                ]
            },
        ),
    ]

    result = await _call_get_session_messages(messages)

    assistant_msg = result[1]
    if "events" in assistant_msg:
        # 不应包含 subagent 事件
        sub_events = [
            e
            for e in assistant_msg["events"]
            if e["type"] in ("subagent_tool_call", "subagent_tool_result")
        ]
        assert len(sub_events) == 0, (
            "ToolMessage.name 不是 'task' 时不应恢复 subagent 事件"
        )


# ---- _streaming_task_tool 返回值测试 ----


@pytest.mark.asyncio
async def test_streaming_task_tool_returns_tool_message_with_name():
    """验证 _streaming_task_tool 返回的 Command 中 ToolMessage 必须包含 name='task'。

    如果 ToolMessage 缺少 name，恢复 API 中 m.name == 'task' 条件不满足，
    subagent_file_events 不会被恢复，导致前端 SubAgentBlock 内部 ToolCallBlock
    一直显示 loading 状态。
    """
    from langgraph.types import Command

    # mock 子 Agent：只输出一条文本消息，不触发工具调用
    sub_agent = MagicMock()

    async def _mock_astream(*args, **kwargs):
        yield {
            "type": "messages",
            "data": (AIMessage(content="分析完成"), {}),
        }

    sub_agent.astream = _mock_astream

    event_queue: asyncio.Queue = asyncio.Queue()

    from agent.agent import _build_streaming_task_tool

    task_tool = _build_streaming_task_tool(sub_agent, event_queue)

    # mock ToolRuntime
    runtime = MagicMock()
    runtime.tool_call_id = "tc_test_1"
    runtime.state = {}

    result = await task_tool.coroutine(
        description="测试子任务",
        subagent_type="general-purpose",
        runtime=runtime,
    )

    assert isinstance(result, Command)
    tool_msg = result.update["messages"][0]
    assert isinstance(tool_msg, ToolMessage)
    assert tool_msg.name == "task", (
        f"ToolMessage.name 应为 'task'，实际为 {tool_msg.name!r}。"
        "恢复 API 依赖 m.name == 'task' 来展开 subagent_file_events。"
    )


@pytest.mark.asyncio
async def test_streaming_task_tool_preserves_file_events():
    """验证 _streaming_task_tool 将 write_file/edit_file 事件保存到 additional_kwargs。"""
    from langgraph.types import Command

    sub_agent = MagicMock()

    async def _mock_astream(*args, **kwargs):
        # 子 Agent 调用 write_file
        yield {
            "type": "messages",
            "data": (
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "id": "sub_write_1",
                            "name": "write_file",
                            "args": {"file_path": "/tmp/report.csv"},
                        }
                    ],
                ),
                {},
            ),
        }
        yield {
            "type": "messages",
            "data": (
                ToolMessage(
                    content="文件已写入",
                    tool_call_id="sub_write_1",
                    name="write_file",
                    status="success",
                ),
                {},
            ),
        }
        yield {
            "type": "messages",
            "data": (AIMessage(content="报告已生成"), {}),
        }

    sub_agent.astream = _mock_astream

    event_queue: asyncio.Queue = asyncio.Queue()
    from agent.agent import _build_streaming_task_tool

    task_tool = _build_streaming_task_tool(sub_agent, event_queue)

    runtime = MagicMock()
    runtime.tool_call_id = "tc_test_2"
    runtime.state = {}

    result = await task_tool.coroutine(
        description="生成报告",
        subagent_type="general-purpose",
        runtime=runtime,
    )

    tool_msg = result.update["messages"][0]
    file_events = tool_msg.additional_kwargs.get("subagent_file_events", [])

    # write_file 的 tool_call 和 tool_result 都应被保存
    tc_events = [e for e in file_events if e["type"] == "tool_call"]
    tr_events = [e for e in file_events if e["type"] == "tool_result"]
    assert len(tc_events) == 1
    assert tc_events[0]["name"] == "write_file"
    assert tc_events[0]["args"]["file_path"] == "/tmp/report.csv"
    assert len(tr_events) == 1
    assert tr_events[0]["tool_call_id"] == "sub_write_1"


@pytest.mark.asyncio
async def test_streaming_task_tool_pushes_thinking_text_and_skill():
    """验证 _streaming_task_tool 推送 thinking、text、skill_used 事件到 event_queue。

    子 Agent 应和主 Agent 有相同的展示（除不能再启动子 Agent）。
    """
    sub_agent = MagicMock()

    async def _mock_astream(*args, **kwargs):
        # thinking
        yield {
            "type": "messages",
            "data": (
                AIMessage(
                    content="",
                    additional_kwargs={"reasoning_content": "让我分析数据..."},
                ),
                {},
            ),
        }
        # 读取 skill 文件
        yield {
            "type": "messages",
            "data": (
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "id": "sub_skill_1",
                            "name": "read_file",
                            "args": {"file_path": "/skills/hello-skill/SKILL.md"},
                        }
                    ],
                ),
                {},
            ),
        }
        # skill 文件内容
        yield {
            "type": "messages",
            "data": (
                ToolMessage(
                    content="Skill 内容",
                    tool_call_id="sub_skill_1",
                    name="read_file",
                    status="success",
                ),
                {},
            ),
        }
        # text
        yield {
            "type": "messages",
            "data": (AIMessage(content="分析完成"), {}),
        }

    sub_agent.astream = _mock_astream

    event_queue: asyncio.Queue = asyncio.Queue()
    from agent.agent import _build_streaming_task_tool

    task_tool = _build_streaming_task_tool(sub_agent, event_queue)

    runtime = MagicMock()
    runtime.tool_call_id = "tc_test_3"
    runtime.state = {}

    # 后台消费 event_queue
    collected_events = []

    async def _drain_queue():
        while True:
            ev = await event_queue.get()
            if ev is None:
                break
            collected_events.append(ev)

    drain_task = asyncio.create_task(_drain_queue())
    await task_tool.coroutine(
        description="分析任务",
        subagent_type="general-purpose",
        runtime=runtime,
    )
    await drain_task

    # 验证 event_queue 中收到了 thinking 事件
    thinking_events = [e for e in collected_events if e.get("type") == "thinking"]
    assert len(thinking_events) == 1
    assert thinking_events[0]["content"] == "让我分析数据..."

    # 验证 text 事件被推送
    text_events = [e for e in collected_events if e.get("type") == "text"]
    assert len(text_events) == 1
    assert text_events[0]["content"] == "分析完成"

    # 验证 /skills/ 目录的 read_file tool_call 被过滤（只发 skill_used）
    skill_events = [e for e in collected_events if e.get("type") == "skill_used"]
    assert len(skill_events) == 1
    assert skill_events[0]["name"] == "hello-skill"

    # 验证 read_file 的 tool_call 没有作为普通 tool_call 被推送
    read_file_tcs = [
        e for e in collected_events
        if e.get("type") == "tool_call" and e.get("name") == "read_file"
    ]
    assert len(read_file_tcs) == 0, "/skills/ 目录下的 read_file 不应作为 tool_call 推送"

    # 验证 read_file 的 tool_result 被过滤
    read_file_trs = [
        e for e in collected_events
        if e.get("type") == "tool_result" and e.get("name") == "read_file"
    ]
    assert len(read_file_trs) == 0, "/skills/ 目录下的 read_file tool_result 不应推送"
