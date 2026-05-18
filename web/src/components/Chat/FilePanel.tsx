import React, { useMemo, useState, useCallback } from "react"
import { FileOutlined, DownloadOutlined } from "@ant-design/icons"
import { fetchSandboxDownloadUrl } from "../../api/client"
import { extractFiles } from "../../utils/fileExtractor"

interface FilePanelProps {
  messages: import("../../api/types").ChatMessage[]
  threadId: string
  visible: boolean
  onClose: () => void
}

function formatTime(ts: number): string {
  const d = new Date(ts)
  const h = d.getHours().toString().padStart(2, "0")
  const m = d.getMinutes().toString().padStart(2, "0")
  return `${h}:${m}`
}

/** 触发浏览器下载 Blob */
function downloadBlob(blob: Blob, fileName: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement("a")
  a.href = url
  a.download = fileName
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

/** 触发浏览器下载文件（从 S3 预签名 URL，CSV 文件自动加 BOM 解决 Excel 乱码） */
async function downloadFromS3(threadId: string, filePath: string, fileName: string) {
  try {
    const presignedUrl = await fetchSandboxDownloadUrl(threadId, filePath)
    const resp = await fetch(presignedUrl)
    if (!resp.ok) throw new Error(`下载失败: ${resp.status}`)

    if (fileName.endsWith(".csv")) {
      // CSV 文件添加 UTF-8 BOM，使 Excel 正确识别中文编码
      const text = await resp.text()
      const bom = "﻿"
      const blob = new Blob([bom + text], { type: "text/csv;charset=utf-8" })
      downloadBlob(blob, fileName)
    } else {
      const blob = await resp.blob()
      downloadBlob(blob, fileName)
    }
  } catch (e) {
    console.error("下载失败:", e)
    alert("下载失败，请重试")
  }
}

export const FilePanel: React.FC<FilePanelProps> = ({
  messages,
  threadId,
  visible,
  onClose,
}) => {
  // 默认全部展开，记录折叠的文件索引
  const [collapsedKeys, setCollapsedKeys] = useState<Set<number>>(new Set())

  const files = useMemo(() => extractFiles(messages), [messages])

  const toggleCollapse = useCallback((idx: number) => {
    setCollapsedKeys((prev) => {
      const next = new Set(prev)
      if (next.has(idx)) {
        next.delete(idx)
      } else {
        next.add(idx)
      }
      return next
    })
  }, [])

  if (!visible) return null

  return (
    <div
      style={{
        width: 240,
        flexShrink: 0,
        background: "#fff",
        borderLeft: "1px solid rgba(0,0,0,0.06)",
        display: "flex",
        flexDirection: "column",
        overflow: "hidden",
      }}
    >
      {/* 面板标题 */}
      <div
        style={{
          padding: "12px 16px",
          borderBottom: "1px solid rgba(0,0,0,0.06)",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          flexShrink: 0,
        }}
      >
        <span style={{ fontWeight: 600, fontSize: 14 }}>
          会话文件{files.length > 0 ? ` (${files.length})` : ""}
        </span>
        <span
          onClick={onClose}
          style={{ cursor: "pointer", color: "#999", fontSize: 16 }}
          title="关闭面板"
        >
          &times;
        </span>
      </div>

      {/* 文件列表：默认展开 */}
      <div style={{ flex: 1, overflowY: "auto", padding: "8px 0" }}>
        {files.length === 0 ? (
          <div
            style={{
              padding: "24px 16px",
              textAlign: "center",
              color: "#bbb",
              fontSize: 13,
            }}
          >
            暂无文件
          </div>
        ) : (
          files.map((file, idx) => {
            const isCollapsed = collapsedKeys.has(idx)
            return (
              <div
                key={file.filePath || idx}
                style={{
                  margin: "0 8px 6px 8px",
                  border: "1px solid #f0f0f0",
                  borderRadius: 6,
                  overflow: "hidden",
                  background: "#fafafa",
                }}
              >
                {/* 文件头部：可点击折叠/展开 */}
                <div
                  onClick={() => toggleCollapse(idx)}
                  style={{
                    padding: "6px 8px",
                    display: "flex",
                    alignItems: "center",
                    gap: 6,
                    cursor: "pointer",
                    userSelect: "none",
                    fontSize: 12,
                  }}
                >
                  <FileOutlined style={{ color: "#1677ff", flexShrink: 0 }} />
                  <span
                    style={{
                      flex: 1,
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                      whiteSpace: "nowrap",
                      color: "#333",
                    }}
                  >
                    {file.fileName || "文件"}
                  </span>
                  <span
                    style={{ color: "#bbb", fontSize: 10, flexShrink: 0 }}
                  >
                    {formatTime(file.timestamp)}
                  </span>
                </div>

                {/* 展开内容（默认展开） */}
                <div
                  style={{
                    maxHeight: isCollapsed ? 0 : 200,
                    overflow: "hidden",
                    transition: "max-height 0.2s ease",
                  }}
                >
                  <div
                    style={{
                      padding: "0 8px 6px 8px",
                    }}
                  >
                    {/* 下载按钮 */}
                    <div
                      onClick={(e) => {
                        e.stopPropagation()
                        downloadFromS3(threadId, file.filePath, file.fileName || "file")
                      }}
                      style={{
                        display: "inline-flex",
                        alignItems: "center",
                        gap: 4,
                        padding: "2px 8px",
                        background: "#e6f7ff",
                        borderRadius: 4,
                        fontSize: 11,
                        color: "#1677ff",
                        cursor: "pointer",
                        marginBottom: 4,
                      }}
                    >
                      <DownloadOutlined style={{ fontSize: 11 }} />
                      下载
                    </div>
                    {/* 文件内容预览 */}
                    <pre
                      style={{
                        margin: 0,
                        padding: "6px",
                        background: "rgba(0,0,0,0.03)",
                        borderRadius: 4,
                        fontSize: 11,
                        fontFamily: "monospace",
                        whiteSpace: "pre-wrap",
                        wordBreak: "break-word",
                        lineHeight: 1.5,
                        maxHeight: 150,
                        overflowY: "auto",
                        color: "#555",
                      }}
                    >
                      {file.content}
                    </pre>
                  </div>
                </div>
              </div>
            )
          })
        )}
      </div>
    </div>
  )
}
