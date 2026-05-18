import type { ChatMessage } from "../api/types"

export interface FileInfo {
  fileName: string
  filePath: string
  content: string
  timestamp: number
}

function basename(filePath: string): string {
  const parts = filePath.replace(/\\/g, "/").split("/")
  return parts[parts.length - 1] || filePath
}

/**
 * 从消息列表中提取去重后的文件列表。
 * 同一 file_path 只保留最后一次操作（write_file / edit_file）。
 * 同时处理主 Agent 和子 Agent 的文件操作事件。
 */
export function extractFiles(messages: ChatMessage[]): FileInfo[] {
  const fileMap = new Map<string, FileInfo>()

  for (const msg of messages) {
    const events = msg.events
    if (!events || events.length === 0) continue

    const toolCallMap = new Map<
      string,
      { name: string; args: Record<string, unknown> }
    >()
    for (const ev of events) {
      if (ev.type === "tool_call") {
        toolCallMap.set(ev.data.id, {
          name: ev.data.name,
          args: ev.data.args,
        })
      } else if (ev.type === "subagent_tool_call") {
        toolCallMap.set(ev.data.id, {
          name: ev.data.name,
          args: ev.data.args,
        })
      }
    }

    for (const ev of events) {
      if (ev.type === "tool_result") {
        const { name, toolCallId, content } = ev.data
        if (name !== "write_file" && name !== "edit_file") continue

        const callInfo = toolCallMap.get(toolCallId)
        const filePath = (callInfo?.args?.file_path as string) || ""
        const fileName = filePath ? basename(filePath) : ""

        fileMap.set(filePath, {
          fileName,
          filePath,
          content,
          timestamp: msg.timestamp,
        })
      } else if (ev.type === "subagent_tool_result") {
        const { name, toolCallId, content } = ev.data
        if (name !== "write_file" && name !== "edit_file") continue

        const callInfo = toolCallMap.get(toolCallId)
        const filePath = (callInfo?.args?.file_path as string) || ""
        const fileName = filePath ? basename(filePath) : ""

        fileMap.set(filePath, {
          fileName,
          filePath,
          content,
          timestamp: msg.timestamp,
        })
      }
    }
  }

  return Array.from(fileMap.values())
}
