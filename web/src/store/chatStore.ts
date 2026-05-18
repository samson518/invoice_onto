import { create } from "zustand"
import { useShallow } from "zustand/react/shallow"
import type { ChatMessage, SSEEvent } from "../api/types"
import { sendChat, clearChat, fetchSessionMessages } from "../api/client"
import { resetParseCache } from "../utils/chartParser"

const EMPTY_MESSAGES: ChatMessage[] = []

export function useCurrentMessages(): ChatMessage[] {
  return useChatStore(
    useShallow((s) => s.messagesMap[s.activeSessionId ?? ""] ?? EMPTY_MESSAGES),
  )
}

interface ChatState {
  messagesMap: Record<string, ChatMessage[]>
  activeSessionId: string | null
  isLoading: boolean
  abortController: AbortController | null
  getMessages: () => ChatMessage[]
  switchSession: (sessionId: string) => Promise<void>
  sendMessage: (text: string, threadId: string) => Promise<void>
  stopStreaming: () => void
  clearMessages: (threadId: string) => Promise<void>
  setMessagesForSession: (sessionId: string, msgs: ChatMessage[]) => void
}

let msgCounter = 0
function nextId() {
  return `msg-${Date.now()}-${++msgCounter}`
}

/**
 * 文本内容批处理器 — 与原有 ChunkBatcher 行为完全等价。
 * 仅处理 text 事件的 content，通过定时器控制 setState 频率（每 100ms 最多一次），
 * 流结束时立即 flush 确保不丢数据。
 *
 * 这是保护图表渲染的核心：所有 text 内容先拼接再 flush，不会打断跨 chunk 的代码块。
 */
class TextContentBatcher {
  private buffer = ""
  private timerId: ReturnType<typeof setTimeout> | null = null
  private threadId: string
  private flushFn: (threadId: string, combined: string) => void

  constructor(
    threadId: string,
    flushFn: (threadId: string, combined: string) => void,
  ) {
    this.threadId = threadId
    this.flushFn = flushFn
  }

  /** 追加文本内容，调度延迟刷新 */
  push(content: string) {
    this.buffer += content
    if (this.timerId === null) {
      this.timerId = setTimeout(() => this.flush(), 100)
    }
  }

  /** 立即刷新所有积攒的内容 */
  flush() {
    if (this.timerId !== null) {
      clearTimeout(this.timerId)
      this.timerId = null
    }
    if (this.buffer) {
      this.flushFn(this.threadId, this.buffer)
      this.buffer = ""
    }
  }

  /** 清理定时器和缓冲区 */
  dispose() {
    if (this.timerId !== null) {
      clearTimeout(this.timerId)
      this.timerId = null
    }
    this.buffer = ""
  }
}

/**
 * 结构化事件处理器 — 即时更新，无批处理。
 * 处理 thinking/tool_call/tool_result/skill_used 等事件，
 * 即时更新 message 的 events 数组。
 */
class StructuredEventBatcher {
  private threadId: string
  private updateFn: (threadId: string, event: SSEEvent) => void

  constructor(
    threadId: string,
    updateFn: (threadId: string, event: SSEEvent) => void,
  ) {
    this.threadId = threadId
    this.updateFn = updateFn
  }

  /** 即时推送事件 */
  push(event: SSEEvent) {
    this.updateFn(this.threadId, event)
  }

  /** 无操作 — 即时更新无需 flush */
  flush() {
    // 即时更新，无需批处理
  }

  /** 无操作 — 无资源需要清理 */
  dispose() {
    // 即时更新，无需清理
  }
}

