import type { SSEEvent } from "./types"

/**
 * 创建 SSE 帧解析器。
 *
 * 后端发送的 SSE 格式为标准 `event: xxx\ndata: JSON\n\n`。
 * 由于网络传输可能将帧拆分到多个 chunk 中，解析器内部维护 buffer
 * 来拼接不完整的帧。
 */
export function createSSEParser() {
  let buffer = ""

  /**
   * 向解析器喂入一个 chunk，返回本批次解析出的完整事件。
   * 未完成的帧留在内部 buffer 中等待下次 feed。
   */
  function feed(chunk: string): SSEEvent[] {
    buffer += chunk
    const events: SSEEvent[] = []

    // 按 \n\n 分割提取完整帧
    while (true) {
      const delimiterIndex = buffer.indexOf("\n\n")
      if (delimiterIndex === -1) {
        // 没有完整帧，留在 buffer 中
        break
      }

      // 提取一个完整帧
      const rawFrame = buffer.slice(0, delimiterIndex)
      // 剩余部分放回 buffer
      buffer = buffer.slice(delimiterIndex + 2)

      // 解析帧内容
      const event = parseFrame(rawFrame)
      if (event !== null) {
        events.push(event)
      }
    }

    return events
  }

  return { feed }
}

/**
 * 解析单个 SSE 帧（不含末尾的 \n\n）。
 * 帧格式示例：
 *   event: text
 *   data: {"content":"hello"}
 *
 * 返回解析后的事件，或 null（解析失败时跳过）。
 */
function parseFrame(rawFrame: string): SSEEvent | null {
  let eventType = ""
  let dataLine = ""

  // 逐行解析
  for (const line of rawFrame.split("\n")) {
    if (line.startsWith("event: ")) {
      eventType = line.slice(7).trim()
    } else if (line.startsWith("data: ")) {
      dataLine = line.slice(6)
    }
  }

  // 必须有 event 类型
  if (!eventType) {
    return null
  }

  // 解析 JSON data
  let data: Record<string, unknown>
  try {
    data = JSON.parse(dataLine) as Record<string, unknown>
  } catch {
    console.warn(`[SSEParser] JSON 解析失败，跳过帧: event=${eventType}, data=${dataLine}`)
    return null
  }

  // 根据事件类型转换为前端 SSEEvent
  switch (eventType) {
    case "thinking":
      return { type: "thinking", content: (data.content as string) ?? "" }
    case "text":
      return { type: "text", content: (data.content as string) ?? "" }
    case "tool_call":
      return {
        type: "tool_call",
        id: (data.id as string) ?? "",
        name: (data.name as string) ?? "",
        args: (data.args as Record<string, unknown>) ?? {},
        label: (data.label as string) ?? "",
      }
    case "tool_result": {
      // 后端字段 tool_call_id 转为前端驼峰格式（但 SSEEvent 中仍为 tool_call_id）
      return {
        type: "tool_result",
        tool_call_id: (data.tool_call_id as string) ?? "",
        name: (data.name as string) ?? "",
        label: (data.label as string) ?? "",
        status: (data.status as string) ?? "",
        content: (data.content as string) ?? "",
      }
    }
    case "subagent_tool_call":
      return {
        type: "subagent_tool_call",
        parent_tool_call_id: (data.parent_tool_call_id as string) ?? "",
        id: (data.id as string) ?? "",
        name: (data.name as string) ?? "",
        args: (data.args as Record<string, unknown>) ?? {},
        label: (data.label as string) ?? "",
      }
    case "subagent_tool_result":
      return {
        type: "subagent_tool_result",
        parent_tool_call_id: (data.parent_tool_call_id as string) ?? "",
        tool_call_id: (data.tool_call_id as string) ?? "",
        name: (data.name as string) ?? "",
        label: (data.label as string) ?? "",
        status: (data.status as string) ?? "",
        content: (data.content as string) ?? "",
      }
    case "subagent_thinking":
      return {
        type: "subagent_thinking",
        parent_tool_call_id: (data.parent_tool_call_id as string) ?? "",
        content: (data.content as string) ?? "",
      }
    case "subagent_text":
      return {
        type: "subagent_text",
        parent_tool_call_id: (data.parent_tool_call_id as string) ?? "",
        content: (data.content as string) ?? "",
      }
    case "skill_used":
      return {
        type: "skill_used",
        name: (data.name as string) ?? "",
        description: (data.description as string) ?? "",
      }
    case "done":
      return { type: "done" }
    default:
      console.warn(`[SSEParser] 未知事件类型: ${eventType}`)
      return null
  }
}
