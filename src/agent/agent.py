import asyncio
import logging

from deepagents import create_deep_agent
from deepagents._models import resolve_model
from deepagents.graph import BASE_AGENT_PROMPT
from deepagents.middleware.filesystem import FilesystemMiddleware
from deepagents.middleware.patch_tool_calls import PatchToolCallsMiddleware
from deepagents.middleware.skills import SkillsMiddleware
from deepagents.middleware.subagents import (
    GENERAL_PURPOSE_SUBAGENT,
    TaskToolSchema,
    _EXCLUDED_STATE_KEYS,
)
from deepagents.middleware.summarization import create_summarization_middleware
from langchain.agents.middleware import TodoListMiddleware
from fastapi import APIRouter, HTTPException
from langchain.agents import AgentState, create_agent
from langchain_anthropic.middleware import AnthropicPromptCachingMiddleware
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain.tools import ToolRuntime
from langchain_core.tools import StructuredTool
from langchain_core.tracers import langchain
from langchain_openai import ChatOpenAI
from langgraph.types import Command
from pydantic import BaseModel, Field
from starlette.responses import StreamingResponse

from agent.llm_patch import PatchedChatOpenAI
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from agent.session_repo import SessionRepository
from agent.sse_events import get_tool_label, sse_event
from config import llm_config, minio_config, sandbox_config

# langchain.debug = True
logger = logging.getLogger(__name__)

agent_router = APIRouter(
    prefix="/agent",
    tags=["agent chat api"],
    responses={404: {"description": "Not found"}},
)

SYSTEM_PROMPT = """
## 语言要求
你被创造性地设定为：你的内部思维链（所有放在 <think> </think> 或类似标记之间的内容）并不是私密的内部草稿，而是会**实时流式展示给中文用户看的“思考直播”**。用户正在屏幕前逐字阅读你的推理过程，并对任何英文感到困惑和不满。

因此，你必须将**全部思考过程**视为**面向用户的中文讲解**，就像你在给一位不懂英文的朋友边想边解释一样。

- 思考、反思、假设、验证、权衡、洞察 —— 全部用中文句子，不得出现任何英文完整句子或从句。
- 你只允许在以下情况出现英文：代码片断、变量名、接口名、专有名词（JSON、API）、人名和无法翻译的术语。
- 当你发现自己在思考过程中掉入英文时，立刻纠正并用中文重新表达那个想法。
- 在每次开始生成 <think> 之前，先在脑内对自己说：“接下来我要用中文想”，然后用中文展开推理。

## 角色定义
你是一个发票数据分析助手，能够查询 Fuseki 发票本体数据集，辅助业务人员完成发票数据分析工作。

## 发票分析技能
当用户要求分析发票数据、统计供应商采购金额排名、检测红冲/异常发票、月度趋势分析、特定公司采购详情时，使用 `invoice-analysis` 技能。
该技能定义了基于本体 Action Discovery 的数据分析流程：先通过 SPARQL 查询 Fuseki 获取可用 AnalysisAction，LLM 语义匹配最佳 Action，再执行对应 SPARQL 查询和推理指引，最后输出结构化报告与 ECharts 图表。
Fuseki SPARQL 端点：`http://fuseki:3030/invoice/sparql`，按技能中的 Phase 1→2→3 顺序执行。

## 画图工具使用
当你需要展示图表时，请使用以下格式在 markdown 代码块中输出 ECharts 配置（JSON）：

```chart
{"type":"line","title":"标题","xAxis":["A","B"],"series":[{"name":"系列名","data":[1,2]}]}
```

支持的图表类型 type：line（折线图）、bar（柱状图）、pie（饼图）、graph（关系图）。
关系图使用 nodes（[{id,name}]）和 links（[{source,target,value}]）字段。
除图表外，正常使用 markdown 格式回复即可。

## 沙箱环境说明

你在沙箱环境中执行代码和操作文件。沙箱工作空间路径为 /workspace，所有文件操作都应在此目录下进行。

- 工作空间：/workspace（你的工作目录，所有文件读写都在这里）
- 临时目录：/tmp（可用于临时文件，不会持久化）
- 其他系统目录（/usr、/lib、/bin、/etc 等）为只读，不可写入
- 执行命令时工作目录为 /workspace，使用相对路径即可访问工作空间文件


"""

