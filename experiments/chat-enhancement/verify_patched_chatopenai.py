"""
验证 PatchedChatOpenAI 能否解决 DeepSeek thinking 模式下多轮工具调用的 reasoning_content 回传问题。

对比三个场景：
  A：PatchedChatOpenAI + 单轮无工具（验证 reasoning_content 捕获）
  B：PatchedChatOpenAI + 单轮有工具（验证 tool_calls + reasoning_content 同时捕获）
  C：PatchedChatOpenAI + create_deep_agent（完整 agent 流，验证多轮工具调用不报 400）
"""

import asyncio
import json
import sys

sys.path.insert(0, ".venv/lib/python3.13/site-packages")
sys.path.insert(0, "src")

from config import llm_config
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage, HumanMessage
from langchain_core.outputs import ChatGenerationChunk
from langchain_openai import ChatOpenAI

THINKING_ENABLED = {"thinking": {"type": "enabled"}}


class PatchedChatOpenAI(ChatOpenAI):
    """修复 DeepSeek thinking 模式下 reasoning_content 的捕获和回传问题。

    ChatOpenAI 有两个缺失：
    1. 不捕获 reasoning_content（响应中的 delta.reasoning_content 被丢弃）
    2. 不回传 reasoning_content（请求中的 reasoning_content 被过滤）

    本补丁同时解决两个问题。
    """

    # ---- 第一部分：捕获 reasoning_content ----

    def _convert_chunk_to_generation_chunk(
        self,
        chunk: dict,
        default_chunk_class,
        base_generation_info,
    ) -> ChatGenerationChunk | None:
        """流式场景：捕获 delta.reasoning_content 到 additional_kwargs。"""
        generation_chunk = super()._convert_chunk_to_generation_chunk(
            chunk,
            default_chunk_class,
            base_generation_info,
        )
        if (choices := chunk.get("choices")) and generation_chunk:
            top = choices[0]
            if isinstance(generation_chunk.message, AIMessageChunk):
                # 捕获 DeepSeek 的 reasoning_content
                if (
                    reasoning_content := top.get("delta", {}).get("reasoning_content")
                ) is not None:
                    generation_chunk.message.additional_kwargs["reasoning_content"] = (
                        reasoning_content
                    )
                # 兼容 OpenRouter 的 reasoning 字段
                elif (reasoning := top.get("delta", {}).get("reasoning")) is not None:
                    generation_chunk.message.additional_kwargs["reasoning_content"] = (
                        reasoning
                    )
        return generation_chunk

    # ---- 第二部分：回传 reasoning_content ----

    def _get_request_payload(
        self,
        input_,
        *,
        stop=None,
        **kwargs,
    ):
        # 1. 保存原始 AIMessage 中的 reasoning_content
        reasoning_map = {}
        messages_input = (
            input_.to_messages() if hasattr(input_, "to_messages") else input_
        )
        for i, msg in enumerate(messages_input):
            if (
                isinstance(msg, AIMessage)
                and msg.additional_kwargs.get("reasoning_content")
            ):
                reasoning_map[i] = msg.additional_kwargs["reasoning_content"]

        # 2. 调用父类完成标准转换
        payload = super()._get_request_payload(input_, stop=stop, **kwargs)
        messages = payload.get("messages", [])

        # 3. 为 assistant 消息回填 reasoning_content
        for i, msg in enumerate(messages):
            if msg.get("role") == "assistant" and i in reasoning_map:
                msg["reasoning_content"] = reasoning_map[i]

        # 4. 处理 DeepSeek 兼容性
        for msg in messages:
            if msg.get("role") == "tool" and isinstance(msg.get("content"), list):
                msg["content"] = json.dumps(msg["content"], ensure_ascii=False)
            elif msg.get("role") == "assistant" and isinstance(msg.get("content"), list):
                text_parts = [
                    block.get("text", "")
                    for block in msg["content"]
                    if isinstance(block, dict) and block.get("type") == "text"
                ]
                msg["content"] = "".join(text_parts) if text_parts else ""

        return payload


