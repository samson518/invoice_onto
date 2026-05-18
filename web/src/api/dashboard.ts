import type { CaseItem, TrendData, SummaryData, CaseType } from "./types"

const MOCK_BASE = "/mock/dashboard_cases.json"

const TYPE_MAPPING: Record<CaseType, string> = {
  telecom_fraud: "电信诈骗",
  corruption: "腐败洗钱",
  drug: "毒品洗钱",
  gambling: "赌博洗钱",
  underground_bank: "地下钱庄",
  fundraising: "集资洗钱",
  tax: "涉税洗钱",
  smuggling: "走私洗钱",
  other: "其他",
}

const TYPE_FIELD_MAP: Record<CaseType, keyof TrendData> = {
  telecom_fraud: "telecomFraudCount",
  corruption: "corruptionCount",
  drug: "drugCount",
  gambling: "gamblingCount",
  underground_bank: "undergroundBankCount",
  fundraising: "fundraisingCount",
  tax: "taxCount",
  smuggling: "smugglingCount",
  other: "otherCount",
}

type TrendDataNumberField = Exclude<keyof TrendData, 'date' | 'startDate' | 'endDate'>

export async function fetchOverview(): Promise<{ message: string }> {
  const resp = await fetch(MOCK_BASE)
  if (!resp.ok) throw new Error(`获取概览失败: ${resp.status}`)
  return { message: "Dashboard Mock API" }
}

export async function fetchSummary(): Promise<SummaryData[]> {
  const resp = await fetch(MOCK_BASE)
  if (!resp.ok) throw new Error(`获取汇总数据失败: ${resp.status}`)
  const data = await resp.json()
  return data.summary || []
}