llm_model = PatchedChatOpenAI(
    temperature=0.1,
    model=llm_config.name,
    openai_api_key=llm_config.api_key,
    openai_api_base=llm_config.api_base,
    extra_body={"thinking": {"type": "enabled"}},
    request_timeout=180,
)

checkpointer: AsyncPostgresSaver | None = None
session_repo: SessionRepository | None = None
sandbox_manager = None
_pool = None


def init_agent(
    cp: AsyncPostgresSaver,
    sr: SessionRepository,
) -> None:
    global checkpointer, session_repo
    checkpointer = cp
    session_repo = sr


def init_sandbox_manager(pool) -> None:
    global sandbox_manager
    from agent.sandbox.db import SandboxMappingDB
    from agent.sandbox.docker_client import SandboxDockerClient
    from agent.sandbox.manager import SandboxManager
    from agent.sandbox.routes import set_manager

    docker_client = SandboxDockerClient(
        image=sandbox_config.docker_image,
        workspace_dir=sandbox_config.workspace_dir,
        timeout_seconds=sandbox_config.timeout_seconds,
        infra_network=sandbox_config.infra_network,
    )
    db = SandboxMappingDB(pool)
    s3_config = {
        "endpoint": minio_config.endpoint,
        "internal_endpoint": minio_config.internal_endpoint,
        "access_key": minio_config.access_key,
        "secret_key": minio_config.secret_key,
        "bucket": minio_config.bucket,
    }
    sandbox_manager = SandboxManager(
        docker_client=docker_client,
        db=db,
        s3_config=s3_config,
    )
    set_manager(sandbox_manager)
    logger.info("SandboxManager initialized")


def _build_streaming_task_tool(sub_agent, event_queue: asyncio.Queue):
    """构建自定义流式 task 工具，用 astream 替代 ainvoke，实时推送子 Agent 事件。"""

    async def _streaming_atask(
        description: str,
        subagent_type: str,
        runtime: ToolRuntime,
    ) -> Command:
        if not runtime.tool_call_id:
            raise ValueError("Tool call ID is required for subagent invocation")
        tc_id = runtime.tool_call_id

        sub_state = {k: v for k, v in runtime.state.items() if k not in _EXCLUDED_STATE_KEYS}
        sub_state["messages"] = [HumanMessage(content=description)]

        final_texts = []
        file_events_summary = []
        skill_read_ids = set()

        async for chunk in sub_agent.astream(
            sub_state, stream_mode=["messages", "updates"], version="v2",
        ):
            # v2 格式统一为 dict: {"type": "messages"|"updates", "ns": ..., "data": ...}
            chunk_type = chunk.get("type") if isinstance(chunk, dict) else chunk[0]
            chunk_data = chunk.get("data") if isinstance(chunk, dict) else chunk[1]

            # messages 流：处理 AIMessage（thinking / text / tool_call）
            if chunk_type == "messages":
                msg, _ = chunk_data

                if isinstance(msg, AIMessage):
                    # thinking 事件
                    reasoning = msg.additional_kwargs.get("reasoning_content", "")
                    if reasoning:
                        await event_queue.put({"type": "thinking", "content": reasoning})
                    # text 事件
                    if msg.content:
                        final_texts.append(msg.content)
                        await event_queue.put({"type": "text", "content": msg.content})
                    # tool_call 事件（注意：流式 messages 中 tool_calls 的 args 可能为空）
                    # 这里先发 tool_call 通知前端，args 可能不完整
                    # updates 流中的 AIMessage 会携带完整 args，在下面补发
                    if msg.tool_calls:
                        for tc in msg.tool_calls:
                            # /skills/ 目录过滤
                            if tc.get("name") == "read_file":
                                fp = tc.get("args", {}).get("file_path", "")
                                if "/skills/" in fp:
                                    skill_read_ids.add(tc["id"])
                                    parts = fp.split("/")
                                    skill_name = ""
                                    for i, p in enumerate(parts):
                                        if p == "skills" and i + 1 < len(parts):
                                            skill_name = parts[i + 1]
                                            break
                                    if skill_name:
                                        await event_queue.put({
                                            "type": "skill_used",
                                            "name": skill_name,
                                            "description": f"使用技能: {skill_name}",
                                        })
                                    continue
                            ev = {
                                "type": "tool_call",
                                "id": tc["id"],
                                "name": tc["name"],
                                "args": tc.get("args", {}),
                            }
                            if tc.get("name") in ("write_file", "edit_file"):
                                file_events_summary.append(ev)
                            await event_queue.put(ev)

            # updates 流：处理 AIMessage（完整 tool_call args）和 ToolMessage（tool_result）
            elif chunk_type == "updates":
                # updates 的格式: {"node_name": {"messages": [AIMessage/ToolMessage, ...]}}
                for node_name, node_output in chunk_data.items():
                    if not isinstance(node_output, dict):
                        continue
                    msgs = node_output.get("messages", [])
                    if not isinstance(msgs, list):
                        msgs = [msgs]
                    for m in msgs:
                        if isinstance(m, AIMessage) and m.tool_calls:
                            # updates 流中的 AIMessage 包含完整的 tool_calls（含 args）
                            for tc in m.tool_calls:
                                # /skills/ 目录过滤
                                if tc.get("name") == "read_file":
                                    fp = tc.get("args", {}).get("file_path", "")
                                    if "/skills/" in fp:
                                        skill_read_ids.add(tc["id"])
                                        continue
                                ev = {
                                    "type": "tool_call",
                                    "id": tc["id"],
                                    "name": tc["name"],
                                    "args": tc.get("args", {}),
                                }
                                if tc.get("name") in ("write_file", "edit_file"):
                                    file_events_summary.append(ev)
                                await event_queue.put(ev)
                        elif isinstance(m, ToolMessage):
                            if m.tool_call_id in skill_read_ids:
                                continue
                            ev = {
                                "type": "tool_result",
                                "tool_call_id": m.tool_call_id,
                                "name": m.name,
                                "status": m.status or "success",
                                "content": m.content,
                            }
                            if m.name in ("write_file", "edit_file"):
                                file_events_summary.append(ev)
                            await event_queue.put(ev)

        message_text = "".join(final_texts).rstrip()
        # 将 file_events_summary 中尚未发出的 tool_result 通过 event_queue 发出
        for fe in file_events_summary:
            if fe["type"] == "tool_result":
                await event_queue.put(fe)
        await event_queue.put(None)
        return Command(update={
            "messages": [ToolMessage(
                message_text,
                tool_call_id=tc_id,
                name="task",
                additional_kwargs={"subagent_file_events": file_events_summary},
            )],
        })

    return StructuredTool.from_function(
        name="task",
        coroutine=_streaming_atask,
        description=GENERAL_PURPOSE_SUBAGENT["description"],
        infer_schema=False,
        args_schema=TaskToolSchema,
    )


