import React, { useEffect, useRef } from "react"
import { Layout } from "antd"
import { Sidebar } from "./Sidebar"
import { ChatPanel } from "../Chat/ChatPanel"
import { useSessionStore } from "../../store/sessionStore"
import { useChatStore } from "../../store/chatStore"

const { Sider, Content } = Layout

export const AppLayout: React.FC = () => {
  const [collapsed, setCollapsed] = React.useState(false)
  const [initialized, setInitialized] = React.useState(false)
  const containerRef = useRef<HTMLDivElement>(null)
  
  const loadSessions = useSessionStore((s) => s.loadSessions)
  const switchSession = useChatStore((s) => s.switchSession)

  useEffect(() => {
    loadSessions().then((sessions) => {
      if (sessions.length > 0) {
        switchSession(sessions[0].id)
      }
      setInitialized(true)
    })
  }, [])

  if (!initialized) {
    return <Layout style={{ height: "100vh" }} />
  }

  return (
    <Layout style={{ height: "100vh", overflow: "hidden" }} ref={containerRef}>
      {/* 左侧边栏 */}
      <Sider
        width="240px"
        collapsedWidth={80}
        collapsed={collapsed}
        trigger={null}
        style={{
          borderRight: "1px solid rgba(255,255,255,0.06)",
          flexShrink: 0,
        }}
      >
        <Sidebar
          collapsed={collapsed}
          onToggle={() => setCollapsed((c) => !c)}
        />
      </Sider>

      {/* 主内容区 */}
      <Content
        style={{
          display: "flex",
          flexDirection: "column",
          overflow: "hidden",
          flex: 1,
        }}
      >
        <div style={{ flex: 1, overflow: "hidden" }}>
          <ChatPanel />
        </div>
      </Content>
    </Layout>
  )
}