import type { ChatMessage } from "../api/types"

export function exportToMarkdown(messages: ChatMessage[], title: string): void {
  const lines: string[] = [`# ${title}`, ""]

  for (const msg of messages) {
    if (msg.role === "user") {
      lines.push(`## 用户`, "", msg.content, "")
    } else {
      lines.push(`## 助手`, "", msg.content, "")
    }
  }

  const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" })
  const url = URL.createObjectURL(blob)
  const a = document.createElement("a")
  a.href = url
  a.download = `${title}.md`
  a.click()
  URL.revokeObjectURL(url)
}
