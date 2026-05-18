// ============================================================
// SSE 相关类型定义
// ============================================================

// SSE 事件类型（从后端接收）
export type SSEEvent =
  | { type: "thinking"; content: string }
  | { type: "text"; content: string }
  | { type: "tool_call"; id: string; name: string; args: Record<string, unknown>; label: string }
  | { type: "tool_result"; tool_call_id: string; name: string; label: string; status: string; content: string }
  | { type: "subagent_tool_call"; parent_tool_call_id: string; id: string; name: string; args: Record<string, unknown>; label: string }
  | { type: "subagent_tool_result"; parent_tool_call_id: string; tool_call_id: string; name: string; label: string; status: string; content: string }
  | { type: "subagent_thinking"; parent_tool_call_id: string; content: string }
  | { type: "subagent_text"; parent_tool_call_id: string; content: string }
  | { type: "skill_used"; name: string; description: string }
  | { type: "done" }

// 工具调用信息
export interface ToolCallInfo {
  id: string
  name: string
  args: Record<string, unknown>
  label: string
}

// 工具结果信息
export interface ToolResultInfo {
  toolCallId: string
  name: string
  label: string
  status: "success" | "error"
  content: string
}

// 思考过程
export interface ThinkingInfo {
  content: string
}

// 文本内容
export interface TextInfo {
  content: string
}

// 流式事件记录（前端存储，保持时间顺序）
export type StreamEvent =
  | { type: "thinking"; data: ThinkingInfo }
  | { type: "text"; data: TextInfo }
  | { type: "tool_call"; data: ToolCallInfo }
  | { type: "tool_result"; data: ToolResultInfo }
  | { type: "subagent_tool_call"; data: SubAgentToolCallInfo }
  | { type: "subagent_tool_result"; data: SubAgentToolResultInfo }
  | { type: "subagent_thinking"; data: SubAgentThinkingInfo }
  | { type: "subagent_text"; data: SubAgentTextInfo }
  | { type: "skill_used"; data: { name: string; description: string } }

// 子 Agent 工具调用信息
export interface SubAgentToolCallInfo {
  parentToolCallId: string
  id: string
  name: string
  args: Record<string, unknown>
  label: string
}

// 子 Agent 工具结果信息
export interface SubAgentToolResultInfo {
  parentToolCallId: string
  toolCallId: string
  name: string
  label: string
  status: "success" | "error"
  content: string
}

// 子 Agent 思考过程
export interface SubAgentThinkingInfo {
  parentToolCallId: string
  content: string
}

// 子 Agent 文本输出
export interface SubAgentTextInfo {
  parentToolCallId: string
  content: string
}

// ============================================================
// 原有类型定义
// ============================================================

export interface ChartConfig {
  type: "line" | "bar" | "pie" | "graph"
  title?: string
  xAxis?: string[]
  series?: Array<{
    name?: string
    data?: number[]
    type?: string
  }>
  nodes?: Array<{ id: string; name?: string; category?: number; symbolSize?: number }>
  links?: Array<{ source: string; target: string; value?: string }>
  categories?: Array<{ name: string }>
  [key: string]: unknown
}

export interface ChatMessage {
  id: string
  role: "user" | "assistant"
  content: string
  timestamp: number
  isStreaming?: boolean
  events?: StreamEvent[]     // 有序事件流
}

export interface Session {
  id: string
  title: string
  created_at: string
  updated_at: string
}

export type Segment =
  | { type: "text"; content: string }
  | { type: "chart"; index: number; config: ChartConfig }
  | { type: "chart_incomplete"; index: number; raw: string }

export type CaseType = "telecom_fraud" | "corruption" | "drug" | "gambling" | "underground_bank" | "fundraising" | "tax" | "smuggling" | "other"

export type CaseStatus = "pending" | "reported" | "excluded" | "tracking"

export type RiskLevel = "high" | "medium" | "low"

export type Granularity = "day" | "week" | "month"

export interface CaseItem {
  id: string
  sid: string
  name: string
  type: CaseType
  triggerDate: string
  status: CaseStatus
  riskLevel: RiskLevel
  lastProcessDate: string | null
}

export interface TrendData {
  date: string
  startDate?: string
  endDate?: string
  // 9种洗钱类型字段
  telecomFraudCount: number      // 电信诈骗
  corruptionCount: number        // 腐败洗钱
  drugCount: number              // 毒品洗钱
  gamblingCount: number          // 赌博洗钱
  undergroundBankCount: number   // 地下钱庄
  fundraisingCount: number       // 集资洗钱
  taxCount: number               // 涉税洗钱
  smugglingCount: number         // 走私洗钱
  otherCount?: number            // 其他
  // 统计字段
  pendingCount?: number
  highRiskCount?: number
  mediumRiskCount?: number
  lowRiskCount?: number
}

export interface SummaryData extends TrendData {
  mediumRiskCount: number
  lowRiskCount: number
}

export interface FetchCasesParams {
  startDate?: string
  endDate?: string
  types?: CaseType[]
  keyword?: string
  status?: CaseStatus
  id?: string
  name?: string
  triggerDateStart?: string
  triggerDateEnd?: string
  lastProcessDateStart?: string
  lastProcessDateEnd?: string
  page?: number
  pageSize?: number
}
