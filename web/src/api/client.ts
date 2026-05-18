import type { Session, ChatMessage, SSEEvent } from "./types"
import { createSSEParser } from "./sse-parser"

const API_BASE = "/agent"

/**
 * 发送聊天消息，通过 SSE 结构化事件流接收响应。
 *
 * 回调签名从 onChunk(chunk: string) 改为 onEvent(event: SSEEvent)，
 * 内部使用 createSSEParser() 将原始字节流解析为结构化事件。
 */
export async function sendChat(
  message: string,
  threadId: string,
  onEvent: (event: SSEEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const resp = await fetch(`${API_BASE}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, thread_id: threadId }),
    signal: signal || AbortSignal.timeout(600_000),
  })

  if (!resp.ok) {
    throw new Error(`请求失败: ${resp.status}`)
  }

  const reader = resp.body?.getReader()
  if (!reader) throw new Error("无法获取响应流")

  // 创建 SSE 帧解析器，处理网络分帧问题
  const parser = createSSEParser()
  const decoder = new TextDecoder()

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    const text = decoder.decode(value, { stream: true })
    // 将原始 chunk 喂入解析器，获取完整事件
    const events = parser.feed(text)
    for (const event of events) {
      onEvent(event)
    }
  }
}

export async function clearChat(threadId: string): Promise<void> {
  await fetch(`${API_BASE}/clear`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ thread_id: threadId }),
  })
}

export async function fetchSessions(): Promise<Session[]> {
  const resp = await fetch(`${API_BASE}/sessions`)
  if (!resp.ok) throw new Error(`获取会话列表失败: ${resp.status}`)
  return resp.json() as Promise<Session[]>
}

export async function createSession(title?: string): Promise<Session> {
  const resp = await fetch(`${API_BASE}/sessions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(title ? { title } : {}),
  })
  if (!resp.ok) throw new Error(`创建会话失败: ${resp.status}`)
  return resp.json() as Promise<Session>
}

export async function deleteSession(id: string): Promise<void> {
  const resp = await fetch(`${API_BASE}/sessions/${id}`, { method: "DELETE" })
  if (!resp.ok) throw new Error(`删除会话失败: ${resp.status}`)
}

export async function fetchSessionMessages(
  threadId: string,
): Promise<ChatMessage[]> {
  const resp = await fetch(`${API_BASE}/sessions/${threadId}/messages`)
  if (!resp.ok) throw new Error(`获取消息失败: ${resp.status}`)
  return resp.json() as Promise<ChatMessage[]>
}

export async function fetchSandboxDownloadUrl(
  threadId: string,
  filePath: string,
): Promise<string> {
  const encoded = encodeURIComponent(filePath)
  const resp = await fetch(`/sandbox/download-url/${threadId}?path=${encoded}`)
  if (!resp.ok) throw new Error(`获取下载链接失败: ${resp.status}`)
  const data = (await resp.json()) as { url: string }
  return data.url
}
