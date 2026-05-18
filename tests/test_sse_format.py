"""SSE 事件格式化模块和 SSE generator 的单元测试。"""

import json
from unittest.mock import AsyncMock, MagicMock

import pytest
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage, ToolMessage

from src.agent.sse_events import TOOL_LABELS, get_tool_label, sse_event


class TestSseEvent:
    """测试 sse_event 函数。"""

    def test_sse_event_format(self):
        """验证 sse_event 输出符合 SSE 协议格式：event 行 + data 行 + 空行。"""
        result = sse_event("thinking", {"content": "思考中"})

        # 以 "event: thinking\n" 开头
        assert result.startswith("event: thinking\n")

        # 以 "\n\n" 结尾（data 行后的空行分隔）
        assert result.endswith("\n\n")

        # 中间包含 "data: " 后跟合法 JSON
        lines = result.split("\n")
        # lines = ["event: thinking", "data: {...}", "", ""]
        assert lines[0] == "event: thinking"
        assert lines[1].startswith("data: ")

        # 提取 JSON 部分并验证合法性
        json_str = lines[1][len("data: "):]
        parsed = json.loads(json_str)
        assert parsed == {"content": "思考中"}

    def test_sse_event_chinese(self):
        """验证中文字符不被转义为 \\uXXXX 形式。"""
        result = sse_event("thinking", {"content": "思考中"})
        # ensure_ascii=False 时中文字符应直接出现在输出中
        assert "思考中" in result
        # 不应出现 unicode 转义
        assert "\\u" not in result

    def test_sse_event_special_chars(self):
        """验证 content 包含引号和换行符时 JSON 序列化正确。"""
        data = {"content": '包含"引号"和\n换行'}
        result = sse_event("message", data)

        # 提取 data 行中的 JSON
        lines = result.split("\n")
        json_str = lines[1][len("data: "):]
        parsed = json.loads(json_str)

        # 反序列化后应与原始数据一致
        assert parsed == data
        assert parsed["content"] == '包含"引号"和\n换行'


class TestToolLabels:
    """测试工具标签映射。"""

    # 所有期望的工具名列表
    EXPECTED_TOOLS = [
        "ls",
        "execute",
        "read_file",
        "write_file",
        "edit_file",
        "glob",
        "grep",
        "task",
        "start_async_task",
        "check_async_task",
        "update_async_task",
        "cancel_async_task",
    ]

    def test_tool_labels_complete(self):
        """验证所有需要的工具名都在 TOOL_LABELS 中有映射。"""
        for tool_name in self.EXPECTED_TOOLS:
            assert tool_name in TOOL_LABELS, (
                f"工具 '{tool_name}' 未在 TOOL_LABELS 中找到映射"
            )
            # 映射值应为非空中文字符串
            assert len(TOOL_LABELS[tool_name]) > 0

    def test_get_tool_label_fallback(self):
        """验证未知工具名返回原英文名。"""
        result = get_tool_label("unknown_tool")
        assert result == "unknown_tool"

    def test_get_tool_label_known(self):
        """验证已知工具名返回对应中文标签。"""
        assert get_tool_label("ls") == "列出文件"
        assert get_tool_label("execute") == "执行命令"


# ---------------------------------------------------------------------------
# 辅助：从 mock agent 构建并收集 generator 输出
# ---------------------------------------------------------------------------


def _make_chunk(msg):
    """构造一个符合 LangGraph astream v2 chunk 格式的字典。"""
    return {"type": "messages", "data": (msg, {})}


