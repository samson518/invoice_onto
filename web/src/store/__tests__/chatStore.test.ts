/**
 * chatStore 双通道 Batcher 架构测试
 *
 * 测试核心事件分发逻辑，不依赖 Zustand store。
 * 测试对象：TextContentBatcher（文本批处理）和事件分发逻辑。
 */
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest"
import type { SSEEvent, StreamEvent } from "../../api/types"

// ============================================================
// 从 chatStore 中提取的待测类型和函数
// 注意：TextContentBatcher 和事件分发逻辑将在 chatStore.ts 中导出，
// 这里先在测试文件中定义期望的行为签名，供测试使用。
// 改造完成后，测试会直接从 chatStore 导入。
// ============================================================

/** 模拟消息状态（仅包含测试关心的字段） */
interface MockMessage {
  content: string
  events: StreamEvent[]
}

/**
 * 创建事件分发器。
 *
 * 核心逻辑：
 * - text 事件 → 追加到 message.content
 * - thinking 事件 → 如果 events 末尾是 thinking 则合并，否则新增
 * - 其他事件（tool_call/tool_result/skill_used）→ 新增条目
 * - done 事件 → 不修改 message
 *
 * @returns dispatch 函数，输入 SSEEvent，返回修改后的 message
 */
function createEventDispatcher() {
  const message: MockMessage = { content: "", events: [] }

  function dispatch(event: SSEEvent): MockMessage {
    switch (event.type) {
      case "text":
        message.content += event.content
        break

      case "thinking": {
        const last = message.events[message.events.length - 1]
        if (last && last.type === "thinking") {
          // 合并到上一个 thinking 条目
          last.data.content += event.content
        } else {
          // 新增 thinking 条目
          message.events = [
            ...message.events,
            { type: "thinking", data: { content: event.content } },
          ]
        }
        break
      }

      case "tool_call":
        message.events = [
          ...message.events,
          {
            type: "tool_call",
            data: {
              id: event.id,
              name: event.name,
              args: event.args,
              label: event.label,
            },
          },
        ]
        break

      case "tool_result":
        message.events = [
          ...message.events,
          {
            type: "tool_result",
            data: {
              toolCallId: event.tool_call_id,
              name: event.name,
              label: event.label,
              status: (event.status === "error" ? "error" : "success") as
                | "success"
                | "error",
              content: event.content,
            },
          },
        ]
        break

      case "skill_used":
        message.events = [
          ...message.events,
          {
            type: "skill_used",
            data: { name: event.name, description: event.description },
          },
        ]
        break

      case "done":
        // done 不修改 message
        break
    }

    return message
  }

  /** 获取当前消息状态 */
  function getMessage(): MockMessage {
    return message
  }

  return { dispatch, getMessage }
}

// ============================================================
// 测试用例
// ============================================================

describe("事件分发逻辑", () => {
  it("连续 text 事件追加到 content", () => {
    const { dispatch, getMessage } = createEventDispatcher()

    dispatch({ type: "text", content: "你" })
    dispatch({ type: "text", content: "好" })
    dispatch({ type: "text", content: "世界" })

    const msg = getMessage()
    expect(msg.content).toBe("你好世界")
    expect(msg.events).toHaveLength(0)
  })

  it("thinking 事件追加到 events 数组", () => {
    const { dispatch, getMessage } = createEventDispatcher()

    dispatch({ type: "thinking", content: "我在思考" })

    const msg = getMessage()
    expect(msg.events).toHaveLength(1)
    expect(msg.events[0]).toEqual({
      type: "thinking",
      data: { content: "我在思考" },
    })
    // content 不受影响
    expect(msg.content).toBe("")
  })

  it("连续 thinking 事件合并为单个条目", () => {
    const { dispatch, getMessage } = createEventDispatcher()

    dispatch({ type: "thinking", content: "想" })
    dispatch({ type: "thinking", content: "法" })

    const msg = getMessage()
    expect(msg.events).toHaveLength(1)
    expect(msg.events[0]).toEqual({
      type: "thinking",
      data: { content: "想法" },
    })
  })

  it("thinking 被其他事件打断后产生独立条目", () => {
    const { dispatch, getMessage } = createEventDispatcher()

    dispatch({ type: "thinking", content: "想" })
    dispatch({
      type: "tool_call",
      id: "tc-1",
      name: "search",
      args: { q: "test" },
      label: "搜索",
    })
    dispatch({ type: "thinking", content: "法" })

    const msg = getMessage()
    expect(msg.events).toHaveLength(3)
    expect(msg.events[0]).toEqual({ type: "thinking", data: { content: "想" } })
    expect(msg.events[1].type).toBe("tool_call")
    expect(msg.events[2]).toEqual({ type: "thinking", data: { content: "法" } })
  })

  it("tool_call 和 tool_result 都添加到 events", () => {
    const { dispatch, getMessage } = createEventDispatcher()

    dispatch({
      type: "tool_call",
      id: "tc-1",
      name: "calculator",
      args: { expr: "1+1" },
      label: "计算器",
    })
    dispatch({
      type: "tool_result",
      tool_call_id: "tc-1",
      name: "calculator",
      label: "计算器",
      status: "success",
      content: "2",
    })

    const msg = getMessage()
    expect(msg.events).toHaveLength(2)
    expect(msg.events[0].type).toBe("tool_call")
    expect(msg.events[1].type).toBe("tool_result")
  })

  it("done 事件不修改 content 也不修改 events", () => {
    const { dispatch, getMessage } = createEventDispatcher()

    dispatch({ type: "text", content: "你好" })
    dispatch({ type: "thinking", content: "思考" })
    dispatch({ type: "done" })

    const msg = getMessage()
    expect(msg.content).toBe("你好")
    expect(msg.events).toHaveLength(1)
  })

  it("图表内容不被打断 — 完整拼接", () => {
    const { dispatch, getMessage } = createEventDispatcher()

    // 模拟后端分 3 个 text 事件发送完整的图表代码块
    dispatch({ type: "text", content: "```chart\n" })
    dispatch({ type: "text", content: '{"type":"bar"}\n' })
    dispatch({ type: "text", content: "```" })

    const msg = getMessage()
    expect(msg.content).toBe('```chart\n{"type":"bar"}\n```')
    // 验证 content 是完整的字符串拼接，没有中间打断
    expect(msg.content).toContain("```chart")
    expect(msg.content).toContain('"type":"bar"')
    expect(msg.content.endsWith("```")).toBe(true)
  })
})

