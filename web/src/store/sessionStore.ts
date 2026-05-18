import { create } from "zustand"
import type { Session } from "../api/types"
import {
  fetchSessions,
  createSession as apiCreate,
  deleteSession as apiDelete,
} from "../api/client"

interface SessionState {
  sessions: Session[]
  loading: boolean
  loadSessions: () => Promise<Session[]>
  createSession: (title?: string) => Promise<Session>
  deleteSession: (id: string) => Promise<void>
}

export const useSessionStore = create<SessionState>((set) => ({
  sessions: [],
  loading: false,

  loadSessions: async () => {
    set({ loading: true })
    try {
      const data = await fetchSessions()
      const filtered = data.filter((s) => !s.title?.includes("可疑"))
      set({ sessions: filtered })
      return filtered
    } finally {
      set({ loading: false })
    }
  },

  createSession: async (title?: string) => {
    const data = await apiCreate(title)
    set((s) => ({
      sessions: [data, ...s.sessions],
    }))
    return data
  },

  deleteSession: async (id) => {
    await apiDelete(id)
    set((s) => ({
      sessions: s.sessions.filter((ss) => ss.id !== id),
    }))
  },
}))