async def scenario_a():
    """场景 A：PatchedChatOpenAI 单轮无工具"""
    print("=" * 60)
    print("  场景 A：PatchedChatOpenAI 单轮无工具")
    print("=" * 60)

    llm = PatchedChatOpenAI(
        model=llm_config.name,
        openai_api_key=llm_config.api_key,
        openai_api_base=llm_config.api_base,
        max_tokens=100,
        extra_body=THINKING_ENABLED,
    )

    has_reasoning = False
    has_content = False
    reasoning_text = ""
    content_text = ""

    async for chunk in llm.astream([HumanMessage(content="1+1=? 只回答数字")]):
        if chunk.additional_kwargs.get("reasoning_content"):
            has_reasoning = True
            reasoning_text += chunk.additional_kwargs["reasoning_content"]
        if chunk.content:
            has_content = True
            content_text += chunk.content

    print(f"  reasoning_content: {'✅ 捕获' if has_reasoning else '❌ 未捕获'}")
    if reasoning_text:
        print(f"    内容: {reasoning_text[:80]}...")
    print(f"  content: {'✅ 正常' if has_content else '❌ 无内容'} -> {content_text}")
    return {"reasoning": has_reasoning, "content": has_content, "error": None}


async def scenario_b():
    """场景 B：PatchedChatOpenAI 单轮有工具"""
    print("\n" + "=" * 60)
    print("  场景 B：PatchedChatOpenAI 单轮有工具")
    print("=" * 60)

    from langchain_core.tools import tool

    @tool
    def get_weather(city: str) -> str:
        """获取天气"""
        return f"{city} 晴天 25°C"

    llm = PatchedChatOpenAI(
        model=llm_config.name,
        openai_api_key=llm_config.api_key,
        openai_api_base=llm_config.api_base,
        max_tokens=200,
        extra_body=THINKING_ENABLED,
    ).bind_tools([get_weather])

    has_reasoning = False
    has_tool_call = False
    tool_call_name = ""
    reasoning_text = ""
    error = None

    try:
        async for chunk in llm.astream(
            [HumanMessage(content="北京天气怎么样？用工具查")]
        ):
            if chunk.additional_kwargs.get("reasoning_content"):
                has_reasoning = True
                reasoning_text += chunk.additional_kwargs["reasoning_content"]
            if hasattr(chunk, "tool_calls") and chunk.tool_calls:
                has_tool_call = True
                tool_call_name = chunk.tool_calls[0].get("name", "")
    except Exception as e:
        error = str(e)[:200]

    print(f"  reasoning_content: {'✅ 捕获' if has_reasoning else '❌ 未捕获'}")
    if reasoning_text:
        print(f"    内容: {reasoning_text[:80]}...")
    print(f"  tool_calls: {'✅ 捕获' if has_tool_call else '❌ 未捕获'} name={tool_call_name}")
    if error:
        print(f"  ❌ 错误: {error}")
    return {"reasoning": has_reasoning, "tool_call": has_tool_call, "error": error}


async def scenario_c():
    """场景 C：PatchedChatOpenAI + create_deep_agent（完整 agent 流）"""
    print("\n" + "=" * 60)
    print("  场景 C：PatchedChatOpenAI + create_deep_agent")
    print("=" * 60)

    from deepagents import create_deep_agent
    from langgraph.checkpoint.memory import MemorySaver

    llm = PatchedChatOpenAI(
        model=llm_config.name,
        openai_api_key=llm_config.api_key,
        openai_api_base=llm_config.api_base,
        max_tokens=300,
        extra_body=THINKING_ENABLED,
    )

    agent = create_deep_agent(
        model=llm,
        checkpointer=MemorySaver(),
        system_prompt="你是一个助手，回答要简短。",
    )

    config = {"configurable": {"thread_id": "scenario-c"}}
    has_reasoning = False
    has_tool_call = False
    has_tool_message = False
    has_final_content = False
    tool_call_name = ""
    reasoning_text = ""
    final_content = ""
    error = None

    try:
        async for chunk in agent.astream(
            {"messages": [HumanMessage(content="列出当前目录文件")]},
            config=config,
            stream_mode="messages",
            version="v2",
        ):
            if chunk.get("type") == "messages":
                msg, _ = chunk["data"]
                msg_type = type(msg).__name__

                if "AI" in msg_type:
                    if hasattr(msg, "additional_kwargs") and msg.additional_kwargs.get(
                        "reasoning_content"
                    ):
                        has_reasoning = True
                        reasoning_text += msg.additional_kwargs["reasoning_content"]
                    if hasattr(msg, "tool_calls") and msg.tool_calls:
                        has_tool_call = True
                        tc_name = msg.tool_calls[0].get("name", "")
                        if tc_name:
                            tool_call_name = tc_name
                    if msg.content and len(msg.content) > 2:
                        has_final_content = True
                        final_content += msg.content

                elif "Tool" in msg_type:
                    has_tool_message = True

    except Exception as e:
        error = str(e)[:200]

    print(f"  reasoning_content: {'✅ 捕获' if has_reasoning else '❌ 未捕获'}")
    if reasoning_text:
        print(f"    内容: {reasoning_text[:80]}...")
    print(f"  tool_calls: {'✅ 捕获' if has_tool_call else '❌ 未捕获'} name={tool_call_name}")
    print(f"  ToolMessage: {'✅ 出现' if has_tool_message else '❌ 未出现'}")
    print(f"  最终回复: {'✅' if has_final_content else '❌'} {final_content[:80]}")
    if error:
        print(f"  ❌ 错误: {error}")
    return {
        "reasoning": has_reasoning,
        "tool_call": has_tool_call,
        "tool_message": has_tool_message,
        "final_content": has_final_content,
        "error": error,
    }