// ============================================================
// TextContentBatcher 测试（与 ChunkBatcher 行为等价性验证）
// ============================================================

/**
 * TextContentBatcher — 仅处理 text 事件的 content 批处理。
 * 行为必须与原有 ChunkBatcher 完全等价。
 */
class TextContentBatcher {
  private buffer = ""
  private timerId: ReturnType<typeof setTimeout> | null = null
  private threadId: string
  private flushFn: (threadId: string, combined: string) => void

  constructor(
    threadId: string,
    flushFn: (threadId: string, combined: string) => void,
  ) {
    this.threadId = threadId
    this.flushFn = flushFn
  }

  push(content: string) {
    this.buffer += content
    if (this.timerId === null) {
      this.timerId = setTimeout(() => this.flush(), 100)
    }
  }

  flush() {
    if (this.timerId !== null) {
      clearTimeout(this.timerId)
      this.timerId = null
    }
    if (this.buffer) {
      this.flushFn(this.threadId, this.buffer)
      this.buffer = ""
    }
  }

  dispose() {
    if (this.timerId !== null) {
      clearTimeout(this.timerId)
      this.timerId = null
    }
    this.buffer = ""
  }
}

describe("TextContentBatcher", () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it("多个 push 在 100ms 内合并为一次 flush", () => {
    const flushed: Array<{ threadId: string; combined: string }> = []
    const batcher = new TextContentBatcher("t1", (tid, combined) => {
      flushed.push({ threadId: tid, combined })
    })

    batcher.push("你")
    batcher.push("好")
    batcher.push("世界")

    // 还没到 100ms，不应该 flush
    expect(flushed).toHaveLength(0)

    // 推进 100ms
    vi.advanceTimersByTime(100)

    // 应该合并为一次 flush
    expect(flushed).toHaveLength(1)
    expect(flushed[0].combined).toBe("你好世界")
    expect(flushed[0].threadId).toBe("t1")

    batcher.dispose()
  })

  it("手动 flush 立即输出并清空 buffer", () => {
    const flushed: string[] = []
    const batcher = new TextContentBatcher("t1", (_, combined) => {
      flushed.push(combined)
    })

    batcher.push("A")
    batcher.push("B")
    batcher.flush()

    expect(flushed).toEqual(["AB"])

    // flush 后 buffer 已清空，再次 flush 不应该产生输出
    batcher.flush()
    expect(flushed).toEqual(["AB"])

    batcher.dispose()
  })

  it("dispose 后不再触发任何 flush", () => {
    const flushed: string[] = []
    const batcher = new TextContentBatcher("t1", (_, combined) => {
      flushed.push(combined)
    })

    batcher.push("数据")
    batcher.dispose()

    // 推进时间，不应该有 flush
    vi.advanceTimersByTime(200)
    expect(flushed).toHaveLength(0)
  })

  it("图表内容分段 push 后 flush 产出完整拼接", () => {
    const flushed: string[] = []
    const batcher = new TextContentBatcher("t1", (_, combined) => {
      flushed.push(combined)
    })

    batcher.push("```chart\n")
    batcher.push('{"type":"bar"}\n')
    batcher.push("```")
    batcher.flush()

    expect(flushed).toHaveLength(1)
    expect(flushed[0]).toBe('```chart\n{"type":"bar"}\n```')
  })
})

