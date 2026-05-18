import { describe, it, expect } from "vitest"
import { createSSEParser } from "../sse-parser"

describe("SSE 帧解析器", () => {
  it("test_single_complete_frame — 单个完整帧正确解析", () => {
    const parser = createSSEParser()
    const events = parser.feed('event: text\ndata: {"content":"hello"}\n\n')

    expect(events).toHaveLength(1)
    expect(events[0]).toEqual({ type: "text", content: "hello" })
  })

  it("test_frame_split_across_chunks — 帧跨两个 chunk 拆分后正确解析", () => {
    const parser = createSSEParser()

    // 第一次 feed：不完整
    const result1 = parser.feed('event: text\ndata: ')
    expect(result1).toHaveLength(0)

    // 第二次 feed：补全剩余部分
    const result2 = parser.feed('{"content":"hello"}\n\n')
    expect(result2).toHaveLength(1)
    expect(result2[0]).toEqual({ type: "text", content: "hello" })
  })

  it("test_multiple_frames_in_one_chunk — 一个 chunk 包含两个帧", () => {
    const parser = createSSEParser()
    const chunk =
      'event: text\ndata: {"content":"first"}\n\n' +
      'event: thinking\ndata: {"content":"思考中"}\n\n'

    const events = parser.feed(chunk)

    expect(events).toHaveLength(2)
    expect(events[0]).toEqual({ type: "text", content: "first" })
    expect(events[1]).toEqual({ type: "thinking", content: "思考中" })
  })

  it("test_incomplete_frame_buffered — 不完整帧留在 buffer 中", () => {
    const parser = createSSEParser()

    // 只有 event 行，没有 data 和结束符
    const result = parser.feed("event: text\n")
    expect(result).toHaveLength(0)
  })

  it("test_malformed_json_skipped — JSON 格式错误时跳过帧不崩溃", () => {
    const parser = createSSEParser()
    const events = parser.feed("event: text\ndata: {invalid}\n\n")

    // JSON 解析失败，返回空数组（不崩溃）
    expect(events).toHaveLength(0)
  })

  it("test_empty_data — done 事件空 data 正确解析", () => {
    const parser = createSSEParser()
    const events = parser.feed("event: done\ndata: {}\n\n")

    expect(events).toHaveLength(1)
    expect(events[0]).toEqual({ type: "done" })
  })

  // ---- subagent_tool_call / subagent_tool_result 事件解析 ----

  it("test_subagent_tool_call — 解析 subagent_tool_call 事件", () => {
    const parser = createSSEParser()
    const events = parser.feed(
      'event: subagent_tool_call\ndata: {"parent_tool_call_id":"task_1","id":"sub_1","name":"write_file","args":{"file_path":"/tmp/report.csv"},"label":"写入文件"}\n\n',
    )

    expect(events).toHaveLength(1)
    expect(events[0]).toEqual({
      type: "subagent_tool_call",
      parent_tool_call_id: "task_1",
      id: "sub_1",
      name: "write_file",
      args: { file_path: "/tmp/report.csv" },
      label: "写入文件",
    })
  })

  it("test_subagent_tool_result — 解析 subagent_tool_result 事件", () => {
    const parser = createSSEParser()
    const events = parser.feed(
      'event: subagent_tool_result\ndata: {"parent_tool_call_id":"task_1","tool_call_id":"sub_1","name":"write_file","label":"写入文件","status":"success","content":"文件已写入"}\n\n',
    )

    expect(events).toHaveLength(1)
    expect(events[0]).toEqual({
      type: "subagent_tool_result",
      parent_tool_call_id: "task_1",
      tool_call_id: "sub_1",
      name: "write_file",
      label: "写入文件",
      status: "success",
      content: "文件已写入",
    })
  })

  it("test_subagent_and_main_events_mixed — 主 Agent 和子 Agent 事件交错解析", () => {
    const parser = createSSEParser()
    const chunk =
      'event: tool_call\ndata: {"id":"task_1","name":"task","args":{"description":"分析数据"},"label":"启动子 Agent"}\n\n' +
      'event: subagent_tool_call\ndata: {"parent_tool_call_id":"task_1","id":"sub_1","name":"execute","args":{"command":"ls"},"label":"执行命令"}\n\n' +
      'event: subagent_tool_result\ndata: {"parent_tool_call_id":"task_1","tool_call_id":"sub_1","name":"execute","label":"执行命令","status":"success","content":"file1.csv"}\n\n' +
      'event: tool_result\ndata: {"tool_call_id":"task_1","name":"task","label":"启动子 Agent","status":"success","content":"分析完成"}\n\n'

    const events = parser.feed(chunk)

    expect(events).toHaveLength(4)
    expect(events[0].type).toBe("tool_call")
    expect(events[1].type).toBe("subagent_tool_call")
    expect(events[2].type).toBe("subagent_tool_result")
    expect(events[3].type).toBe("tool_result")
  })
})
