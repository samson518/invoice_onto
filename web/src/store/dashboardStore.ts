import { create } from "zustand"
import type { CaseItem, TrendData, CaseType, CaseStatus, RiskLevel, SummaryData, Granularity } from "../api/types"
import { fetchTrend, fetchCases, exportCases, fetchSummary } from "../api/dashboard"

interface DashboardState {
  filters: {
    dateRange: [string, string]
    selectedTypes: CaseType[]
    keyword: string
    status?: CaseStatus
    riskLevel?: RiskLevel
    granularity: Granularity
    id: string
    name: string
    triggerDateRange: [string, string]
    lastProcessDateRange: [string, string]
  }

  trendData: TrendData[]
  caseList: CaseItem[]
  total: number
  page: number
  pageSize: number
  summary: SummaryData[]
  showChart: boolean

  isLoading: boolean
  autoRefresh: boolean
  refreshInterval: number

  setDateRange: (range: [string, string]) => void
  setSelectedTypes: (types: CaseType[]) => void
  setKeyword: (keyword: string) => void
  setStatus: (status?: CaseStatus) => void
  setRiskLevel: (riskLevel?: RiskLevel) => void
  setGranularity: (granularity: Granularity) => void
  setPage: (page: number) => void
  setPageSize: (pageSize: number) => void
  setIdFilter: (id: string) => void
  setNameFilter: (name: string) => void
  setTriggerDateRange: (range: [string, string]) => void
  setLastProcessDateRange: (range: [string, string]) => void
  fetchTrendData: () => Promise<void>
  fetchCaseList: () => Promise<void>
  fetchSummaryData: () => Promise<void>
  exportData: () => Promise<void>
  setAutoRefresh: (enabled: boolean) => void
  toggleChart: () => void
}

const REFRESH_INTERVAL = 60000

export const useDashboardStore = create<DashboardState>((set, get) => ({
  filters: {
    dateRange: [
      new Date(new Date().getFullYear(), new Date().getMonth(), 1).toISOString().split("T")[0],
      new Date().toISOString().split("T")[0],
    ],
    selectedTypes: [],
    keyword: "",
    status: undefined,
    riskLevel: undefined,
    granularity: "week",
    id: "",
    name: "",
    triggerDateRange: ["", ""],
    lastProcessDateRange: ["", ""],
  },

  trendData: [],
  caseList: [],
  total: 0,
  page: 1,
  pageSize: 20,
  summary: [],
  showChart: true,

  isLoading: false,
  autoRefresh: true,
  refreshInterval: REFRESH_INTERVAL,

  setDateRange: (range) => {
    console.log("[dashboardStore] setDateRange 被调用，range:", range)
    set((state) => ({
      filters: { ...state.filters, dateRange: range },
      page: 1,
    }))
  },

  setSelectedTypes: (types) => {
    set((state) => ({
      filters: { ...state.filters, selectedTypes: types },
      page: 1,
    }))
  },

  setKeyword: (keyword) => {
    set((state) => ({
      filters: { ...state.filters, keyword },
      page: 1,
    }))
  },

  setStatus: (status) => {
    set((state) => ({
      filters: { ...state.filters, status },
      page: 1,
    }))
  },

  setRiskLevel: (riskLevel) => {
    set((state) => ({
      filters: { ...state.filters, riskLevel },
      page: 1,
    }))
  },

  setGranularity: (granularity) => {
    set((state) => ({
      filters: { ...state.filters, granularity },
      page: 1,
    }))
  },

  setPage: async (page) => {
    set({ page })
    await get().fetchCaseList()
  },

  setPageSize: async (pageSize) => {
    await set({ pageSize, page: 1 })
    await get().fetchCaseList()
  },

  setIdFilter: (id) => {
    set((state) => ({
      filters: { ...state.filters, id },
      page: 1,
    }))
  },

  setNameFilter: (name) => {
    set((state) => ({
      filters: { ...state.filters, name },
      page: 1,
    }))
  },

  setTriggerDateRange: (range) => {
    set((state) => ({
      filters: { ...state.filters, triggerDateRange: range },
      page: 1,
    }))
  },

  setLastProcessDateRange: (range) => {
    set((state) => ({
      filters: { ...state.filters, lastProcessDateRange: range },
      page: 1,
    }))
  },

  fetchTrendData: async () => {
    const { filters } = get()
    const startDate = filters.dateRange[0] || "2026-04-01"
    const endDate = filters.dateRange[1] || "2026-04-30"

    try {
      const data = await fetchTrend({
        startDate,
        endDate,
        types: filters.selectedTypes.length > 0 ? filters.selectedTypes : undefined,
        granularity: filters.granularity,
      })
      set({ trendData: data })
    } catch (error) {
      console.error("[dashboardStore] fetchTrendData 失败:", error)
    }
  },

  fetchCaseList: async () => {
    const { filters, page, pageSize } = get()
    console.log("[dashboardStore] fetchCaseList 被调用，filters.dateRange:", filters.dateRange)
    set({ isLoading: true })

    try {
      const result = await fetchCases({
        startDate: filters.dateRange[0] || undefined,
        endDate: filters.dateRange[1] || undefined,
        types: filters.selectedTypes.length > 0 ? filters.selectedTypes : undefined,
        keyword: filters.keyword || undefined,
        status: filters.status,
        riskLevel: filters.riskLevel,
        id: filters.id || undefined,
        name: filters.name || undefined,
        triggerDateStart: filters.triggerDateRange[0] || undefined,
        triggerDateEnd: filters.triggerDateRange[1] || undefined,
        lastProcessDateStart: filters.lastProcessDateRange[0] || undefined,
        lastProcessDateEnd: filters.lastProcessDateRange[1] || undefined,
        page,
        pageSize,
      })
      console.log("[dashboardStore] fetchCaseList 成功，返回数据条数:", result.total)
      set({
        caseList: result.list,
        total: result.total,
        isLoading: false,
      })
    } catch (error) {
      console.error("获取案例列表失败:", error)
      set({ isLoading: false })
    }
  },

  fetchSummaryData: async () => {
    try {
      const data = await fetchSummary()
      set({ summary: data })
    } catch (error) {
      console.error("[dashboardStore] fetchSummaryData 失败:", error)
    }
  },

  exportData: async () => {
    const { filters } = get()
    try {
      const blob = await exportCases({
        startDate: filters.dateRange[0] || undefined,
        endDate: filters.dateRange[1] || undefined,
        types: filters.selectedTypes.length > 0 ? filters.selectedTypes : undefined,
        keyword: filters.keyword || undefined,
        status: filters.status,
      })

      const url = window.URL.createObjectURL(blob)
      const a = document.createElement("a")
      a.href = url
      a.download = `cases_export_${Date.now()}.csv`
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      window.URL.revokeObjectURL(url)
    } catch (error) {
      console.error("导出失败:", error)
    }
  },

  setAutoRefresh: (enabled) => {
    set({ autoRefresh: enabled })
  },

  toggleChart: () => {
    set((state) => ({ showChart: !state.showChart }))
  },
}))
