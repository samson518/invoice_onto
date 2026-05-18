import React, { useEffect, useRef } from "react"
import { Layout, Tabs } from "antd"
import { Sidebar } from "./Sidebar"
import Dashboard from "../Dashboard"
import { ChatPanel } from "../Chat/ChatPanel"
import { useSessionStore } from "../../store/sessionStore"
import { useChatStore } from "../../store/chatStore"
import { TabContext } from "../../context/TabContext"

const { Sider, Content } = Layout

export const AppLayout: React.FC = () => {
  const [collapsed, setCollapsed] = React.useState(false)
  const [initialized, setInitialized] = React.useState(false)
  const [activeTab, setActiveTab] = React.useState("dashboard")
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
    <TabContext.Provider value={{ activeTab, setActiveTab }}>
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
          {/* 顶部 Tab 页签 */}
          <div
            style={{
              padding: "0 16px",
              borderBottom: "1px solid #e8e8e8",
              background: "#fff",
              flexShrink: 0,
            }}
          >
            <Tabs
              activeKey={activeTab}
              onChange={setActiveTab}
              size="small"
              style={{ marginBottom: 0 }}
              items={[
                { key: "dashboard", label: "案例大屏" },
                { key: "chat", label: "对话界面" },
              ]}
            />
          </div>

          {/* 页面内容 */}
          <div style={{ flex: 1, overflow: "hidden" }}>
            {activeTab === "dashboard" ? <Dashboard /> : <ChatPanel />}
          </div>
        </Content>
      </Layout>
    </TabContext.Provider>
  )
}