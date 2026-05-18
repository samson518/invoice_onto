import React from "react"
import { Button, Dropdown, Typography } from "antd"
import {
  PlusOutlined,
  MessageOutlined,
  DeleteOutlined,
  DownloadOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
} from "@ant-design/icons"
import { useThemeStore } from "../../store/themeStore"
import { useSessionStore } from "../../store/sessionStore"
import { useChatStore, useCurrentMessages } from "../../store/chatStore"
import { themeConfigs } from "../../theme/themes"
import { exportToMarkdown } from "../../utils/export"
import type { Session } from "../../api/types"

const { Text } = Typography

interface SidebarProps {
  collapsed: boolean
  onToggle: () => void
}

export const Sidebar: React.FC<SidebarProps> = ({ collapsed, onToggle }) => {
  const { sessions, createSession, deleteSession } = useSessionStore()
  const activeSessionId = useChatStore((s) => s.activeSessionId)
  const chatSwitchSession = useChatStore((s) => s.switchSession)
  const chatSetMessages = useChatStore((s) => s.setMessagesForSession)
  const messages = useCurrentMessages()
  const themeName = useThemeStore((s) => s.theme)
  const setTheme = useThemeStore((s) => s.setTheme)
  const config = themeConfigs[themeName]

  const handleCreate = async () => {
    const session = await createSession()
    chatSetMessages(session.id, [])
  }

  const handleSwitch = async (id: string) => {
    await chatSwitchSession(id)
  }

  const handleDelete = async (id: string) => {
    await deleteSession(id)
    if (activeSessionId === id) {
      const remaining = useSessionStore.getState().sessions
      if (remaining.length > 0) {
        await chatSwitchSession(remaining[0].id)
      } else {
        useChatStore.setState({ activeSessionId: null })
      }
    }
  }

  const handleExport = (session: Session) => {
    exportToMarkdown(messages, session.title)
  }

  const themeMenuItems = Object.entries(themeConfigs).map(([key, cfg]) => ({
    key,
    label: cfg.label,
    onClick: () => setTheme(key as "professional" | "dark" | "light"),
  }))

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        height: "100%",
        background: config.sidebarBg,
      }}
    >
      {!collapsed && (
        <div style={{ padding: "20px 16px 12px" }}>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 8,
              marginBottom: 16,
            }}
          >
            <div
              style={{
                width: 32,
                height: 32,
                borderRadius: 8,
                background: "linear-gradient(135deg, #1677ff, #c4963c)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                color: "#fff",
                fontWeight: 700,
                fontSize: 16,
              }}
            >
              AML
            </div>
            <Text
              strong
              style={{ color: config.sidebarText, fontSize: 15 }}
            >
              反洗钱智能助手
            </Text>
          </div>
          <Button
            type="primary"
            icon={<PlusOutlined />}
            block
            onClick={handleCreate}
            style={{ borderRadius: 8 }}
          >
            新建会话
          </Button>
        </div>
      )}

      <div style={{ flex: 1, overflow: "auto", padding: collapsed ? "8px 0" : "0 8px" }}>
        {sessions.map((session) => (
          <SessionItemRow
            key={session.id}
            session={session}
            active={session.id === activeSessionId}
            collapsed={collapsed}
            onSelect={() => handleSwitch(session.id)}
            onDelete={() => handleDelete(session.id)}
            onExport={() => handleExport(session)}
          />
        ))}
      </div>

      <div
        style={{
          padding: "12px 16px",
          borderTop: "1px solid rgba(255,255,255,0.06)",
          display: "flex",
          justifyContent: collapsed ? "center" : "space-between",
          alignItems: "center",
        }}
      >
        {!collapsed && (
          <Dropdown menu={{ items: themeMenuItems }} trigger={["click"]}>
            <Button size="small" type="text" style={{ color: config.sidebarText }}>
              {config.label}
            </Button>
          </Dropdown>
        )}
        <Button
          type="text"
          icon={collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
          style={{ color: config.sidebarText }}
          onClick={onToggle}
        />
      </div>
    </div>
  )
}

interface SessionItemRowProps {
  session: Session
  active: boolean
  collapsed: boolean
  onSelect: () => void
  onDelete: () => void
  onExport: () => void
}

const SessionItemRow: React.FC<SessionItemRowProps> = ({
  session,
  active,
  collapsed,
  onSelect,
  onDelete,
  onExport,
}) => {
  const config = themeConfigs[useThemeStore((s) => s.theme)]

  const menuItems = [
    {
      key: "export",
      icon: <DownloadOutlined />,
      label: "导出",
      onClick: () => onExport(),
    },
    {
      key: "delete",
      icon: <DeleteOutlined />,
      label: "删除",
      danger: true,
      onClick: () => onDelete(),
    },
  ]

  return (
    <Dropdown menu={{ items: menuItems }} trigger={["contextMenu"]}>
      <div
        onClick={onSelect}
        style={{
          display: "flex",
          alignItems: "center",
          gap: 8,
          padding: collapsed ? "8px 12px" : "8px 12px",
          margin: collapsed ? "0" : "2px 0",
          borderRadius: 8,
          cursor: "pointer",
          background: active ? "rgba(22,119,255,0.15)" : "transparent",
          color: config.sidebarText,
          justifyContent: collapsed ? "center" : "space-between",
          transition: "background 0.2s",
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 8,
            overflow: "hidden",
            flex: 1,
          }}
        >
          <MessageOutlined style={{ fontSize: 14, flexShrink: 0 }} />
          {!collapsed && (
            <Text
              ellipsis
              style={{
                color: config.sidebarText,
                fontSize: 13,
                maxWidth: 180,
              }}
            >
              {session.title}
            </Text>
          )}
        </div>
      </div>
    </Dropdown>
  )
}