async def scenario_d():
    """场景 D：两个 Skill 加载，用户只触发一个（weather-query），验证流式及时性和感知精度"""
    print("\n" + "=" * 60)
    print("  场景 D：两个 Skill 加载，用户只触发一个")
    print("=" * 60)

    import os

    from deepagents import create_deep_agent
    from deepagents.backends.protocol import (
        BackendProtocol, LsResult, FileInfo, FileDownloadResponse,
    )
    from langgraph.checkpoint.memory import MemorySaver

    # MockFSBackend：让 SkillsMiddleware 能读取物理文件系统中的 SKILL.md
    class MockFSBackend(BackendProtocol):
        def ls(self, path):
            path = path if path.endswith("/") else path + "/"
            entries = []
            clean = path.rstrip("/")
            if not os.path.isdir(clean):
                return LsResult(entries=[])
            for name in os.listdir(clean):
                full = path + name
                is_dir = os.path.isdir(full.rstrip("/"))
                suffix = "/" if is_dir else ""
                entries.append(FileInfo(
                    path=full + suffix, is_dir=is_dir, size=0, modified_at="",
                ))
            return LsResult(entries=entries)

        def download_files(self, paths):
            results = []
            for p in paths:
                try:
                    with open(p, "rb") as f:
                        results.append(FileDownloadResponse(path=p, content=f.read(), error=None))
                except Exception as e:
                    results.append(FileDownloadResponse(path=p, content=None, error=str(e)))
            return results

        def read(self, file_path, offset=0, limit=-1):
            try:
                with open(file_path, "r") as f:
                    content = f.read()
                if offset:
                    content = content[offset:]
                if limit > 0:
                    content = content[:limit]
                return content
            except Exception as e:
                return f"Error: {e}"

    llm = PatchedChatOpenAI(
        model=llm_config.name,
        openai_api_key=llm_config.api_key,
        openai_api_base=llm_config.api_base,
        max_tokens=300,
        extra_body=THINKING_ENABLED,
    )

    backend = MockFSBackend()
    cp = MemorySaver()
    agent = create_deep_agent(
        model=llm,
        checkpointer=cp,
        system_prompt="你是一个助手，回答要简短。你有 weather-query 和 file-counter 两个技能可用。",
        skills=["/tmp/test_skills/"],
        backend=backend,
    )

    config = {"configurable": {"thread_id": "scenario-d"}}

    # 构建路径→Skill名映射（用于从 read_file 的 file_path 检测使用了哪个 Skill）
    skill_path_map = {
        "/tmp/test_skills/weather-query/SKILL.md": "weather-query",
        "/tmp/test_skills/file-counter/SKILL.md": "file-counter",
    }

    # 使用 ["messages", "updates"] 双模式流
    loaded_skills = []
    skills_before_ai = False
    ai_appeared = False
    has_reasoning = False
    reasoning_text = ""
    final_content = ""
    error = None

    # 核心检测：通过 read_file 的 file_path 匹配 SKILL.md 来判断使用了哪个 Skill
    skill_read_detected = []  # 检测到的 Skill 使用列表
    all_tool_calls = []      # 所有工具调用记录（name + args）

    try:
        async for chunk in agent.astream(
            # 用户只问天气，应该只触发 weather-query skill
            {"messages": [HumanMessage(content="北京今天天气怎么样？")]},
            config=config,
            stream_mode=["messages", "updates"],
            version="v2",
        ):
            ct = chunk.get("type", "")

            if ct == "updates":
                data = chunk.get("data", {})
                skill_update = data.get("SkillsMiddleware.before_agent")
                if skill_update and "skills_metadata" in skill_update:
                    loaded_skills = [
                        s.get("name", "") for s in skill_update["skills_metadata"]
                    ]
                    if not ai_appeared:
                        skills_before_ai = True

            elif ct == "messages":
                msg, _ = chunk["data"]
                msg_type = type(msg).__name__

                if "AI" in msg_type:
                    ai_appeared = True
                    if hasattr(msg, "additional_kwargs") and msg.additional_kwargs.get(
                        "reasoning_content"
                    ):
                        has_reasoning = True
                        reasoning_text += msg.additional_kwargs["reasoning_content"]
                    if hasattr(msg, "tool_calls") and msg.tool_calls:
                        for tc in msg.tool_calls:
                            name = tc.get("name", "")
                            args = tc.get("args", {})
                            if name:
                                all_tool_calls.append({"name": name, "args": args})
                                # 检测 read_file 调用是否指向 SKILL.md
                                if name == "read_file":
                                    fp = args.get("file_path", "")
                                    if fp in skill_path_map:
                                        skill_name = skill_path_map[fp]
                                        skill_read_detected.append(skill_name)
                    if msg.content and len(msg.content) > 2:
                        final_content += msg.content

    except Exception as e:
        error = str(e)[:200]

    # 从 checkpoint 检查持久化
    ckpt = await cp.aget_tuple(config)
    cv = ckpt.checkpoint.get("channel_values", {})
    sm_ckpt = cv.get("skills_metadata", [])
    skills_in_checkpoint = [s.get("name", "") for s in sm_ckpt]

    # 从 checkpoint 的完整消息中提取 read_file 的 file_path（流式 chunk 中 args 不完整）
    msgs = cv.get("messages", [])
    read_file_paths = []
    for m in msgs:
        if isinstance(m, AIMessage) and m.tool_calls:
            for tc in m.tool_calls:
                name = tc.get("name", "")
                args = tc.get("args", {})
                if name == "read_file":
                    fp = args.get("file_path", "")
                    read_file_paths.append(fp)
                    if fp in skill_path_map:
                        skill_read_detected.append(skill_path_map[fp])

    print(f"  加载的 Skill 列表: {loaded_skills}")
    print(f"  Skill 在 AI 回复之前出现: {'✅' if skills_before_ai else '❌'}")
    print(f"  reasoning_content: {'✅ 捕获' if has_reasoning else '❌ 未捕获'}")
    print(f"  read_file 调用路径: {read_file_paths}")
    print(f"  ✅ 检测到使用的 Skill: {skill_read_detected}")
    print(f"  checkpoint 中 Skill 持久化: {skills_in_checkpoint}")
    print(f"  最终回复: {final_content[:80]}")
    if error:
        print(f"  ❌ 错误: {error}")

    return {
        "reasoning": has_reasoning,
        "loaded_skills": loaded_skills,
        "skills_before_ai": skills_before_ai,
        "skills_in_checkpoint": skills_in_checkpoint,
        "skill_read_detected": skill_read_detected,
        "all_tool_calls": all_tool_calls,
        "final_content": bool(final_content),
        "error": error,
    }


