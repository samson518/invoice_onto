import React, { useState } from "react"
import { Button, Input } from "antd"
import { SendOutlined, StopOutlined } from "@ant-design/icons"
import { useChatStore } from "../../store/chatStore"

const { TextArea } = Input

interface InputAreaProps {
  sessionId: string | null
}

export const InputArea: React.FC<InputAreaProps> = ({ sessionId }) => {
  const [text, setText] = useState("")
  const { isLoading, sendMessage, stopStreaming } = useChatStore()

  const handleSend = () => {
    const trimmed = text.trim()
    if (!trimmed || isLoading || !sessionId) return
    setText("")
    sendMessage(trimmed, sessionId)
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  return (
    <div
      style={{
        padding: "16px 24px",
        borderTop: "1px solid rgba(0,0,0,0.06)",
        display: "flex",
        gap: 12,
        alignItems: "flex-end",
        flexShrink: 0,
      }}
    >
      <TextArea
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={handleKeyDown}
        placeholder="输入消息，Enter 发送，Shift+Enter 换行..."
        autoSize={{ minRows: 1, maxRows: 6 }}
        style={{ flex: 1, borderRadius: 8, resize: "none" }}
        disabled={isLoading}
      />
      {isLoading ? (
        <Button
          type="primary"
          danger
          icon={<StopOutlined />}
          onClick={stopStreaming}
          style={{ borderRadius: 8, height: 40, width: 40 }}
        />
      ) : (
        <Button
          type="primary"
          icon={<SendOutlined />}
          onClick={handleSend}
          disabled={!text.trim() || !sessionId}
          style={{ borderRadius: 8, height: 40, width: 40 }}
        />
      )}
    </div>
  )
}
