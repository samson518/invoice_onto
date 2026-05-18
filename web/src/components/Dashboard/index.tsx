import { useState, useEffect } from "react"
import CaseTable from "./CaseTable"
import PieChartByType from "./PieChartByType"
import MonthTrendChart from "./MonthTrendChart"
import RiskLevelBarChart from "./RiskLevelBarChart"
import { fetchSummary } from "../../api/dashboard"
import type { SummaryData } from "../../api/types"

const VERSION = "v1.2.0"

export default function Dashboard() {
  const [showCharts, setShowCharts] = useState(true)
  const [chartSummaryData, setChartSummaryData] = useState<SummaryData[]>([])

  useEffect(() => {
    const loadChartData = async () => {
      try {
        const data = await fetchSummary()
        setChartSummaryData(data)
      } catch (error) {
        console.error("加载图表数据失败:", error)
      }
    }
    loadChartData()
  }, [])

  return (
    <div style={{
      padding: "12px",
      height: "100%",
      display: "flex",
      flexDirection: "column",
      gap: "12px",
      overflow: "hidden",
      backgroundColor: "#f5f5f5",
      boxSizing: "border-box"
    }}>
      {/* 标题栏 + 折叠按钮 */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexShrink: 0 }}>
        <h1 style={{ fontSize: "18px", fontWeight: 600, margin: 0 }}>
          反洗钱案例大屏 <span style={{ fontSize: "12px", fontWeight: 400, color: "#999" }}>{VERSION}</span>
        </h1>
        <button
          onClick={() => setShowCharts(!showCharts)}
          style={{
            padding: "4px 12px",
            cursor: "pointer",
            border: "1px solid #d9d9d9",
            borderRadius: "4px",
            background: "#fff",
          }}
        >
          {showCharts ? "收起图表" : "展开图表"}
        </button>
      </div>

      {/* 可折叠区域：指标卡 + 三个图表 */}
      {showCharts && (
        <div style={{ display: "flex", gap: "12px", minHeight: "280px", flexShrink: 0 }}>
            <div style={{ flex: 1, background: "#fff", borderRadius: "6px", border: "1px solid #e8e8e8", overflow: "hidden" }}>
              <PieChartByType summary={chartSummaryData} />
            </div>
            <div style={{ flex: 2, background: "#fff", borderRadius: "6px", border: "1px solid #e8e8e8", overflow: "hidden" }}>
              <MonthTrendChart summary={chartSummaryData} />
            </div>
            <div style={{ flex: 1, background: "#fff", borderRadius: "6px", border: "1px solid #e8e8e8", overflow: "hidden" }}>
              <RiskLevelBarChart summary={chartSummaryData} />
            </div>
          </div>
      )}

      {/* 案例列表区域 */}
      <div style={{ flex: 1, minHeight: 0, background: "#fff", borderRadius: "6px", border: "1px solid #e8e8e8", overflow: "hidden" }}>
        <CaseTable />
      </div>
    </div>
  )
}
