import React, { useState } from "react"
import { DownOutlined, UpOutlined } from "@ant-design/icons"

interface ThinkingBlockProps {
  content: string
  isStreaming?: boolean
}

export const ThinkingBlock: React.FC<ThinkingBlockProps> = ({
  content,
  isStreaming,
}) => {
  const [expanded, setExpanded] = useState(false)

  return (
    <div
      style={{
        background: "linear-gradient(135deg, #e6f7ff, #f0f5ff)",
        border: "1px solid #91caff",
        borderRadius: 8,
        overflow: "hidden",
        marginTop: 6,
        marginBottom: 6,
      }}
    >
      {/* 头部：可点击展开/折叠 */}
      <div
        onClick={() => setExpanded(!expanded)}
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          padding: "6px 10px",
          cursor: "pointer",
          userSelect: "none",
          fontSize: 11,
          color: "#1677ff",
          fontWeight: 500,
        }}
      >
        <span style={{ display: "flex", alignItems: "center", gap: 4 }}>
          {expanded ? (
            <DownOutlined style={{ fontSize: 9 }} />
          ) : (
            <UpOutlined style={{ fontSize: 9 }} />
          )}
          <span>💭 思考过程</span>
          {isStreaming && (
            <span
              className="streaming-cursor"
              style={{ marginLeft: 4, color: "#1677ff" }}
            >
              ▎
            </span>
          )}
        </span>
      </div>

      {/* 展开内容：思考文本 */}
      <div
        style={{
          maxHeight: expanded ? 2000 : 0,
          overflow: "hidden",
          transition: "max-height 0.3s ease",
        }}
      >
        <div
          style={{
            padding: "0 10px 8px 10px",
            borderTop: "1px solid #d6e4ff",
            fontSize: 10,
            lineHeight: 1.5,
            color: "#888",
            whiteSpace: "pre-wrap",
            wordBreak: "break-word",
          }}
        >
          {content}
        </div>
      </div>
    </div>
  )
}
