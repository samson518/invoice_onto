import React from "react"
import { Spin } from "antd"
import { LoadingOutlined } from "@ant-design/icons"
import type { ChatMessage, StreamEvent, ToolCallInfo, ToolResultInfo } from "../../api/types"
import { parseContent } from "../../utils/chartParser"
import { MarkdownContent } from "./MarkdownContent"
import { ChartBlock } from "./ChartBlock"
import { ThinkingBlock } from "./ThinkingBlock"
import { ToolCallBlock } from "./ToolCallBlock"
import { SkillIndicator } from "./SkillIndicator"
import { SubAgentBlock } from "./SubAgentBlock"

interface AssistantBubbleProps {
  message: ChatMessage
  isLast: boolean
}

/**
 * 渲染增强事件段
 * 遍历 message.events 数组，按事件类型分发到对应增强组件
 * subagent_tool_call/result 事件按 parentToolCallId 分组传给对应 SubAgentBlock
 */
const renderEvents = (message: ChatMessage): React.ReactNode[] => {
  const events = message.events
  if (!events || events.length === 0) return []

  // 构建 tool_result 索引，方便按 toolCallId 快速查找
  const resultMap = new Map<string, ToolResultInfo>()
  for (const event of events) {
    if (event.type === "tool_result") {
      resultMap.set(event.data.toolCallId, event.data)
    }
  }

  // 按 parentToolCallId 分组子 Agent 事件
  const subEventsByParent = new Map<string, StreamEvent[]>()
  for (const event of events) {
    if (
      event.type === "subagent_tool_call" ||
      event.type === "subagent_tool_result" ||
      event.type === "subagent_thinking" ||
      event.type === "subagent_text"
    ) {
      const parentId = event.data.parentToolCallId
      if (!subEventsByParent.has(parentId)) {
        subEventsByParent.set(parentId, [])
      }
      subEventsByParent.get(parentId)!.push(event)
    }
  }

  // 记录已被 tool_call 匹配过的 tool_result id，避免重复渲染
  const matchedResultIds = new Set<string>()

  const elements: React.ReactNode[] = []

  for (let i = 0; i < events.length; i++) {
    const event = events[i]

    switch (event.type) {
      case "thinking": {
        elements.push(
          <ThinkingBlock
            key={`thinking-${i}`}
            content={event.data.content}
            isStreaming={message.isStreaming}
          />
        )
        break
      }

      case "tool_call": {
        const toolCall = event.data
        // 查找匹配的 tool_result
        const matchedResult = resultMap.get(toolCall.id)
        const hasMatchedResult = !!matchedResult
        if (matchedResult) {
          matchedResultIds.add(matchedResult.toolCallId)
        }

        // task 工具使用 SubAgentBlock 渲染
        if (toolCall.name === "task") {
          // 从 args 中提取描述信息
          const description =
            (toolCall.args.description as string) ||
            (Array.isArray(toolCall.args.messages) && toolCall.args.messages[0]
              ? (toolCall.args.messages[0] as { content?: string }).content
              : undefined) ||
            ""

          // 获取该 task 的子 Agent 事件
          const subEvents = subEventsByParent.get(toolCall.id) ?? []

          elements.push(
            <SubAgentBlock
              key={`subagent-${i}`}
              description={description}
              isRunning={!hasMatchedResult}
              result={matchedResult?.content}
              subEvents={subEvents}
            />
          )
        } else {
          // 普通工具调用使用 ToolCallBlock 渲染
          elements.push(
            <ToolCallBlock
              key={`toolcall-${i}`}
              toolCall={toolCall}
              toolResult={matchedResult}
              isStreaming={!hasMatchedResult && !!message.isStreaming}
            />
          )
        }
        break
      }

      case "tool_result": {
        // 只渲染未被 tool_call 匹配的独立 tool_result
        if (matchedResultIds.has(event.data.toolCallId)) {
          break
        }

        // 构造一个简化的 ToolCallInfo，用于渲染独立的 tool_result
        const syntheticToolCall: ToolCallInfo = {
          id: event.data.toolCallId,
          name: event.data.name,
          args: {},
          label: event.data.label,
        }

        elements.push(
          <ToolCallBlock
            key={`toolresult-${i}`}
            toolCall={syntheticToolCall}
            toolResult={event.data}
            isStreaming={false}
          />
        )
        break
      }

      // subagent 事件已通过 subEventsByParent 分组给 SubAgentBlock，不独立渲染
      case "subagent_tool_call":
      case "subagent_tool_result":
      case "subagent_thinking":
      case "subagent_text":
        break

      case "skill_used": {
        elements.push(
          <SkillIndicator
            key={`skill-${i}`}
            name={event.data.name}
            description={event.data.description}
          />
        )
        break
      }

      default:
        break
    }
  }

  return elements
}

export const AssistantBubble: React.FC<AssistantBubbleProps> = ({ message }) => {
  const segments = parseContent(message.content, !!message.isStreaming)
  const isEmpty = message.content === "" && message.isStreaming
  // 有增强事件时，即使 content 为空也不算"完全空"，因为 events 有内容可渲染
  const hasEvents = !!message.events && message.events.length > 0

  return (
    <div
      style={{
        minWidth: 300,
        width: "95%",
        background: "rgba(0,0,0,0.03)",
        padding: "12px 16px",
        borderRadius: "12px 12px 12px 2px",
        fontSize: 14,
        lineHeight: 1.7,
        boxSizing: "border-box",
      }}
    >
      {/* 完全空且无事件时显示加载动画 */}
      {isEmpty && !hasEvents ? (
        <Spin indicator={<LoadingOutlined style={{ fontSize: 18 }} spin />} />
      ) : (
        <>
          {/* 增强段：渲染事件流（thinking、tool_call、skill 等） */}
          {renderEvents(message)}

          {/* 文本段：解析 content 中的文本和图表 */}
          {segments.map((seg, idx) => {
            switch (seg.type) {
              case "text":
                return <MarkdownContent key={`text-${idx}`} content={seg.content} />
              case "chart":
                return <ChartBlock key={`chart-${seg.index}`} config={seg.config} />
              case "chart_incomplete":
                return (
                  <div
                    key={`chart-${seg.index}`}
                    style={{
                      display: "flex",
                      justifyContent: "center",
                      padding: "24px 0",
                    }}
                  >
                    <Spin tip="图表加载中..." />
                  </div>
                )
              default:
                return null
            }
          })}
        </>
      )}
      {/* streaming 光标：仅在文本段存在内容时显示 */}
      {!isEmpty && message.isStreaming && segments.length > 0 && (
        <span className="streaming-cursor">▎</span>
      )}
    </div>
  )
}