export async function fetchTrend(params: {
  startDate: string
  endDate: string
  types?: CaseType[]
  granularity?: "day" | "week" | "month"
}): Promise<TrendData[]> {
  const resp = await fetch(MOCK_BASE)
  if (!resp.ok) throw new Error(`获取趋势数据失败: ${resp.status}`)
  const data = await resp.json()
  let trendData: TrendData[] = data.trend || []

  const granularity = params.granularity || "day"

  if (granularity === "day") {
    if (params.types && params.types.length > 0) {
      trendData = trendData.map((item: TrendData) => {
        const result: TrendData = {
          date: item.date,
          telecomFraudCount: 0,
          corruptionCount: 0,
          drugCount: 0,
          gamblingCount: 0,
          undergroundBankCount: 0,
          fundraisingCount: 0,
          taxCount: 0,
          smugglingCount: 0,
          otherCount: 0,
          pendingCount: item.pendingCount,
          highRiskCount: item.highRiskCount,
          mediumRiskCount: item.mediumRiskCount,
          lowRiskCount: item.lowRiskCount,
        }
        params.types!.forEach(type => {
          const field = TYPE_FIELD_MAP[type]
          result[field as TrendDataNumberField] = (item[field] as number) || 0
        })
        return result
      })
    }
    return trendData
  }

  if (granularity === "week") {
    const weekMap = new Map<string, TrendData>()
    for (const item of trendData) {
      const weekInfo = getWeekInfo(item.date)
      const weekKey = weekInfo.weekLabel
      if (!weekMap.has(weekKey)) {
        weekMap.set(weekKey, {
          date: weekInfo.weekLabel,
          startDate: weekInfo.startDate,
          endDate: weekInfo.endDate,
          telecomFraudCount: 0,
          corruptionCount: 0,
          drugCount: 0,
          gamblingCount: 0,
          undergroundBankCount: 0,
          fundraisingCount: 0,
          taxCount: 0,
          smugglingCount: 0,
          otherCount: 0,
          pendingCount: 0,
          highRiskCount: 0,
          mediumRiskCount: 0,
          lowRiskCount: 0,
        })
      }
      const existing = weekMap.get(weekKey)!
      existing.telecomFraudCount += (item.telecomFraudCount || 0)
      existing.corruptionCount += (item.corruptionCount || 0)
      existing.drugCount += (item.drugCount || 0)
      existing.gamblingCount += (item.gamblingCount || 0)
      existing.undergroundBankCount += (item.undergroundBankCount || 0)
      existing.fundraisingCount += (item.fundraisingCount || 0)
      existing.taxCount += (item.taxCount || 0)
      existing.smugglingCount += (item.smugglingCount || 0)
      existing.otherCount = ((existing.otherCount || 0) + (item.otherCount || 0))
      existing.pendingCount = ((existing.pendingCount || 0) + (item.pendingCount || 0))
      existing.highRiskCount = ((existing.highRiskCount || 0) + (item.highRiskCount || 0))
      existing.mediumRiskCount = ((existing.mediumRiskCount || 0) + (item.mediumRiskCount || 0))
      existing.lowRiskCount = ((existing.lowRiskCount || 0) + (item.lowRiskCount || 0))
    }
    const result = Array.from(weekMap.values()).sort((a, b) => a.date.localeCompare(b.date))
    if (params.types && params.types.length > 0) {
      return result.map(item => {
        const filtered: TrendData = {
          date: item.date,
          startDate: item.startDate,
          endDate: item.endDate,
          telecomFraudCount: 0,
          corruptionCount: 0,
          drugCount: 0,
          gamblingCount: 0,
          undergroundBankCount: 0,
          fundraisingCount: 0,
          taxCount: 0,
          smugglingCount: 0,
          otherCount: 0,
          pendingCount: item.pendingCount,
          highRiskCount: item.highRiskCount,
          mediumRiskCount: item.mediumRiskCount,
          lowRiskCount: item.lowRiskCount,
        }
        params.types!.forEach(type => {
          const field = TYPE_FIELD_MAP[type]
          filtered[field as TrendDataNumberField] = (item[field] as number) || 0
        })
        return filtered
      })
    }
    return result
  }

  if (granularity === "month") {
    const monthMap = new Map<string, TrendData>()
    for (const item of trendData) {
      const monthKey = item.date.substring(0, 7)
      if (!monthMap.has(monthKey)) {
        monthMap.set(monthKey, {
          date: monthKey,
          startDate: `${monthKey}-01`,
          endDate: `${monthKey}-31`,
          telecomFraudCount: 0,
          corruptionCount: 0,
          drugCount: 0,
          gamblingCount: 0,
          undergroundBankCount: 0,
          fundraisingCount: 0,
          taxCount: 0,
          smugglingCount: 0,
          otherCount: 0,
          pendingCount: 0,
          highRiskCount: 0,
          mediumRiskCount: 0,
          lowRiskCount: 0,
        })
      }
      const existing = monthMap.get(monthKey)!
      existing.telecomFraudCount += (item.telecomFraudCount || 0)
      existing.corruptionCount += (item.corruptionCount || 0)
      existing.drugCount += (item.drugCount || 0)
      existing.gamblingCount += (item.gamblingCount || 0)
      existing.undergroundBankCount += (item.undergroundBankCount || 0)
      existing.fundraisingCount += (item.fundraisingCount || 0)
      existing.taxCount += (item.taxCount || 0)
      existing.smugglingCount += (item.smugglingCount || 0)
      existing.otherCount = ((existing.otherCount || 0) + (item.otherCount || 0))
      existing.pendingCount = ((existing.pendingCount || 0) + (item.pendingCount || 0))
      existing.highRiskCount = ((existing.highRiskCount || 0) + (item.highRiskCount || 0))
      existing.mediumRiskCount = ((existing.mediumRiskCount || 0) + (item.mediumRiskCount || 0))
      existing.lowRiskCount = ((existing.lowRiskCount || 0) + (item.lowRiskCount || 0))
    }
    const result = Array.from(monthMap.values()).sort((a, b) => a.date.localeCompare(b.date))
    if (params.types && params.types.length > 0) {
      return result.map(item => {
        const filtered: TrendData = {
          date: item.date,
          startDate: item.startDate,
          endDate: item.endDate,
          telecomFraudCount: 0,
          corruptionCount: 0,
          drugCount: 0,
          gamblingCount: 0,
          undergroundBankCount: 0,
          fundraisingCount: 0,
          taxCount: 0,
          smugglingCount: 0,
          otherCount: 0,
          pendingCount: item.pendingCount,
          highRiskCount: item.highRiskCount,
          mediumRiskCount: item.mediumRiskCount,
          lowRiskCount: item.lowRiskCount,
        }
        params.types!.forEach(type => {
          const field = TYPE_FIELD_MAP[type]
          filtered[field as TrendDataNumberField] = (item[field] as number) || 0
        })
        return filtered
      })
    }
    return result
  }

  return trendData
}

function getWeekInfo(dateStr: string): { weekLabel: string; startDate: string; endDate: string } {
  const date = new Date(dateStr)
  const dayOfWeek = date.getDay()
  const diffToMonday = dayOfWeek === 0 ? 6 : dayOfWeek - 1
  const monday = new Date(date)
  monday.setDate(date.getDate() - diffToMonday)
  const sunday = new Date(monday)
  sunday.setDate(monday.getDate() + 6)

  const formatDate = (d: Date) => d.toISOString().split("T")[0]
  const weekNum = getWeekNumber(date)

  return {
    weekLabel: `W${weekNum}`,
    startDate: formatDate(monday),
    endDate: formatDate(sunday),
  }
}

function getWeekNumber(date: Date): number {
  const d = new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()))
  const dayNum = d.getUTCDay() || 7
  d.setUTCDate(d.getUTCDate() + 4 - dayNum)
  const yearStart = new Date(Date.UTC(d.getFullYear(), 0, 1))
  return Math.ceil((((d.getTime() - yearStart.getTime()) / 86400000) + 1) / 7)
}