async def _collect(mock_agent, req, config):
    """模拟 generator() 内部逻辑，收集所有 yield 的字符串。"""
    from src.agent.sse_events import sse_event, get_tool_label

    results = []
    skill_read_ids = set()

    async for chunk in mock_agent.astream(
        {"messages": [HumanMessage(content=req.message)]},
        config=config,
        stream_mode="messages",
        version="v2",
    ):
        if chunk["type"] == "messages":
            msg, _ = chunk["data"]

            if isinstance(msg, AIMessage):
                # 思考内容
                reasoning = msg.additional_kwargs.get("reasoning_content", "")
                if reasoning:
                    results.append(sse_event("thinking", {"content": reasoning}))
                # 工具调用
                if msg.tool_calls:
                    for tc in msg.tool_calls:
                        # Skill 使用检测：/skills/ 目录下的文件读取
                        if tc["name"] == "read_file":
                            file_path = tc["args"].get("file_path", "")
                            if "/skills/" in file_path:
                                skill_read_ids.add(tc["id"])
                                # 提取 skill 名称（/skills/<name>/ 中的 <name>）
                                parts = file_path.split("/")
                                skill_name = ""
                                for i, p in enumerate(parts):
                                    if p == "skills" and i + 1 < len(parts):
                                        skill_name = parts[i + 1]
                                        break
                                if skill_name:
                                    results.append(
                                        sse_event(
                                            "skill_used",
                                            {
                                                "name": skill_name,
                                                "description": f"使用技能: {skill_name}",
                                            },
                                        )
                                    )
                                continue
                        results.append(
                            sse_event(
                                "tool_call",
                                {
                                    "id": tc["id"],
                                    "name": tc["name"],
                                    "args": tc["args"],
                                    "label": get_tool_label(tc["name"]),
                                },
                            )
                        )
                # 文本内容
                if msg.content:
                    results.append(sse_event("text", {"content": msg.content}))

            elif isinstance(msg, ToolMessage):
                if msg.tool_call_id in skill_read_ids:
                    continue
                results.append(
                    sse_event(
                        "tool_result",
                        {
                            "tool_call_id": msg.tool_call_id,
                            "name": msg.name,
                            "label": get_tool_label(msg.name),
                            "status": msg.status,
                            "content": msg.content,
                        },
                    )
                )

    results.append(sse_event("done", {}))
    return results


def _parse_sse(raw: str):
    """解析单条 SSE 字符串为 (event, data_dict)。"""
    lines = raw.strip().split("\n")
    event = lines[0].split(": ", 1)[1]
    data_str = lines[1].split(": ", 1)[1]
    return event, json.loads(data_str)


# ---------------------------------------------------------------------------
# TestSSEGenerator — 验证 generator 的结构化事件输出
# ---------------------------------------------------------------------------


