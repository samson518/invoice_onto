/**
 * fileExtractor 子 Agent 文件提取测试
 *
 * 验证 extractFiles 能从 subagent_tool_call / subagent_tool_result 事件中
 * 正确提取 write_file / edit_file 文件信息。
 */
import { describe, it, expect } from "vitest"
import { extractFiles } from "../fileExtractor"
import type { ChatMessage, StreamEvent } from "../../api/types"

function makeAssistantMessage(events: StreamEvent[]): ChatMessage {
  return {
    id: "msg-1",
    role: "assistant",
    content: "",
    timestamp: Date.now(),
    events,
  }
}

describe("extractFiles — 子 Agent 文件提取", () => {
  it("从 subagent_tool_call/result 中提取 write_file 文件", () => {
    const messages: ChatMessage[] = [
      makeAssistantMessage([
        {
          type: "subagent_tool_call",
          data: {
            parentToolCallId: "task_tc_1",
            id: "sub_wf_1",
            name: "write_file",
            args: { file_path: "/workspace/report.csv", content: "姓名,金额" },
            label: "写入文件",
          },
        },
        {
          type: "subagent_tool_result",
          data: {
            parentToolCallId: "task_tc_1",
            toolCallId: "sub_wf_1",
            name: "write_file",
            label: "写入文件",
            status: "success",
            content: "写入成功",
          },
        },
      ]),
    ]

    const files = extractFiles(messages)
    expect(files).toHaveLength(1)
    expect(files[0].fileName).toBe("report.csv")
    expect(files[0].filePath).toBe("/workspace/report.csv")
    expect(files[0].content).toBe("写入成功")
  })

  it("同时处理主 Agent 和子 Agent 的文件事件", () => {
    const messages: ChatMessage[] = [
      makeAssistantMessage([
        // 主 Agent 写文件
        {
          type: "tool_call",
          data: {
            id: "main_wf",
            name: "write_file",
            args: { file_path: "/workspace/main.txt", content: "主文件" },
            label: "写入文件",
          },
        },
        {
          type: "tool_result",
          data: {
            toolCallId: "main_wf",
            name: "write_file",
            label: "写入文件",
            status: "success",
            content: "ok",
          },
        },
        // 子 Agent 写文件
        {
          type: "subagent_tool_call",
          data: {
            parentToolCallId: "task_tc",
            id: "sub_wf",
            name: "write_file",
            args: { file_path: "/workspace/sub.txt", content: "子文件" },
            label: "写入文件",
          },
        },
        {
          type: "subagent_tool_result",
          data: {
            parentToolCallId: "task_tc",
            toolCallId: "sub_wf",
            name: "write_file",
            label: "写入文件",
            status: "success",
            content: "子文件ok",
          },
        },
      ]),
    ]

    const files = extractFiles(messages)
    expect(files).toHaveLength(2)
    const paths = files.map((f) => f.filePath)
    expect(paths).toContain("/workspace/main.txt")
    expect(paths).toContain("/workspace/sub.txt")
  })

  it("子 Agent 非 write_file/edit_file 事件不产生文件条目", () => {
    const messages: ChatMessage[] = [
      makeAssistantMessage([
        {
          type: "subagent_tool_call",
          data: {
            parentToolCallId: "task_tc",
            id: "sub_ex",
            name: "execute",
            args: { command: "ls" },
            label: "执行命令",
          },
        },
        {
          type: "subagent_tool_result",
          data: {
            parentToolCallId: "task_tc",
            toolCallId: "sub_ex",
            name: "execute",
            label: "执行命令",
            status: "success",
            content: "file1.csv",
          },
        },
      ]),
    ]

    const files = extractFiles(messages)
    expect(files).toHaveLength(0)
  })

  it("edit_file 子 Agent 事件也能提取", () => {
    const messages: ChatMessage[] = [
      makeAssistantMessage([
        {
          type: "subagent_tool_call",
          data: {
            parentToolCallId: "task_tc",
            id: "sub_ef",
            name: "edit_file",
            args: { file_path: "/workspace/data.csv", old_string: "x", new_string: "y" },
            label: "编辑文件",
          },
        },
        {
          type: "subagent_tool_result",
          data: {
            parentToolCallId: "task_tc",
            toolCallId: "sub_ef",
            name: "edit_file",
            label: "编辑文件",
            status: "success",
            content: "编辑成功",
          },
        },
      ]),
    ]

    const files = extractFiles(messages)
    expect(files).toHaveLength(1)
    expect(files[0].fileName).toBe("data.csv")
    expect(files[0].content).toBe("编辑成功")
  })
})
