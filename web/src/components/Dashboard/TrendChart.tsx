import { useRef, useEffect, useCallback, useState } from "react"
import * as echarts from "echarts"
import { useDashboardStore } from "../../store/dashboardStore"
import { Segmented } from "antd"

export default function TrendChart() {
  const { trendData, filters, showChart } = useDashboardStore()
  const chartRef = useRef<HTMLDivElement>(null)
  const chartInstance = useRef<echarts.ECharts | null>(null)
  const [chartError, setChartError] = useState<string>("")
  const [chartType, setChartType] = useState<"bar" | "line">("bar")
  const isMountedRef = useRef(false)

  const initChart = useCallback(() => {
    if (!isMountedRef.current) {
      return
    }

    if (!chartRef.current) {
      return
    }

    const containerEl = chartRef.current
    const offsetH = containerEl.offsetHeight
    const offsetW = containerEl.offsetWidth

    if (offsetH === 0 || offsetW === 0) {
      return
    }

    setChartError("")

    if (!chartInstance.current) {
      try {
        chartInstance.current = echarts.init(containerEl, undefined, {
          width: offsetW,
          height: offsetH,
        })
      } catch (error) {
        setChartError(`创建图表实例失败: ${error}`)
        return
      }
    } else {
      chartInstance.current.resize({
        width: offsetW,
        height: offsetH,
      })
    }

    if (!trendData || trendData.length === 0) {
      chartInstance.current.setOption({
        title: { text: "暂无数据", left: "center", top: "center" },
        xAxis: { type: "category", data: [] },
        yAxis: { type: "value" },
        series: [],
      }, true)
      return
    }

    const granularity = filters.granularity || "week"

    const formatDateLabel = (item: typeof trendData[0]) => {
      if (granularity === "week") {
        const weekNum = item.date.replace("W", "")
        return `W${weekNum}`
      }
      if (granularity === "month") {
        return item.date
      }
      return item.date.substring(5)
    }

    const dates = trendData.map((item) => formatDateLabel(item))
    
    const selectedTypes = filters.selectedTypes
    
    const TYPE_MAPPING: Record<string, { name: string; color: string; dataKey: keyof typeof trendData[0] }> = {
      telecom_fraud: { name: "电信诈骗", color: "#52c41a", dataKey: "telecomFraudCount" },
      corruption: { name: "腐败洗钱", color: "#1890ff", dataKey: "corruptionCount" },
      drug: { name: "毒品洗钱", color: "#722ed1", dataKey: "drugCount" },
      gambling: { name: "赌博洗钱", color: "#eb2f96", dataKey: "gamblingCount" },
      underground_bank: { name: "地下钱庄", color: "#1677ff", dataKey: "undergroundBankCount" },
      fundraising: { name: "集资洗钱", color: "#fa8c16", dataKey: "fundraisingCount" },
      tax: { name: "涉税洗钱", color: "#faad14", dataKey: "taxCount" },
      smuggling: { name: "走私洗钱", color: "#a0d911", dataKey: "smugglingCount" },
      other: { name: "其他", color: "#d48806", dataKey: "otherCount" },
    }

    const activeTypes = selectedTypes.length === 0 ? Object.keys(TYPE_MAPPING) : selectedTypes
    const typeColors: Record<string, string> = {
      telecom_fraud: "#52c41a",
      corruption: "#1890ff",
      drug: "#722ed1",
      gambling: "#eb2f96",
      underground_bank: "#1677ff",
      fundraising: "#fa8c16",
      tax: "#faad14",
      smuggling: "#a0d911",
      other: "#d48806",
    }

    const legendData: string[] = activeTypes.map(t => TYPE_MAPPING[t]?.name || t)
    
    const allValues: number[] = []
    activeTypes.forEach(type => {
      const dataKey = TYPE_MAPPING[type]?.dataKey || "otherCount"
      const data = trendData.map((item) => (item[dataKey] as number) ?? 0)
      allValues.push(...data)
    })
    
    const minValue = allValues.length > 0 ? Math.min(...allValues) : 0
    const maxValue = allValues.length > 0 ? Math.max(...allValues) : 10
    const yAxisMin = Math.max(0, minValue - 5)
    const yAxisMax = maxValue + 10

    const series: echarts.SeriesOption[] = activeTypes.map(type => {
      const mapping = TYPE_MAPPING[type]
      const dataKey = mapping?.dataKey || "otherCount"
      const data = trendData.map((item) => (item[dataKey] as number) ?? 0)
      
      return {
        name: mapping?.name || type,
        type: chartType,
        data,
        itemStyle: {
          color: typeColors[type] || "#999",
        },
        lineStyle: chartType === "line" ? { width: 2 } : undefined,
        label: {
          show: true,
          position: chartType === "bar" ? "top" : "right",
          fontSize: 11,
        },
        smooth: chartType === "line",
      }
    })

    const option: echarts.EChartsOption = {
      tooltip: {
        trigger: "axis",
        axisPointer: {
          type: chartType === "bar" ? "shadow" : "cross",
        },
      },
      legend: {
        data: legendData,
        top: 0,
        textStyle: {
          fontSize: 12,
        },
      },
      grid: {
        left: "3%",
        right: "4%",
        bottom: "3%",
        top: "25%",
        containLabel: true,
      },
      xAxis: {
        type: "category",
        data: dates,
        axisLabel: {
          fontSize: 11,
          rotate: dates.length > 7 ? 30 : 0,
        },
      },
      yAxis: {
        type: "value",
        min: yAxisMin,
        max: yAxisMax,
        axisLabel: {
          fontSize: 11,
        },
      },
      series,
    }

    try {
      chartInstance.current.setOption(option, true)
      setChartError("")
    } catch (error) {
      setChartError(`设置图表配置失败: ${error}`)
      return
    }

    chartInstance.current.off("click")
    chartInstance.current.on("click", (params: any) => {
      const state = useDashboardStore.getState()
      const currentTrendData = state.trendData
      const currentFilters = state.filters
      const index = params.dataIndex
      const item = currentTrendData[index]
      if (!item) return

      let startDate: string
      let endDate: string

      if (currentFilters.granularity === "week") {
        startDate = item.startDate || ""
        endDate = item.endDate || ""
      } else if (currentFilters.granularity === "month") {
        startDate = item.startDate || `${item.date}-01`
        endDate = item.endDate || `${item.date}-31`
      } else {
        startDate = item.date
        endDate = item.date
      }

      console.log("[TrendChart] 点击柱状图，粒度:", currentFilters.granularity, "日期范围:", [startDate, endDate])
      state.setDateRange([startDate, endDate])
      state.fetchTrendData()
      state.fetchCaseList()
      state.fetchSummaryData()
    })
  }, [trendData, filters.selectedTypes, filters.granularity, chartType])

  useEffect(() => {
    isMountedRef.current = true

    requestAnimationFrame(() => {
      initChart()
    })

    const resizeObserver = new ResizeObserver(() => {
      if (isMountedRef.current) {
        initChart()
      }
    })

    if (chartRef.current) {
      resizeObserver.observe(chartRef.current)
    }

    return () => {
      isMountedRef.current = false
      resizeObserver.disconnect()
    }
  }, [trendData, filters.selectedTypes, filters.granularity, showChart, initChart])

  useEffect(() => {
    const handleResize = () => {
      if (isMountedRef.current) {
        initChart()
      }
    }

    window.addEventListener("resize", handleResize)

    return () => {
      window.removeEventListener("resize", handleResize)
    }
  }, [initChart])

  useEffect(() => {
    return () => {
      if (chartInstance.current) {
        chartInstance.current.dispose()
        chartInstance.current = null
      }
    }
  }, [])

  return (
    <div style={{ height: "100%", display: "flex", flexDirection: "column" }}>
      <div style={{ padding: "12px 16px", borderBottom: "1px solid #e8e8e8", fontSize: "14px", fontWeight: 600, color: "#262626", flexShrink: 0, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        案例趋势图
        <Segmented
          options={[
            { label: "柱状图", value: "bar" },
            { label: "折线图", value: "line" },
          ]}
          value={chartType}
          onChange={(value) => setChartType(value as "bar" | "line")}
          size="small"
        />
      </div>
      <div style={{ flex: 1, minHeight: 0, position: "relative" }}>
        <div ref={chartRef} style={{ position: "absolute", top: 0, left: 0, right: 0, bottom: 0 }} />
        {chartError && (
          <div style={{
            position: "absolute",
            top: 0,
            left: 0,
            right: 0,
            bottom: 0,
            padding: "20px",
            color: "#ff4d4f",
            fontSize: "14px",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            backgroundColor: "rgba(255, 255, 255, 0.9)",
            zIndex: 10,
          }}>
            错误: {chartError}
          </div>
        )}
      </div>
    </div>
  )
}