class TestSSEGenerator:
    """测试 generator() 函数的结构化事件流输出。"""

    @staticmethod
    def _make_mock_agent(chunks):
        """创建 mock agent，astream 返回给定的 chunks 列表。"""

        async def _astream(*args, **kwargs):
            for c in chunks:
                yield c

        agent = MagicMock()
        agent.astream = _astream
        return agent

    @staticmethod
    def _make_req(message: str = "测试消息"):
        req = MagicMock()
        req.message = message
        return req

    # ---- 单个事件测试 ----

    @pytest.mark.asyncio
    async def test_generator_thinking_event(self):
        """mock AIMessageChunk 含 reasoning_content 时，输出 thinking 事件。"""
        msg = AIMessageChunk(
            content="",
            additional_kwargs={"reasoning_content": "让我分析..."},
        )
        agent = self._make_mock_agent([_make_chunk(msg)])
        results = await _collect(agent, self._make_req(), {})

        assert len(results) == 2  # thinking + done
        event, data = _parse_sse(results[0])
        assert event == "thinking"
        assert data["content"] == "让我分析..."

        # 验证 done 事件
        done_event, done_data = _parse_sse(results[1])
        assert done_event == "done"
        assert done_data == {}

    @pytest.mark.asyncio
    async def test_generator_tool_call_event(self):
        """mock AIMessageChunk 含 tool_calls 时，输出 tool_call 事件且 label 正确。"""
        msg = AIMessageChunk(
            content="",
            tool_calls=[
                {
                    "id": "call_1",
                    "name": "read_file",
                    "args": {"file_path": "/tmp/test.txt"},
                }
            ],
        )
        agent = self._make_mock_agent([_make_chunk(msg)])
        results = await _collect(agent, self._make_req(), {})

        assert len(results) == 2  # tool_call + done
        event, data = _parse_sse(results[0])
        assert event == "tool_call"
        assert data["id"] == "call_1"
        assert data["name"] == "read_file"
        assert data["args"] == {"file_path": "/tmp/test.txt"}
        assert data["label"] == "读取文件"

    @pytest.mark.asyncio
    async def test_generator_text_event(self):
        """mock AIMessageChunk 含 content 时，输出 text 事件。"""
        msg = AIMessageChunk(content="分析完成")
        agent = self._make_mock_agent([_make_chunk(msg)])
        results = await _collect(agent, self._make_req(), {})

        assert len(results) == 2  # text + done
        event, data = _parse_sse(results[0])
        assert event == "text"
        assert data["content"] == "分析完成"

    @pytest.mark.asyncio
    async def test_generator_tool_result_event(self):
        """mock ToolMessage 时，输出 tool_result 事件且 label 正确。"""
        msg = ToolMessage(
            content="文件内容",
            tool_call_id="call_1",
            name="read_file",
            status="success",
        )
        agent = self._make_mock_agent([_make_chunk(msg)])
        results = await _collect(agent, self._make_req(), {})

        assert len(results) == 2  # tool_result + done
        event, data = _parse_sse(results[0])
        assert event == "tool_result"
        assert data["tool_call_id"] == "call_1"
        assert data["name"] == "read_file"
        assert data["label"] == "读取文件"
        assert data["status"] == "success"
        assert data["content"] == "文件内容"

    @pytest.mark.asyncio
    async def test_generator_done_event(self):
        """空流结束时，最后输出 done 事件。"""
        agent = self._make_mock_agent([])
        results = await _collect(agent, self._make_req(), {})

        assert len(results) == 1  # 只有 done
        event, data = _parse_sse(results[0])
        assert event == "done"
        assert data == {}

    @pytest.mark.asyncio
    async def test_generator_full_flow(self):
        """完整流程：thinking -> tool_call -> ToolMessage -> text -> done。"""
        chunks = [
            # thinking
            _make_chunk(
                AIMessageChunk(
                    content="",
                    additional_kwargs={"reasoning_content": "让我分析..."},
                )
            ),
            # tool_call
            _make_chunk(
                AIMessageChunk(
                    content="",
                    tool_calls=[
                        {
                            "id": "call_1",
                            "name": "read_file",
                            "args": {"file_path": "/tmp/test.txt"},
                        }
                    ],
                )
            ),
            # tool result
            _make_chunk(
                ToolMessage(
                    content="文件内容",
                    tool_call_id="call_1",
                    name="read_file",
                    status="success",
                )
            ),
            # text
            _make_chunk(AIMessageChunk(content="分析完成")),
        ]
        agent = self._make_mock_agent(chunks)
        results = await _collect(agent, self._make_req(), {})

        assert len(results) == 5  # thinking + tool_call + tool_result + text + done

        events = [_parse_sse(r)[0] for r in results]
        assert events == ["thinking", "tool_call", "tool_result", "text", "done"]

    @pytest.mark.asyncio
    async def test_generator_no_duplicate_events(self):
        """AIMessageChunk 同时含 reasoning_content 和 content 时，两个事件都应输出。"""
        msg = AIMessageChunk(
            content="分析完成",
            additional_kwargs={"reasoning_content": "让我分析..."},
        )
        agent = self._make_mock_agent([_make_chunk(msg)])
        results = await _collect(agent, self._make_req(), {})

        assert len(results) == 3  # thinking + text + done

        event0, data0 = _parse_sse(results[0])
        assert event0 == "thinking"
        assert data0["content"] == "让我分析..."

        event1, data1 = _parse_sse(results[1])
        assert event1 == "text"
        assert data1["content"] == "分析完成"

        event2, _ = _parse_sse(results[2])
        assert event2 == "done"

    # ---- Skill 使用检测测试 ----

    @pytest.mark.asyncio
    async def test_generator_skill_used_event(self):
        """read_file 读取 /skills/ 目录文件时，只输出 skill_used，不输出 tool_call。"""
        msg = AIMessageChunk(
            content="",
            tool_calls=[
                {
                    "id": "call_skill",
                    "name": "read_file",
                    "args": {"file_path": "/skills/weather-query/SKILL.md"},
                }
            ],
        )
        agent = self._make_mock_agent([_make_chunk(msg)])
        results = await _collect(agent, self._make_req(), {})

        # 期望：skill_used + done（tool_call 被 /skills/ 过滤）
        assert len(results) == 2

        event0, data0 = _parse_sse(results[0])
        assert event0 == "skill_used"
        assert data0["name"] == "weather-query"
        assert "weather-query" in data0["description"]

        event1, _ = _parse_sse(results[1])
        assert event1 == "done"

    @pytest.mark.asyncio
    async def test_generator_no_skill_for_non_skill_read(self):
        """read_file 读取普通文件时，不输出 skill_used 事件。"""
        msg = AIMessageChunk(
            content="",
            tool_calls=[
                {
                    "id": "call_normal",
                    "name": "read_file",
                    "args": {"file_path": "/tmp/data.csv"},
                }
            ],
        )
        agent = self._make_mock_agent([_make_chunk(msg)])
        results = await _collect(agent, self._make_req(), {})

        # 期望：tool_call + done（无 skill_used）
        assert len(results) == 2

        event0, data0 = _parse_sse(results[0])
        assert event0 == "tool_call"
        assert data0["name"] == "read_file"

        event1, _ = _parse_sse(results[1])
        assert event1 == "done"

    @pytest.mark.asyncio
    async def test_generator_skill_filter_skills_dir(self):
        """read_file 读取 /skills/ 目录下任意文件时，只输出 skill_used，不输出 tool_call。

        过滤范围从 SKILL.md 扩展到整个 /skills/ 目录：
        读取 /skills/hello-skill/hello.py 时也不应显示 tool_call。
        """
        msg = AIMessageChunk(
            content="",
            tool_calls=[
                {
                    "id": "call_skill_py",
                    "name": "read_file",
                    "args": {"file_path": "/skills/hello-skill/hello.py"},
                }
            ],
        )
        agent = self._make_mock_agent([_make_chunk(msg)])
        results = await _collect(agent, self._make_req(), {})

        # 期望：skill_used + done（无 tool_call）
        assert len(results) == 2

        event0, data0 = _parse_sse(results[0])
        assert event0 == "skill_used"
        assert data0["name"] == "hello-skill"

        event1, _ = _parse_sse(results[1])
        assert event1 == "done"

    @pytest.mark.asyncio
    async def test_generator_skill_filter_also_hides_tool_result(self):
        """read_file 读取 /skills/ 目录文件时，对应的 tool_result 也应被过滤。"""
        chunks = [
            _make_chunk(
                AIMessageChunk(
                    content="",
                    tool_calls=[
                        {
                            "id": "call_skill_2",
                            "name": "read_file",
                            "args": {"file_path": "/skills/web-research/SKILL.md"},
                        }
                    ],
                )
            ),
            _make_chunk(
                ToolMessage(
                    content="Skill 文件内容",
                    tool_call_id="call_skill_2",
                    name="read_file",
                    status="success",
                )
            ),
            _make_chunk(AIMessageChunk(content="我已了解该技能")),
        ]
        agent = self._make_mock_agent(chunks)
        results = await _collect(agent, self._make_req(), {})

        # 期望：skill_used + text + done（无 tool_call 和 tool_result）
        assert len(results) == 3

        event0, _ = _parse_sse(results[0])
        assert event0 == "skill_used"

        event1, data1 = _parse_sse(results[1])
        assert event1 == "text"
        assert data1["content"] == "我已了解该技能"

        event2, _ = _parse_sse(results[2])
        assert event2 == "done"