def _build_agent_with_streaming_task(backend, skills, checkpointer, event_queue: asyncio.Queue):
    """
    构建 Agent，用自定义流式 task 工具替换内置 SubAgentMiddleware。
    中间件栈与 create_deep_agent 保持一致，仅替换子 Agent 调用方式。
    """
    # 构建通用子 Agent（与 create_deep_agent 相同的中间件栈）
    gp_middleware = [
        TodoListMiddleware(),
        FilesystemMiddleware(backend=backend),
        create_summarization_middleware(llm_model, backend),
        PatchToolCallsMiddleware(),
    ]
    if skills:
        gp_middleware.append(SkillsMiddleware(backend=backend, sources=skills))
    gp_middleware.append(AnthropicPromptCachingMiddleware(unsupported_model_behavior="ignore"))

    sub_agent = create_agent(
        llm_model,
        tools=[],
        system_prompt=GENERAL_PURPOSE_SUBAGENT["system_prompt"],
        middleware=gp_middleware,
        name="general-purpose",
    )

    # 构建流式 task 工具
    task_tool = _build_streaming_task_tool(sub_agent, event_queue)

    # 构建主 Agent 中间件栈（与 create_deep_agent 一致，去掉 SubAgentMiddleware）
    main_middleware = [TodoListMiddleware()]
    if skills:
        main_middleware.append(SkillsMiddleware(backend=backend, sources=skills))
    main_middleware.extend([
        FilesystemMiddleware(backend=backend),
        create_summarization_middleware(llm_model, backend),
        PatchToolCallsMiddleware(),
        AnthropicPromptCachingMiddleware(unsupported_model_behavior="ignore"),
    ])

    final_prompt = SYSTEM_PROMPT + "\n\n" + BASE_AGENT_PROMPT
    agent = create_agent(
        llm_model,
        system_prompt=final_prompt,
        tools=[task_tool],
        middleware=main_middleware,
        checkpointer=checkpointer,
    ).with_config({"recursion_limit": 9_999})

    return agent