async def scenario_e():
    """场景 E：PatchedChatOpenAI + DeepAgents + 子 Agent（task 工具）"""
    print("\n" + "=" * 60)
    print("  场景 E：DeepAgents + 子 Agent（task 工具）")
    print("=" * 60)

    from deepagents import create_deep_agent
    from langgraph.checkpoint.memory import MemorySaver

    llm = PatchedChatOpenAI(
        model=llm_config.name,
        openai_api_key=llm_config.api_key,
        openai_api_base=llm_config.api_base,
        max_tokens=400,
        extra_body=THINKING_ENABLED,
    )

    agent = create_deep_agent(
        model=llm,
        checkpointer=MemorySaver(),
        system_prompt="你是一个助手。当用户要求时，使用 task 工具委派子 Agent 完成任务。回答要简短。",
    )

    config = {"configurable": {"thread_id": "scenario-e"}}
    has_reasoning = False
    has_task_call = False
    has_other_tool_call = False
    has_tool_message = False
    has_final_content = False
    task_args = {}
    other_tool_names = set()
    reasoning_text = ""
    final_content = ""
    error = None

    try:
        async for chunk in agent.astream(
            {"messages": [HumanMessage(content="请用子 Agent 帮我查看当前目录有哪些文件")]},
            config=config,
            stream_mode="messages",
            version="v2",
        ):
            if chunk.get("type") == "messages":
                msg, _ = chunk["data"]
                msg_type = type(msg).__name__

                if "AI" in msg_type:
                    if hasattr(msg, "additional_kwargs") and msg.additional_kwargs.get(
                        "reasoning_content"
                    ):
                        has_reasoning = True
                        reasoning_text += msg.additional_kwargs["reasoning_content"]
                    if hasattr(msg, "tool_calls") and msg.tool_calls:
                        for tc in msg.tool_calls:
                            name = tc.get("name", "")
                            if name == "task":
                                has_task_call = True
                                task_args = tc.get("args", {})
                            elif name:
                                has_other_tool_call = True
                                other_tool_names.add(name)
                    if msg.content and len(msg.content) > 2:
                        has_final_content = True
                        final_content += msg.content

                elif "Tool" in msg_type:
                    has_tool_message = True

    except Exception as e:
        error = str(e)[:200]

    print(f"  reasoning_content: {'✅ 捕获' if has_reasoning else '❌ 未捕获'}")
    if reasoning_text:
        print(f"    内容: {reasoning_text[:80]}...")
    print(f"  task 工具调用: {'✅ 捕获' if has_task_call else '❌ 未捕获'}")
    if task_args:
        desc = task_args.get("description", "")[:60]
        sub_type = task_args.get("subagent_type", "")
        print(f"    description: {desc}...")
        print(f"    subagent_type: {sub_type}")
    print(f"  其他工具调用: {'✅' if has_other_tool_call else '-'} names={other_tool_names}")
    print(f"  ToolMessage: {'✅ 出现' if has_tool_message else '❌ 未出现'}")
    print(f"  最终回复: {'✅' if has_final_content else '❌'} {final_content[:80]}")
    if error:
        print(f"  ❌ 错误: {error}")
    return {
        "reasoning": has_reasoning,
        "task_call": has_task_call,
        "other_tool_call": has_other_tool_call,
        "tool_message": has_tool_message,
        "final_content": has_final_content,
        "error": error,
    }


