import React, { useRef, useEffect } from "react"
import { useCurrentMessages } from "../../store/chatStore"
import { MessageBubble } from "./MessageBubble"

export const MessageList: React.FC = () => {
  const messages = useCurrentMessages()
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" })
  }, [messages])

  return (
    <div
      style={{
        flex: 1,
        overflow: "auto",
        padding: "24px 32px",
        width: "100%",
        minWidth: 0,
      }}
    >
      {messages.map((msg, idx) => (
        <MessageBubble key={msg.id} message={msg} isLast={idx === messages.length - 1} />
      ))}
      <div ref={bottomRef} />
    </div>
  )
}