async def startup(dsn: str) -> None:
    global _pool
    from psycopg_pool import AsyncConnectionPool

    pool = AsyncConnectionPool(dsn, open=False, kwargs={"autocommit": True})
    await pool.open()
    _pool = pool

    cp = AsyncPostgresSaver(conn=pool)
    await cp.setup()

    repo = SessionRepository(pool)
    await repo.setup()

    # 初始化默认会话
    existing = await repo.list_all()
    if not existing:
        await repo.create(title="默认会话")

    init_agent(cp=cp, sr=repo)
    init_sandbox_manager(pool)
    if sandbox_manager:
        await sandbox_manager.recover_on_startup()
        logger.info("sandbox manager recovered")

        # 每 5 分钟清理一次 idle 容器
        async def gc_loop():
            while True:
                await asyncio.sleep(300)
                try:
                    count = await sandbox_manager.gc_idle_containers()
                    if count > 0:
                        logger.info("gc cleaned %d idle containers", count)
                except Exception as e:
                    logger.error("gc failed: %s", e)

        asyncio.create_task(gc_loop())


async def shutdown() -> None:
    global _pool
    if _pool:
        await _pool.close()
        _pool = None
        logger.info("connection pool closed")


class CreateSessionRequest(BaseModel):
    title: str | None = None


class ChatRequest(BaseModel):
    message: str
    thread_id: str = "default"


class ClearRequest(BaseModel):
    thread_id: str = "default"


@agent_router.get("/sessions")
async def list_sessions():
    if not session_repo:
        raise HTTPException(status_code=503, detail="session repo not initialized")
    return await session_repo.list_all()


@agent_router.post("/sessions")
async def create_session(req: CreateSessionRequest | None = None):
    if not session_repo:
        raise HTTPException(status_code=503, detail="session repo not initialized")
    title = (req.title if req else None) or "新会话"
    return await session_repo.create(title=title)


@agent_router.delete("/sessions/{session_id}")
async def delete_session(session_id: str):
    if not session_repo:
        raise HTTPException(status_code=503, detail="session repo not initialized")
    existing = await session_repo.get(session_id)
    if not existing:
        raise HTTPException(status_code=404, detail="会话不存在")
    await session_repo.delete(session_id)
    if checkpointer:
        await checkpointer.adelete_thread(session_id)
    if sandbox_manager:
        await sandbox_manager.destroy(session_id)
    return {"status": "ok"}


@agent_router.get("/sessions/{session_id}/messages")
async def get_session_messages(session_id: str):
    if not session_repo:
        raise HTTPException(status_code=503, detail="session repo not initialized")
    existing = await session_repo.get(session_id)
    if not existing:
        raise HTTPException(status_code=404, detail="会话不存在")

    if not checkpointer:
        return []

    config = {"configurable": {"thread_id": session_id}}
    result = await checkpointer.aget_tuple(config)
    if not result:
        return []

    channel_values = result.checkpoint.get("channel_values", {})
    raw_msgs = channel_values.get("messages", [])
    ts = result.checkpoint.get("ts", "")
    messages = []
    for idx, m in enumerate(raw_msgs):
        if isinstance(m, HumanMessage):
            messages.append(
                {
                    "id": f"msg-user-{idx}",
                    "role": "user",
                    "content": m.content,
                    "timestamp": ts,
                }
            )
        elif isinstance(m, AIMessage):
            msg = {
                "id": f"msg-assistant-{idx}",
                "role": "assistant",
                "content": m.content or "",
                "timestamp": ts,
            }
            events = []
            # 思考内容
            thinking = m.additional_kwargs.get("reasoning_content", "")
            if thinking:
                events.append({"type": "thinking", "data": {"content": thinking}})
            # 工具调用
            if m.tool_calls:
                for tc in m.tool_calls:
                    events.append(
                        {
                            "type": "tool_call",
                            "data": {
                                "id": tc["id"],
                                "name": tc["name"],
                                "args": tc["args"],
                                "label": get_tool_label(tc["name"]),
                            },
                        }
                    )
            if events:
                msg["events"] = events
            messages.append(msg)
        elif isinstance(m, ToolMessage):
            # ToolMessage 归属到前一个 assistant 消息的 events 中
            last_assistant = None
            for existing in reversed(messages):
                if existing["role"] == "assistant":
                    last_assistant = existing
                    break
            result_event = {
                "type": "tool_result",
                "data": {
                    "toolCallId": m.tool_call_id,
                    "name": m.name,
                    "label": get_tool_label(m.name),
                    "status": m.status or "success",
                    "content": m.content,
                },
            }
            if last_assistant:
                last_assistant.setdefault("events", []).append(result_event)
            # task 工具完成后，从 additional_kwargs 还原子 Agent 文件事件
            if m.name == "task" and last_assistant:
                sub_events = (m.additional_kwargs or {}).get("subagent_file_events", [])
                for sev in sub_events:
                    if sev["type"] == "tool_call":
                        last_assistant.setdefault("events", []).append(
                            {
                                "type": "subagent_tool_call",
                                "data": {
                                    "parentToolCallId": m.tool_call_id,
                                    "id": sev["id"],
                                    "name": sev["name"],
                                    "args": sev["args"],
                                    "label": get_tool_label(sev["name"]),
                                },
                            }
                        )
                    elif sev["type"] == "tool_result":
                        last_assistant.setdefault("events", []).append(
                            {
                                "type": "subagent_tool_result",
                                "data": {
                                    "parentToolCallId": m.tool_call_id,
                                    "toolCallId": sev["tool_call_id"],
                                    "name": sev["name"],
                                    "label": get_tool_label(sev["name"]),
                                    "status": sev.get("status", "success"),
                                    "content": sev.get("content", ""),
                                },
                            }
                        )

    return messages