export const useChatStore = create<ChatState>((set, get) => ({
  messagesMap: {},
  activeSessionId: null,
  isLoading: false,
  abortController: null,

  getMessages: () => {
    const { messagesMap, activeSessionId } = get()
    if (!activeSessionId) return []
    return messagesMap[activeSessionId] ?? []
  },

  switchSession: async (sessionId) => {
    resetParseCache()
    if (!get().messagesMap[sessionId]) {
      try {
        const msgs = await fetchSessionMessages(sessionId)
        set((s) => ({
          activeSessionId: sessionId,
          messagesMap: { ...s.messagesMap, [sessionId]: msgs },
        }))
      } catch {
        set((s) => ({
          activeSessionId: sessionId,
          messagesMap: { ...s.messagesMap, [sessionId]: [] },
        }))
      }
    } else {
      set({ activeSessionId: sessionId })
    }
  },

  sendMessage: async (text, threadId) => {
    const userMsg: ChatMessage = {
      id: nextId(),
      role: "user",
      content: text,
      timestamp: Date.now(),
    }

    const assistantMsg: ChatMessage = {
      id: nextId(),
      role: "assistant",
      content: "",
      timestamp: Date.now(),
      isStreaming: true,
      events: [],
    }

    set((s) => {
      const current = s.messagesMap[threadId] ?? []
      return {
        messagesMap: {
          ...s.messagesMap,
          [threadId]: [...current, userMsg, assistantMsg],
        },
        activeSessionId: threadId,
        isLoading: true,
      }
    })

    const controller = new AbortController()
    set({ abortController: controller })

    // 双通道：文本内容批处理器（保护图表渲染）
    const textBatcher = new TextContentBatcher(threadId, (tid, combined) => {
      set((s) => {
        const msgs = [...(s.messagesMap[tid] ?? [])]
        const lastMsg = msgs[msgs.length - 1]
        if (lastMsg && lastMsg.role === "assistant") {
          msgs[msgs.length - 1] = {
            ...lastMsg,
            content: lastMsg.content + combined,
          }
        }
        return {
          messagesMap: { ...s.messagesMap, [tid]: msgs },
        }
      })
    })

    // 双通道：结构化事件处理器（即时更新 events 数组）
    const eventBatcher = new StructuredEventBatcher(threadId, (tid, event) => {
      set((s) => {
        const msgs = [...(s.messagesMap[tid] ?? [])]
        const lastMsg = msgs[msgs.length - 1]
        if (!lastMsg || lastMsg.role !== "assistant") return s

        const events = [...(lastMsg.events ?? [])]

        // thinking 事件：如果末尾是 thinking 则合并，否则新增
        if (event.type === "thinking") {
          const lastEvent = events[events.length - 1]
          if (lastEvent && lastEvent.type === "thinking") {
            events[events.length - 1] = {
              ...lastEvent,
              data: { content: lastEvent.data.content + event.content },
            }
          } else {
            events.push({ type: "thinking", data: { content: event.content } })
          }
        } else if (event.type === "tool_call") {
          // 按 id 去重：流式下同一 tool_call 可能在多个 chunk 中重复出现
          const existIdx = events.findIndex(
            (e) => e.type === "tool_call" && e.data.id === event.id,
          )
          const entry = {
            type: "tool_call" as const,
            data: {
              id: event.id,
              name: event.name,
              args: event.args,
              label: event.label,
            },
          }
          if (existIdx >= 0) {
            // 更新已有条目（args 可能更完整）
            events[existIdx] = entry
          } else {
            events.push(entry)
          }
        } else if (event.type === "tool_result") {
          // 按 toolCallId 去重
          const existIdx = events.findIndex(
            (e) => e.type === "tool_result" && e.data.toolCallId === event.tool_call_id,
          )
          const entry = {
            type: "tool_result" as const,
            data: {
              toolCallId: event.tool_call_id,
              name: event.name,
              label: event.label,
              status: (event.status === "error" ? "error" : "success") as
                | "success"
                | "error",
              content: event.content,
            },
          }
          if (existIdx >= 0) {
            events[existIdx] = entry
          } else {
            events.push(entry)
          }
        } else if (event.type === "skill_used") {
          events.push({
            type: "skill_used",
            data: { name: event.name, description: event.description },
          })
        } else if (event.type === "subagent_tool_call") {
          // 过滤掉空 id 的 tool_call（这些是无效事件）
          if (!event.id || event.id.trim() === "") {
            console.warn("[chatStore] 跳过空 id 的 subagent_tool_call:", event)
            return s
          }
          const existIdx = events.findIndex(
            (e) => e.type === "subagent_tool_call" && e.data.id === event.id,
          )
          const entry = {
            type: "subagent_tool_call" as const,
            data: {
              parentToolCallId: event.parent_tool_call_id,
              id: event.id,
              name: event.name,
              args: event.args,
              label: event.label,
            },
          }
          if (existIdx >= 0) {
            events[existIdx] = entry
          } else {
            events.push(entry)
          }
        } else if (event.type === "subagent_tool_result") {
          const existIdx = events.findIndex(
            (e) => e.type === "subagent_tool_result" && e.data.toolCallId === event.tool_call_id,
          )
          const entry = {
            type: "subagent_tool_result" as const,
            data: {
              parentToolCallId: event.parent_tool_call_id,
              toolCallId: event.tool_call_id,
              name: event.name,
              label: event.label,
              status: (event.status === "error" ? "error" : "success") as "success" | "error",
              content: event.content,
            },
          }
          if (existIdx >= 0) {
            events[existIdx] = entry
          } else {
            events.push(entry)
          }
        } else if (event.type === "subagent_thinking") {
          const lastSubThinking = [...events].reverse().find(
            (e): e is { type: "subagent_thinking"; data: { parentToolCallId: string; content: string } } =>
              e.type === "subagent_thinking" && e.data.parentToolCallId === event.parent_tool_call_id,
          )
          if (lastSubThinking) {
            lastSubThinking.data.content += event.content
          } else {
            events.push({
              type: "subagent_thinking",
              data: {
                parentToolCallId: event.parent_tool_call_id,
                content: event.content,
              },
            })
          }
        } else if (event.type === "subagent_text") {
          const lastSubText = [...events].reverse().find(
            (e): e is { type: "subagent_text"; data: { parentToolCallId: string; content: string } } =>
              e.type === "subagent_text" && e.data.parentToolCallId === event.parent_tool_call_id,
          )
          if (lastSubText) {
            lastSubText.data.content += event.content
          } else {
            events.push({
              type: "subagent_text",
              data: {
                parentToolCallId: event.parent_tool_call_id,
                content: event.content,
              },
            })
          }
        }

        msgs[msgs.length - 1] = { ...lastMsg, events }
        return {
          messagesMap: { ...s.messagesMap, [tid]: msgs },
        }
      })
    })

    try {
      await sendChat(
        text,
        threadId,
        (event) => {
          // 双通道事件分发
          switch (event.type) {
            case "text":
              textBatcher.push(event.content)
              break
            case "done":
              // done 时立即 flush 文本，确保不丢数据
              textBatcher.flush()
              textBatcher.dispose()
              eventBatcher.dispose()
              break
            default:
              // thinking/tool_call/tool_result/skill_used → 结构化事件通道
              eventBatcher.push(event)
              break
          }
        },
        controller.signal,
      )
    } catch (err: unknown) {
      if (err instanceof Error && err.name === "AbortError") {
        textBatcher.dispose()
        eventBatcher.dispose()
        return
      }
      textBatcher.flush()
      set((s) => {
        const msgs = [...(s.messagesMap[threadId] ?? [])]
        const lastMsg = msgs[msgs.length - 1]
        if (lastMsg && lastMsg.role === "assistant") {
          msgs[msgs.length - 1] = {
            ...lastMsg,
            content: lastMsg.content || "请求出错，请重试。",
          }
        }
        return {
          messagesMap: { ...s.messagesMap, [threadId]: msgs },
        }
      })
    } finally {
      // 确保最后的文本内容都被刷新
      textBatcher.flush()
      textBatcher.dispose()
      eventBatcher.dispose()
      // 将 isStreaming 状态合并为一次 setState，避免竞态
      set((s) => {
        const msgs = [...(s.messagesMap[threadId] ?? [])]
        const lastMsg = msgs[msgs.length - 1]
        if (lastMsg && lastMsg.role === "assistant") {
          msgs[msgs.length - 1] = { ...lastMsg, isStreaming: false }
        }
        return {
          messagesMap: { ...s.messagesMap, [threadId]: msgs },
          isLoading: false,
          abortController: null,
        }
      })
    }
  },

  stopStreaming: () => {
    get().abortController?.abort()
    set({ isLoading: false, abortController: null })
  },

  clearMessages: async (threadId) => {
    await clearChat(threadId)
    resetParseCache()
    set((s) => ({
      messagesMap: { ...s.messagesMap, [threadId]: [] },
    }))
  },

  setMessagesForSession: (sessionId, msgs) => {
    resetParseCache()
    set((s) => ({
      activeSessionId: sessionId,
      messagesMap: { ...s.messagesMap, [sessionId]: msgs },
    }))
  },
}))