export async function fetchCases(params: {
  startDate?: string
  endDate?: string
  types?: CaseType[]
  keyword?: string
  status?: "pending" | "reported" | "excluded" | "tracking"
  riskLevel?: "high" | "medium" | "low"
  id?: string
  name?: string
  triggerDateStart?: string
  triggerDateEnd?: string
  lastProcessDateStart?: string
  lastProcessDateEnd?: string
  page?: number
  pageSize?: number
}): Promise<{ list: CaseItem[]; total: number; page: number; pageSize: number }> {
  const resp = await fetch(MOCK_BASE)
  if (!resp.ok) throw new Error(`获取案例列表失败: ${resp.status}`)
  const data = await resp.json()
  let cases: CaseItem[] = data.cases || []

  if (params.startDate) {
    cases = cases.filter(item => item.triggerDate >= params.startDate!)
  }
  if (params.endDate) {
    cases = cases.filter(item => item.triggerDate <= params.endDate!)
  }
  if (params.types && params.types.length > 0) {
    cases = cases.filter(item => params.types!.includes(item.type))
  }
  if (params.status) {
    cases = cases.filter(item => item.status === params.status)
  }
  if (params.riskLevel) {
    cases = cases.filter(item => item.riskLevel === params.riskLevel)
  }
  if (params.id) {
    cases = cases.filter(item => item.id.toLowerCase().includes(params.id!.toLowerCase()))
  }
  if (params.name) {
    cases = cases.filter(item => item.name.toLowerCase().includes(params.name!.toLowerCase()))
  }
  if (params.triggerDateStart) {
    cases = cases.filter(item => item.triggerDate >= params.triggerDateStart!)
  }
  if (params.triggerDateEnd) {
    cases = cases.filter(item => item.triggerDate <= params.triggerDateEnd!)
  }
  if (params.lastProcessDateStart) {
    cases = cases.filter(item => item.lastProcessDate && item.lastProcessDate >= params.lastProcessDateStart!)
  }
  if (params.lastProcessDateEnd) {
    cases = cases.filter(item => item.lastProcessDate && item.lastProcessDate <= params.lastProcessDateEnd!)
  }
  if (params.keyword) {
    const keyword = params.keyword.toLowerCase()
    cases = cases.filter(item =>
      item.id.toLowerCase().includes(keyword) ||
      item.name.toLowerCase().includes(keyword)
    )
  }

  cases.sort((a, b) => {
    const dateCompare = new Date(b.triggerDate).getTime() - new Date(a.triggerDate).getTime()
    if (dateCompare === 0) {
      return Number(b.id) - Number(a.id)
    }
    return dateCompare
  })

  const total = cases.length
  const page = params.page || 1
  const pageSize = params.pageSize || 20
  const start = (page - 1) * pageSize
  const end = start + pageSize
  const list = cases.slice(start, end)

  return { list, total, page, pageSize }
}

export async function exportCases(params: {
  startDate?: string
  endDate?: string
  types?: CaseType[]
  keyword?: string
  status?: "pending" | "reported" | "excluded" | "tracking"
}): Promise<Blob> {
  const resp = await fetch(MOCK_BASE)
  if (!resp.ok) throw new Error(`导出案例失败: ${resp.status}`)
  const data = await resp.json()
  let filtered: CaseItem[] = data.cases || []

  if (params.startDate) {
    filtered = filtered.filter(item => item.triggerDate >= params.startDate!)
  }
  if (params.endDate) {
    filtered = filtered.filter(item => item.triggerDate <= params.endDate!)
  }
  if (params.types && params.types.length > 0) {
    filtered = filtered.filter(item => params.types!.includes(item.type))
  }
  if (params.keyword) {
    const keyword = params.keyword.toLowerCase()
    filtered = filtered.filter(item =>
      item.id.toLowerCase().includes(keyword) ||
      item.name.toLowerCase().includes(keyword)
    )
  }
  if (params.status) {
    filtered = filtered.filter(item => item.status === params.status)
  }

  const csvContent = [
    ["案例编号", "案例名称", "场景类型", "数据日期", "状态", "最近处理日期"],
    ...filtered.map((item: CaseItem) => [
      item.id,
      item.name,
      TYPE_MAPPING[item.type] || item.type,
      item.triggerDate,
      item.status === "pending" ? "待处理" : item.status === "reported" ? "上报" : item.status === "excluded" ? "排除" : "跟踪",
      item.lastProcessDate || ""
    ])
  ].map(row => row.join(",")).join("\n")

  return new Blob(["\uFEFF" + csvContent], { type: "text/csv;charset=utf-8" })
}