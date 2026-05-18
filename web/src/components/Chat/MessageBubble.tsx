import React from "react"
import { Avatar } from "antd"
import { UserOutlined, BulbOutlined } from "@ant-design/icons"
import type { ChatMessage } from "../../api/types"
import { AssistantBubble } from "./AssistantBubble"

interface MessageBubbleProps {
  message: ChatMessage
  isLast: boolean
}

export const MessageBubble: React.FC<MessageBubbleProps> = ({ message, isLast }) => {
  if (message.role === "user") {
    return (
      <div
        style={{
          display: "flex",
          justifyContent: "flex-end",
          marginBottom: 16,
          gap: 12,
        }}
      >
        <div
          style={{
            minWidth: 60,
            maxWidth: "85%",
            background: "#1677ff",
            color: "#fff",
            padding: "10px 16px",
            borderRadius: "12px 12px 2px 12px",
            fontSize: 14,
            lineHeight: 1.7,
            whiteSpace: "pre-wrap",
          }}
        >
          {message.content}
        </div>
        <Avatar
          size={36}
          icon={<UserOutlined />}
          style={{ background: "#1677ff", flexShrink: 0 }}
        />
      </div>
    )
  }

  return (
    <div
      style={{
        display: "flex",
        marginBottom: 16,
        gap: 12,
      }}
    >
      <Avatar
        size={36}
        icon={<BulbOutlined />}
        style={{ background: "linear-gradient(135deg, #1677ff, #722ed1)", flexShrink: 0 }}
      />
      <AssistantBubble message={message} isLast={isLast} />
    </div>
  )
}
