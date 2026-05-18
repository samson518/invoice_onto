import React from "react"
import { Layout } from "antd"
import { ChatHeader } from "../Layout/ChatHeader"
import { MessageList } from "./MessageList"
import { InputArea } from "./InputArea"
import { WelcomeScreen } from "./WelcomeScreen"
import { useChatStore, useCurrentMessages } from "../../store/chatStore"
import { FilePanel } from "./FilePanel"
const { Content } = Layout

export const ChatPanel: React.FC = () => {
  const activeSessionId = useChatStore((s) => s.activeSessionId)
  const messages = useCurrentMessages()
  // 文件面板显隐状态
  const [showFilePanel, setShowFilePanel] = React.useState(false)
    // 切换文件面板
  const toggleFilePanel = () => setShowFilePanel((v) => !v)
  return (
    <Layout style={{ height: "100%" }}>
      <ChatHeader
          sessionId={activeSessionId}
          showFilePanel={showFilePanel}
          onToggleFilePanel={toggleFilePanel}
        />
        {/* 内容区 + 文件面板 水平排列 */}
        <div style={{ display: "flex", flex: 1, overflow: "hidden" }}>
          <Content
            style={{
              display: "flex",
              flexDirection: "column",
              overflow: "hidden",
              position: "relative",
              flex: 1,
            }}
          >
            {messages.length === 0 ? (
              <WelcomeScreen />
            ) : (
              <MessageList />
            )}
            <InputArea sessionId={activeSessionId} />
          </Content>
          <FilePanel
            messages={messages}
            threadId={activeSessionId || ""}
            visible={showFilePanel}
            onClose={() => setShowFilePanel(false)}
          />
        </div>
    </Layout>
  )
}
