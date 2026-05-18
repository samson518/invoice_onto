import React, { useState } from "react"
import { DownOutlined, UpOutlined } from "@ant-design/icons"
import { MarkdownContent } from "./MarkdownContent"
import { ToolCallBlock } from "./ToolCallBlock"
import { ThinkingBlock } from "./ThinkingBlock"
import type { StreamEvent, ToolCallInfo, ToolResultInfo } from "../../api/types"

interface SubAgentBlockProps {
  description: string
  isRunning: boolean
  result?: string
  subEvents?: StreamEvent[]
}

/** 格式化内容大小 */
function formatSize(content: string): string {
  const bytes = new Blob([content]).size
  if (bytes < 1024) return `${bytes} B`
  return `${(bytes / 1024).toFixed(1)} KB`
}

/** 渲染子 Agent 内嵌的工具调用事件 */
const renderSubEvents = (subEvents: StreamEvent[], subAgentIsRunning: boolean, isRunning: boolean): React.ReactNode[] => {
  // 构建 tool_result 索引
  const resultMap = new Map<string, ToolResultInfo>()
  for (const ev of subEvents) {
    if (ev.type === "subagent_tool_result") {
      resultMap.set(ev.data.toolCallId, ev.data)
    }
  }

  const matchedResultIds = new Set<string>()
  const elements: React.ReactNode[] = []

  for (let i = 0; i < subEvents.length; i++) {
    const ev = subEvents[i]

    if (ev.type === "subagent_tool_call") {
      const toolCall: ToolCallInfo = {
        id: ev.data.id,
        name: ev.data.name,
        args: ev.data.args,
        label: ev.data.label,
      }
      const matchedResult = resultMap.get(ev.data.id)
      if (matchedResult) matchedResultIds.add(matchedResult.toolCallId)

      elements.push(
        <ToolCallBlock
          key={`sub-tc-${i}`}
          toolCall={toolCall}
          toolResult={matchedResult}
        />
      )
    } else if (ev.type === "subagent_tool_result") {
      if (matchedResultIds.has(ev.data.toolCallId)) continue
      const syntheticToolCall: ToolCallInfo = {
        id: ev.data.toolCallId,
        name: ev.data.name,
        args: {},
        label: ev.data.label,
      }
      elements.push(
        <ToolCallBlock
          key={`sub-tr-${i}`}
          toolCall={syntheticToolCall}
          toolResult={ev.data}
        />
      )
    } else if (ev.type === "subagent_thinking") {
      elements.push(
        <ThinkingBlock
          key={`sub-think-${i}`}
          content={ev.data.content}
          isStreaming={subAgentIsRunning || isRunning}
        />
      )
    } else if (ev.type === "subagent_text") {
      elements.push(
        <div key={`sub-text-${i}`} style={{ padding: "4px 10px", fontSize: 13, lineHeight: 1.7 }}>
          <MarkdownContent content={ev.data.content} />
        </div>
      )
    }
  }

  return elements
}

export const SubAgentBlock: React.FC<SubAgentBlockProps> = ({
  description,
  isRunning: externalIsRunning,
  result,
  subEvents = [],
}) => {
  const [expanded, setExpanded] = useState(true)
  const hasSubEvents = subEvents.length > 0

  // 计算子 Agent 内部的运行状态
  const allToolCalls = subEvents.filter(e => e.type === "subagent_tool_call")
  const allResults = subEvents.filter(e => e.type === "subagent_tool_result")

  // 恢复模式检测：如果有 subEvents 但没有 isStreaming 标记，说明是历史消息恢复
  // 历史消息中，即使 tool_call 和 tool_result 数量不匹配，也应该认为是已完成状态
  // （因为如果是进行中的消息，会在流式更新时正确设置 isRunning）
  const isRecoveryMode = hasSubEvents && !externalIsRunning

  // 计算运行状态：
  // - 恢复模式：始终为 false（历史消息已完成）
  // - 流式模式：比较 tool_call 和 tool_result 数量
  const subAgentIsRunning = isRecoveryMode ? false : allToolCalls.length > allResults.length

  // 优先使用子 Agent 内部状态：有 subEvents 时说明是可追踪的子 Agent，应基于内部状态判断
  // 只有在没有 subEvents 时才回退到外部状态
  const isRunning = hasSubEvents ? subAgentIsRunning : externalIsRunning

  const subEventsElements = renderSubEvents(subEvents, subAgentIsRunning, isRunning)

  const truncatedDesc =
    description.length > 50 ? description.slice(0, 50) + "..." : description

  return (
    <div
      style={{
        background: "linear-gradient(135deg, #fff7e6, #fffbe6)",
        border: "1px solid #ffd591",
        borderRadius: 8,
        overflow: "hidden",
        marginTop: 6,
        marginBottom: 6,
      }}
    >
      {/* 头部 */}
      <div
        style={{
          padding: "6px 10px",
          display: "flex",
          alignItems: "center",
          gap: 5,
          fontSize: 11,
        }}
      >
        <span>🤖</span>
        <span style={{ fontWeight: 500, color: "#ad6800" }}>
          子 Agent: {truncatedDesc}
        </span>

        {/* 运行中闪烁指示 */}
        {isRunning && (
          <span style={{ marginLeft: "auto", display: "flex", alignItems: "center", gap: 3 }}>
            <span
              style={{
                display: "inline-block",
                width: 5,
                height: 5,
                borderRadius: "50%",
                background: "#fa8c16",
                animation: "blink 1s infinite",
              }}
            />
            <span style={{ fontSize: 10, color: "#fa8c16" }}>进行中</span>
          </span>
        )}

        {/* 完成态标记 */}
        {!isRunning && (
          <span style={{ marginLeft: "auto", display: "flex", alignItems: "center", gap: 3 }}>
            <span
              style={{
                display: "inline-block",
                width: 5,
                height: 5,
                borderRadius: "50%",
                background: "#52c41a",
              }}
            />
            <span style={{ fontSize: 10, color: "#52c41a" }}>已完成</span>
          </span>
        )}
      </div>

      {/* 子 Agent 实时工具调用事件 */}
      {hasSubEvents && (
        <div style={{ padding: "4px 10px" }}>
          {subEventsElements}
        </div>
      )}

      {/* 查看结果行 */}
      {!isRunning && result && (
        <div
          onClick={() => setExpanded(!expanded)}
          style={{
            padding: "4px 10px",
            borderTop: "1px solid #ffe7ba",
            fontSize: 10,
            color: "#999",
            cursor: "pointer",
            display: "flex",
            alignItems: "center",
            gap: 4,
            userSelect: "none",
          }}
        >
          {expanded ? (
            <DownOutlined style={{ fontSize: 8 }} />
          ) : (
            <UpOutlined style={{ fontSize: 8 }} />
          )}
          <span>查看结果 ({formatSize(result)})</span>
        </div>
      )}

      {/* 展开结果内容：使用 MarkdownContent 渲染 */}
      {!isRunning && result && (
        <div
          style={{
            maxHeight: expanded ? 5000 : 0,
            overflow: "hidden",
            transition: "max-height 0.3s ease",
          }}
        >
          <div
            style={{
              margin: "0 10px 8px 10px",
              background: "rgba(0,0,0,0.03)",
              borderRadius: 4,
              padding: "6px 8px",
              fontSize: 13,
              lineHeight: 1.7,
            }}
          >
            <MarkdownContent content={result} />
          </div>
        </div>
      )}
    </div>
  )
}
