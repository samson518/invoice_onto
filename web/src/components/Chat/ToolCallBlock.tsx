import React, { useState } from "react"
import { Spin } from "antd"
import {
  DownOutlined,
  UpOutlined,
  CheckCircleFilled,
  CloseCircleFilled,
  LoadingOutlined,
} from "@ant-design/icons"
import type { ToolCallInfo, ToolResultInfo } from "../../api/types"
import { getToolSummary, TOOL_ICONS } from "../../utils/toolLabels"

interface ToolCallBlockProps {
  toolCall: ToolCallInfo
  toolResult?: ToolResultInfo
  isStreaming?: boolean
}

/** 格式化内容大小 */
function formatSize(content: string): string {
  const bytes = new Blob([content]).size
  if (bytes < 1024) return `${bytes} B`
  return `${(bytes / 1024).toFixed(1)} KB`
}

export const ToolCallBlock: React.FC<ToolCallBlockProps> = ({
  toolCall,
  toolResult,
}) => {
  const [expanded, setExpanded] = useState(false)

  const summary = getToolSummary(toolCall.name, toolCall.args)
  const icon = TOOL_ICONS[toolCall.name] || "🔧"

  // 状态渲染
  const renderStatus = () => {
    if (toolResult) {
      return toolResult.status === "success" ? (
        <span style={{ display: "flex", alignItems: "center", gap: 3 }}>
          <CheckCircleFilled style={{ color: "#52c41a", fontSize: 12 }} />
          <span style={{ color: "#52c41a", fontSize: 10 }}>成功</span>
        </span>
      ) : (
        <span style={{ display: "flex", alignItems: "center", gap: 3 }}>
          <CloseCircleFilled style={{ color: "#ff4d4f", fontSize: 12 }} />
          <span style={{ color: "#ff4d4f", fontSize: 10 }}>失败</span>
        </span>
      )
    }
    return (
      <Spin
        indicator={<LoadingOutlined style={{ fontSize: 12 }} spin />}
        size="small"
      />
    )
  }

  return (
    <div
      style={{
        background: "rgba(0,0,0,0.02)",
        border: "1px solid #f0f0f0",
        borderRadius: 8,
        overflow: "hidden",
        marginTop: 6,
        marginBottom: 6,
      }}
    >
      {/* 头部行 */}
      <div
        style={{
          padding: "6px 10px",
          display: "flex",
          alignItems: "center",
          gap: 5,
          fontSize: 11,
        }}
      >
        {/* 状态图标（左） */}
        <span style={{ fontSize: 12 }}>
          {toolResult?.status === "success" ? (
            <CheckCircleFilled style={{ color: "#52c41a" }} />
          ) : toolResult?.status === "error" ? (
            <CloseCircleFilled style={{ color: "#ff4d4f" }} />
          ) : (
            <Spin indicator={<LoadingOutlined style={{ fontSize: 12 }} spin />} size="small" />
          )}
        </span>

        {/* 工具 emoji + 中文名 */}
        <span style={{ fontWeight: 500, color: "#333" }}>
          {icon} {toolCall.label}
        </span>

        {/* 参数摘要 */}
        {summary && (
          <span style={{ color: "#bbb", fontSize: 10, marginLeft: 4, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
            {summary}
          </span>
        )}

        {/* 右侧状态文字 */}
        <span style={{ marginLeft: "auto" }}>
          {renderStatus()}
        </span>
      </div>

      {/* 查看结果行（有结果时显示） */}
      {toolResult && (
        <div
          onClick={() => setExpanded(!expanded)}
          style={{
            padding: "4px 10px",
            borderTop: "1px solid #f0f0f0",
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
          <span>查看结果 ({formatSize(toolResult.content)})</span>
        </div>
      )}

      {/* 展开区域 */}
      <div
        style={{
          maxHeight: expanded ? 2000 : 0,
          overflow: "hidden",
          transition: "max-height 0.3s ease",
        }}
      >
        <div style={{ padding: "0 10px 8px 10px" }}>
          {/* 完整参数 */}
          <div
            style={{
              background: "rgba(0,0,0,0.03)",
              borderRadius: 4,
              padding: "6px 8px",
              fontSize: 11,
              fontFamily: "monospace",
              color: "#555",
              whiteSpace: "pre-wrap",
              wordBreak: "break-word",
              lineHeight: 1.5,
              marginBottom: toolResult ? 6 : 0,
            }}
          >
            {JSON.stringify(toolCall.args, null, 2)}
          </div>

          {/* 工具执行结果 */}
          {toolResult && (
            <div
              style={{
                background:
                  toolResult.status === "success"
                    ? "rgba(82,196,26,0.06)"
                    : "rgba(255,77,79,0.06)",
                borderLeft: `3px solid ${toolResult.status === "success" ? "#52c41a" : "#ff4d4f"}`,
                borderRadius: 4,
                padding: "6px 8px",
                fontSize: 11,
                color: "#555",
                whiteSpace: "pre-wrap",
                wordBreak: "break-word",
                lineHeight: 1.5,
              }}
            >
              {toolResult.content}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
