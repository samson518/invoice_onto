import React, { useMemo } from "react"
import { Button, Typography, Space, Popconfirm } from "antd"
import { ClearOutlined, DownloadOutlined, FolderOutlined } from "@ant-design/icons"
import { useChatStore, useCurrentMessages } from "../../store/chatStore"
import { useSessionStore } from "../../store/sessionStore"
import { useThemeStore } from "../../store/themeStore"
import { themeConfigs } from "../../theme/themes"
import { exportToMarkdown } from "../../utils/export"
import { extractFiles } from "../../utils/fileExtractor"

const { Title } = Typography

interface ChatHeaderProps {
  sessionId: string | null
  showFilePanel?: boolean
  onToggleFilePanel?: () => void
}

export const ChatHeader: React.FC<ChatHeaderProps> = ({
  sessionId,
  showFilePanel,
  onToggleFilePanel,
}) => {
  const clearMessages = useChatStore((s) => s.clearMessages)
  const messages = useCurrentMessages()
  const sessions = useSessionStore((s) => s.sessions)
  const themeName = useThemeStore((s) => s.theme)
  const config = themeConfigs[themeName]

  // 去重后的文件数量
  const fileCount = useMemo(() => extractFiles(messages).length, [messages])

  const currentSession = sessions.find((s) => s.id === sessionId)
  const title = currentSession?.title ?? "反洗钱智能助手"

  const handleExport = () => {
    if (sessionId && currentSession) {
      exportToMarkdown(messages, currentSession.title)
    }
  }

  return (
    <div
      style={{
        padding: "12px 24px",
        background: config.headerBg,
        borderBottom: "1px solid rgba(0,0,0,0.06)",
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        flexShrink: 0,
      }}
    >
      <Title level={5} style={{ margin: 0 }}>
        {title}
      </Title>
      <Space>
        <Button
          icon={<FolderOutlined />}
          size="small"
          onClick={onToggleFilePanel}
          type={showFilePanel ? "primary" : "default"}
        >
          文件{fileCount > 0 ? ` ${fileCount}` : ""}
        </Button>
        <Button
          icon={<DownloadOutlined />}
          size="small"
          onClick={handleExport}
          disabled={messages.length === 0}
        >
          导出
        </Button>
        <Popconfirm
          title="确认清空当前会话？"
          onConfirm={() => sessionId && clearMessages(sessionId)}
          okText="确认"
          cancelText="取消"
        >
          <Button
            icon={<ClearOutlined />}
            size="small"
            disabled={messages.length === 0}
            danger
          >
            清空
          </Button>
        </Popconfirm>
      </Space>
    </div>
  )
}
