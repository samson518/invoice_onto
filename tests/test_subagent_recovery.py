"""测试 get_session_messages 还原子 Agent 文件事件。

验证 task ToolMessage 的 additional_kwargs.subagent_file_events
能正确还原为 subagent_tool_call / subagent_tool_result 事件，
并包含正确的 parentToolCallId 关联。
"""

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from tests.test_message_recovery import _call_get_session_messages


@pytest.mark.asyncio
async def test_recovery_subagent_file_events():
    """task ToolMessage 含 subagent_file_events 时，还原为 subagent_tool_call + subagent_tool_result 事件。"""
    messages = [
        HumanMessage(content="生成报告"),
        AIMessage(
            content="",
            tool_calls=[{"id": "task_tc_1", "name": "task", "args": {"description": "生成CSV报告"}}],
        ),
        ToolMessage(
            content="报告已生成",
            tool_call_id="task_tc_1",
            name="task",
            status="success",
            additional_kwargs={
                "subagent_file_events": [
                    {
                        "type": "tool_call",
                        "id": "sub_wf_1",
                        "name": "write_file",
                        "args": {"file_path": "/workspace/report.csv", "content": "姓名,金额\n张三,10000"},
                    },
                    {
                        "type": "tool_result",
                        "tool_call_id": "sub_wf_1",
                        "name": "write_file",
                        "status": "success",
                        "content": "写入成功",
                    },
                ]
            },
        ),
    ]

    result = await _call_get_session_messages(messages)
    assert len(result) == 2  # user + assistant

    assistant_msg = result[1]
    events = assistant_msg.get("events", [])

    # 应有：tool_call(task) + tool_result(task) + subagent_tool_call + subagent_tool_result
    types = [e["type"] for e in events]
    assert "tool_call" in types
    assert "tool_result" in types
    assert "subagent_tool_call" in types
    assert "subagent_tool_result" in types

    # 验证 subagent 事件的 parentToolCallId
    sub_tc = [e for e in events if e["type"] == "subagent_tool_call"][0]
    assert sub_tc["data"]["parentToolCallId"] == "task_tc_1"
    assert sub_tc["data"]["id"] == "sub_wf_1"
    assert sub_tc["data"]["name"] == "write_file"
    assert sub_tc["data"]["args"]["file_path"] == "/workspace/report.csv"

    sub_tr = [e for e in events if e["type"] == "subagent_tool_result"][0]
    assert sub_tr["data"]["parentToolCallId"] == "task_tc_1"
    assert sub_tr["data"]["toolCallId"] == "sub_wf_1"
    assert sub_tr["data"]["name"] == "write_file"
    assert sub_tr["data"]["status"] == "success"


@pytest.mark.asyncio
async def test_recovery_no_subagent_events_when_empty():
    """task ToolMessage 没有 subagent_file_events 时，不产生 subagent 事件。"""
    messages = [
        HumanMessage(content="查询"),
        AIMessage(
            content="",
            tool_calls=[{"id": "task_tc_2", "name": "task", "args": {"description": "查询数据"}}],
        ),
        ToolMessage(
            content="查询完成",
            tool_call_id="task_tc_2",
            name="task",
            status="success",
        ),
    ]

    result = await _call_get_session_messages(messages)
    assistant_msg = result[1]
    events = assistant_msg.get("events", [])

    # 只有 tool_call + tool_result，没有 subagent 事件
    types = [e["type"] for e in events]
    assert "subagent_tool_call" not in types
    assert "subagent_tool_result" not in types


@pytest.mark.asyncio
async def test_recovery_multiple_file_events():
    """多个文件事件（write_file + edit_file）都能正确还原。"""
    messages = [
        HumanMessage(content="处理数据"),
        AIMessage(
            content="",
            tool_calls=[{"id": "task_tc_3", "name": "task", "args": {"description": "处理"}}],
        ),
        ToolMessage(
            content="处理完成",
            tool_call_id="task_tc_3",
            name="task",
            status="success",
            additional_kwargs={
                "subagent_file_events": [
                    {
                        "type": "tool_call",
                        "id": "wf_1",
                        "name": "write_file",
                        "args": {"file_path": "/workspace/output.csv", "content": "data"},
                    },
                    {
                        "type": "tool_result",
                        "tool_call_id": "wf_1",
                        "name": "write_file",
                        "status": "success",
                        "content": "ok",
                    },
                    {
                        "type": "tool_call",
                        "id": "ef_1",
                        "name": "edit_file",
                        "args": {"file_path": "/workspace/output.csv", "old_string": "data", "new_string": "DATA"},
                    },
                    {
                        "type": "tool_result",
                        "tool_call_id": "ef_1",
                        "name": "edit_file",
                        "status": "success",
                        "content": "ok",
                    },
                ]
            },
        ),
    ]

    result = await _call_get_session_messages(messages)
    events = result[1].get("events", [])

    sub_tcs = [e for e in events if e["type"] == "subagent_tool_call"]
    sub_trs = [e for e in events if e["type"] == "subagent_tool_result"]
    assert len(sub_tcs) == 2
    assert len(sub_trs) == 2

    names = [e["data"]["name"] for e in sub_tcs]
    assert "write_file" in names
    assert "edit_file" in names
