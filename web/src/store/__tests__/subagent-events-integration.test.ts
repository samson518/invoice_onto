/**
 * SubAgent 事件集成测试 - 验证事件存储和匹配
 */
import { describe, it, expect } from "vitest"
import type { StreamEvent } from "../../api/types"

describe("SubAgent 事件集成测试", () => {
  it("模拟 SubAgentBlock 的 renderSubEvents 匹配逻辑", () => {
    // 模拟真实的 subEvents 数据
    const subEvents: StreamEvent[] = [
      {
        type: "subagent_tool_call",
        data: {
          parentToolCallId: "task_123",
          id: "write_abc",
          name: "write_file",
          args: { file_path: "/test.txt", content: "hello" },
          label: "写入文件",
        },
      },
      {
        type: "subagent_tool_call",
        data: {
          parentToolCallId: "task_123",
          id: "read_def",
          name: "read_file",
          args: { file_path: "/test.txt" },
          label: "读取文件",
        },
      },
      {
        type: "subagent_tool_result",
        data: {
          parentToolCallId: "task_123",
          toolCallId: "write_abc",
          name: "write_file",
          label: "写入文件",
          status: "success",
          content: "写入成功",
        },
      },
      {
        type: "subagent_tool_result",
        data: {
          parentToolCallId: "task_123",
          toolCallId: "read_def",
          name: "read_file",
          label: "读取文件",
          status: "success",
          content: "文件内容",
        },
      },
    ]

    // 构建 tool_result 索引
    const resultMap = new Map<string, { toolCallId: string }>()
    for (const ev of subEvents) {
      if (ev.type === "subagent_tool_result") {
        resultMap.set(ev.data.toolCallId, ev.data)
      }
    }

    console.log("resultMap keys:", Array.from(resultMap.keys()))
    // 应该是: ["write_abc", "read_def"]

    const matchedResultIds = new Set<string>()
    const unmatched: string[] = []

    for (const ev of subEvents) {
      if (ev.type === "subagent_tool_call") {
        const matchedResult = resultMap.get(ev.data.id)
        console.log(`查找 tool_call id=${ev.data.id}, matched=${!!matchedResult}`)
        if (matchedResult) {
          matchedResultIds.add(ev.data.id)
        } else {
          unmatched.push(ev.data.id)
        }
      }
    }

    console.log("matched:", matchedResultIds)
    console.log("unmatched:", unmatched)

    // 验证所有 tool_call 都匹配上了
    expect(matchedResultIds.size).toBe(2)
    expect(matchedResultIds.has("write_abc")).toBe(true)
    expect(matchedResultIds.has("read_def")).toBe(true)
    expect(unmatched.length).toBe(0)
  })
})