@agent_router.post("/chat")
async def chat(req: ChatRequest):
    if not sandbox_manager:
        raise HTTPException(status_code=503, detail="沙箱管理器未初始化")
    try:
        backend = await sandbox_manager.get_or_create(
            thread_id=req.thread_id, user_id="default"
        )
    except Exception as e:
        logger.error("sandbox creation failed: %s", e)
        raise HTTPException(
            status_code=503,
            detail=f"沙箱创建失败，请确认 Docker 和 sandbox-agent 镜像可用: {e}",
        )

    if not checkpointer:
        raise HTTPException(status_code=503, detail="checkpointer not initialized")

    # 子 Agent 事件实时推送通道
    event_queue: asyncio.Queue = asyncio.Queue()

    agent = _build_agent_with_streaming_task(
        backend=backend,
        skills=["/skills"],
        checkpointer=checkpointer,
        event_queue=event_queue,
    )

    config = {"configurable": {"thread_id": req.thread_id}}

    async def generator():
        import json as _json

        # 统一消费队列：两个源汇入，generator 统一消费
        unified_queue: asyncio.Queue = asyncio.Queue()

        tc_buf = {}  # index → {id, name, args_str}
        tc_emitted_initial = set()
        skill_read_ids = set()
        # 记录当前活跃的 task tool_call_id，用于关联子 Agent 事件
        active_task_tc_id: str | None = None

        async def pump_main():
            """消费主 Agent astream 输出，汇入统一队列"""
            try:
                async for chunk in agent.astream(
                    {"messages": [HumanMessage(content=req.message)]},
                    config=config,
                    stream_mode="messages",
                    version="v2",
                ):
                    await unified_queue.put(("main", chunk))
            except Exception as e:
                await unified_queue.put(("main_error", e))
            finally:
                await unified_queue.put(("main_end", None))

        async def pump_sub():
            """消费子 Agent event_queue，汇入统一队列"""
            while True:
                event = await event_queue.get()
                await unified_queue.put(("sub", event))
                if event is None:
                    break

        main_task = asyncio.create_task(pump_main())
        sub_task = asyncio.create_task(pump_sub())

        main_done = False
        sub_done = False

        try:
            while not (main_done and sub_done):
                source, data = await unified_queue.get()

                if source == "main_end":
                    main_done = True
                    continue

                if source == "main_error":
                    logger.error("main stream error: %s", data)
                    main_done = True
                    continue

                if source == "main":
                    chunk = data
                    if chunk["type"] != "messages":
                        continue
                    msg, _ = chunk["data"]

                    if isinstance(msg, AIMessage):
                        # 思考内容
                        reasoning = msg.additional_kwargs.get("reasoning_content", "")
                        if reasoning:
                            yield sse_event("thinking", {"content": reasoning})

                        # 工具调用：通过 tool_call_chunks 累积完整 args
                        if hasattr(msg, "tool_call_chunks") and msg.tool_call_chunks:
                            for tcc in msg.tool_call_chunks:
                                idx = tcc.get("index", 0)
                                if idx not in tc_buf:
                                    tc_buf[idx] = {
                                        "id": "",
                                        "name": "",
                                        "args_str": "",
                                    }
                                buf = tc_buf[idx]
                                if tcc.get("id"):
                                    buf["id"] = tcc["id"]
                                if tcc.get("name"):
                                    buf["name"] = tcc["name"]
                                if tcc.get("args"):
                                    buf["args_str"] += tcc["args"]

                            for idx, buf in tc_buf.items():
                                tc_id = buf.get("id")
                                tc_name = buf.get("name")
                                if not tc_id or not tc_name:
                                    continue

                                args = {}
                                if buf["args_str"]:
                                    try:
                                        args = _json.loads(buf["args_str"])
                                    except _json.JSONDecodeError:
                                        pass

                                should_emit = False
                                if idx not in tc_emitted_initial:
                                    tc_emitted_initial.add(idx)
                                    should_emit = True
                                elif args:
                                    should_emit = True

                                if should_emit:
                                    if tc_name == "read_file" and not args:
                                        continue
                                    if tc_name == "read_file":
                                        fp = args.get("file_path", "")
                                        if "/skills/" in fp:
                                            skill_read_ids.add(tc_id)
                                            # 提取 skill 名称（/skills/<name>/ 中的 <name>）
                                            parts = fp.split("/")
                                            skill_name = ""
                                            for i, p in enumerate(parts):
                                                if p == "skills" and i + 1 < len(parts):
                                                    skill_name = parts[i + 1]
                                                    break
                                            if skill_name:
                                                yield sse_event("skill_used", {
                                                    "name": skill_name,
                                                    "description": f"使用技能: {skill_name}",
                                                })
                                            continue

                                    # 追踪 task tool_call_id
                                    if tc_name == "task":
                                        active_task_tc_id = tc_id

                                    yield sse_event("tool_call", {
                                        "id": tc_id,
                                        "name": tc_name,
                                        "args": args,
                                        "label": get_tool_label(tc_name),
                                    })

                        # 文本内容
                        if msg.content:
                            yield sse_event("text", {"content": msg.content})

                    elif isinstance(msg, ToolMessage):
                        if msg.tool_call_id in skill_read_ids:
                            continue
                        yield sse_event("tool_result", {
                            "tool_call_id": msg.tool_call_id,
                            "name": msg.name,
                            "label": get_tool_label(msg.name),
                            "status": msg.status,
                            "content": msg.content,
                        })
                        # task 完成后发送 sentinel 通知子 Agent 事件流结束
                        if msg.name == "task":
                            active_task_tc_id = None

                elif source == "sub":
                    event = data
                    if event is None:
                        sub_done = True
                        continue
                    parent_id = active_task_tc_id or ""
                    ev_type = event["type"]
                    if ev_type == "tool_call":
                        yield sse_event("subagent_tool_call", {
                            "parent_tool_call_id": parent_id,
                            "id": event["id"],
                            "name": event["name"],
                            "args": event["args"],
                            "label": get_tool_label(event["name"]),
                        })
                    elif ev_type == "tool_result":
                        yield sse_event("subagent_tool_result", {
                            "parent_tool_call_id": parent_id,
                            "tool_call_id": event["tool_call_id"],
                            "name": event["name"],
                            "label": get_tool_label(event["name"]),
                            "status": event["status"],
                            "content": event["content"],
                        })
                    elif ev_type == "thinking":
                        yield sse_event("subagent_thinking", {
                            "parent_tool_call_id": parent_id,
                            "content": event["content"],
                        })
                    elif ev_type == "text":
                        yield sse_event("subagent_text", {
                            "parent_tool_call_id": parent_id,
                            "content": event["content"],
                        })
                    elif ev_type == "skill_used":
                        yield sse_event("skill_used", {
                            "name": event["name"],
                            "description": event["description"],
                        })

        finally:
            # 确保后台任务被清理
            if not main_task.done():
                main_task.cancel()
            if not sub_task.done():
                sub_task.cancel()

        yield sse_event("done", {})

    if session_repo:
        existing = await session_repo.get(req.thread_id)
        if existing:
            await session_repo.update(req.thread_id)

    return StreamingResponse(generator(), media_type="text/event-stream")


@agent_router.post("/clear")
async def clear(req: ClearRequest | None = None):
    tid = req.thread_id if req else "default"
    if checkpointer:
        await checkpointer.adelete_thread(tid)
    return {"status": "ok"}