async def main():
    print("╔════════════════════════════════════════════════════╗")
    print("║  PatchedChatOpenAI 完整验证                        ║")
    print("║  模型: {}                    ".format(llm_config.name.ljust(36)) + "║")
    print("╚════════════════════════════════════════════════════╝")

    results = {}
    results["A"] = await scenario_a()
    results["B"] = await scenario_b()
    results["C"] = await scenario_c()
    results["D"] = await scenario_d()
    results["E"] = await scenario_e()

    # 汇总
    print("\n" + "=" * 60)
    print("  验证结果汇总")
    print("=" * 60)

    labels = {
        "A": "单轮无工具",
        "B": "单轮有工具",
        "C": "基础Agent",
        "D": "Agent+Skill",
        "E": "Agent+子Agent",
    }

    all_ok = True
    for key in ["A", "B", "C", "D", "E"]:
        r = results[key]
        err = r.get("error")
        rc = "✅" if r.get("reasoning") else ("-" if "reasoning" not in r else "❌")
        tc = "✅" if r.get("tool_call") or r.get("task_call") else ("-" if "tool_call" in r or "task_call" in r else "-")
        status = "❌ 有错误" if err else "✅ 通过"
        if err:
            all_ok = False
        print(f"  {labels[key]:<14} reasoning={rc}  tool_call={tc}  {status}")
        if err:
            print(f"                 错误: {err}")

    # Skill 和子 Agent 额外检查
    d = results["D"]
    e = results["E"]
    print(f"\n  Skill 验证:")
    print(f"    加载列表: {d.get('loaded_skills', [])}")
    print(f"    通过 read_file 检测到使用的 Skill: {d.get('skill_read_detected', [])}")
    print(f"    在 AI 回复之前出现: {'✅' if d.get('skills_before_ai') else '❌'}")
    print(f"    checkpoint 持久化: {'✅' if d.get('skills_in_checkpoint') else '❌'}")
    print(f"  子 Agent 验证:")
    print(f"    task 工具调用: {'✅' if e.get('task_call') else '❌'}")
    print(f"    最终回复: {'✅' if e.get('final_content') else '❌'}")

    print(f"\n  结论: {'✅ PatchedChatOpenAI 完整可用' if all_ok else '❌ 存在问题，需要排查'}")
    return all_ok


if __name__ == "__main__":
    asyncio.run(main())