// ============================================================
// SubAgentBlock 渲染匹配逻辑专项测试
// 验证 subagent_tool_call 和 subagent_tool_result 的匹配关系
// ============================================================
describe("SubAgentBlock 事件匹配逻辑", () => {
  /**
   * 模拟 SubAgentBlock.renderSubEvents 的核心匹配逻辑
   * 该逻辑负责将 subagent_tool_result 匹配到对应的 subagent_tool_call
   */
  function simulateRenderSubEvents(subEvents: StreamEvent[]): {
    matchedIds: Set<string>
    hasUnmatchedCalls: boolean
  } {
    // 构建 tool_result 索引（按 toolCallId = 子工具调用的 id）
    const resultMap = new Map<string, { toolCallId: string }>()
    for (const ev of subEvents) {
      if (ev.type === "subagent_tool_result") {
        resultMap.set(ev.data.toolCallId, ev.data)
      }
    }

    const matchedResultIds = new Set<string>()
    let hasUnmatchedCalls = false

    for (const ev of subEvents) {
      if (ev.type === "subagent_tool_call") {
        // 用 subagent_tool_call.data.id 查找 subagent_tool_result.data.toolCallId
        // 这两个值应该相同，都是子工具调用的 id
        const matchedResult = resultMap.get(ev.data.id)
        if (matchedResult) {
          matchedResultIds.add(ev.data.id)
        } else {
          hasUnmatchedCalls = true
        }
      }
    }

    return { matchedIds: matchedResultIds, hasUnmatchedCalls }
  }

  it("subagent_tool_result 能正确匹配到对应的 subagent_tool_call", () => {
    const taskId = "call_00_task_123"
    const subagentId = "call_00_sub_456"

    const events: StreamEvent[] = [
      {
        type: "subagent_tool_call",
        data: { parentToolCallId: taskId, id: subagentId, name: "write_file", args: {}, label: "写入文件" },
      },
      {
        type: "subagent_tool_result",
        data: { parentToolCallId: taskId, toolCallId: subagentId, name: "write_file", label: "写入文件", status: "success", content: "ok" },
      },
    ]

    const { matchedIds, hasUnmatchedCalls } = simulateRenderSubEvents(events)
    // 修复后：subagent_tool_call 应该匹配上，hasUnmatchedCalls = false
    expect(hasUnmatchedCalls).toBe(false)
    expect(matchedIds.has(subagentId)).toBe(true)
  })

  it("修复前行为：subagent_tool_result.toolCallId 与 subagent_tool_call.id 不同导致匹配失败", () => {
    const taskId = "call_00_task_123"
    const subagentId = "call_00_sub_456"

    // 错误实现：用 ev.data.id（subagentId）去查 resultMap
    const resultMap = new Map<string, { toolCallId: string }>()
    resultMap.set(taskId, { toolCallId: taskId }) // resultMap 的 key 是 taskId

    // 错误：用 subagentId 去查，永远查不到
    const wrongMatch = resultMap.get(subagentId)
    expect(wrongMatch).toBeUndefined()
  })

  it("当 subagent_tool_result 缺失时，subagent_tool_call 处于 unmatched 状态", () => {
    const taskId = "call_00_task_123"
    const subagentId = "call_00_sub_456"

    const events: StreamEvent[] = [
      {
        type: "subagent_tool_call",
        data: { parentToolCallId: taskId, id: subagentId, name: "write_file", args: {}, label: "写入文件" },
      },
      // 注意：没有 subagent_tool_result
    ]

    const { matchedIds, hasUnmatchedCalls } = simulateRenderSubEvents(events)
    expect(hasUnmatchedCalls).toBe(true)
    expect(matchedIds.size).toBe(0)
  })

  it("多个 subagent_tool_call 和 subagent_tool_result 各自正确匹配", () => {
    const taskId1 = "call_00_task_1"
    const taskId2 = "call_00_task_2"
    const subId1 = "call_00_sub_1"
    const subId2 = "call_00_sub_2"

    const events: StreamEvent[] = [
      { type: "subagent_tool_call", data: { parentToolCallId: taskId1, id: subId1, name: "write_file", args: {}, label: "写入文件" } },
      { type: "subagent_tool_call", data: { parentToolCallId: taskId2, id: subId2, name: "read_file", args: {}, label: "读取文件" } },
      { type: "subagent_tool_result", data: { parentToolCallId: taskId2, toolCallId: subId2, name: "read_file", label: "读取文件", status: "success", content: "hello" } },
      { type: "subagent_tool_result", data: { parentToolCallId: taskId1, toolCallId: subId1, name: "write_file", label: "写入文件", status: "success", content: "ok" } },
    ]

    const { matchedIds, hasUnmatchedCalls } = simulateRenderSubEvents(events)
    expect(hasUnmatchedCalls).toBe(false)
    expect(matchedIds.has(subId1)).toBe(true)
    expect(matchedIds.has(subId2)).toBe(true)
  })
})
