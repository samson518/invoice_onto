import { useRef, useEffect, useCallback } from "react"
import * as echarts from "echarts"
import { useDashboardStore } from "../../store/dashboardStore"

export default function TimelineOverview() {
  const { summary, showChart } = useDashboardStore()
  const chartRef = useRef<HTMLDivElement>(null)
  const chartInstance = useRef<echarts.ECharts | null>(null)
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

    if (!chartInstance.current) {
      chartInstance.current = echarts.init(containerEl, undefined, {
        width: offsetW,
        height: offsetH,
      })
    } else {
      chartInstance.current.resize({
        width: offsetW,
        height: offsetH,
      })
    }

    if (!summary || summary.length === 0) {
      chartInstance.current.setOption({
        title: { text: "暂无数据", left: "center", top: "center" },
        xAxis: { type: "category", data: [] },
        yAxis: { type: "value" },
        series: [],
      }, true)
      return
    }

    const monthLabels = summary.map((item) => {
      const month = item.date.split("-")[1]
      return `${month}月`
    })

    const totalData = summary.map((item) =>
    (item.undergroundBankCount || 0) + (item.telecomFraudCount || 0) + (item.otherCount || 0)
  )

    const option: echarts.EChartsOption = {
      tooltip: {
        trigger: "axis",
        appendToBody: true,
        formatter: (params: any) => {
          if (!params || params.length === 0) return ""
          const param = params[0]
          const dataIndex = param.dataIndex
          const monthData = summary[dataIndex]
          if (!monthData) return ""

          const total = (monthData.undergroundBankCount || 0) +
                       (monthData.telecomFraudCount || 0) +
                       (monthData.otherCount || 0)

          return `
            <div style="font-size: 12px;">
              <div style="font-weight: 600; margin-bottom: 4px;">${monthData.date}</div>
              <div>地下钱庄: ${monthData.undergroundBankCount || 0}</div>
              <div>电信诈骗: ${monthData.telecomFraudCount || 0}</div>
              <div>其他: ${monthData.otherCount || 0}</div>
              <div style="border-top: 1px solid #ccc; margin-top: 4px; padding-top: 4px; font-weight: 600;">
                合计: ${total}
              </div>
            </div>
          `
        },
      },
      grid: {
        left: "3%",
        right: "4%",
        bottom: "3%",
        top: "10%",
        containLabel: true,
      },
      xAxis: {
        type: "category",
        data: monthLabels,
        axisLabel: {
          fontSize: 11,
        },
        axisTick: {
          alignWithLabel: true,
        },
      },
      yAxis: {
        type: "value",
        axisLabel: {
          fontSize: 11,
        },
        splitLine: {
          lineStyle: {
            type: "dashed",
            opacity: 0.3,
          },
        },
      },
      series: [
        {
          name: "案例总数",
          type: "line",
          smooth: true,
          areaStyle: {
            color: {
              type: "linear",
              x: 0,
              y: 0,
              x2: 0,
              y2: 1,
              colorStops: [
                { offset: 0, color: "rgba(22, 119, 255, 0.5)" },
                { offset: 1, color: "rgba(22, 119, 255, 0.1)" },
              ],
            },
          },
          lineStyle: {
            color: "#1677ff",
            width: 2,
          },
          itemStyle: {
            color: "#1677ff",
          },
          data: totalData,
        },
      ],
    }

    chartInstance.current.setOption(option, true)

    chartInstance.current.off("click")
    chartInstance.current.on("click", (params: any) => {
      const state = useDashboardStore.getState()
      const currentSummary = state.summary
      const dataIndex = params.dataIndex
      const item = currentSummary[dataIndex]
      if (!item) return

      const year = "2026"
      const month = item.date.split("-")[1]
      const daysInMonth = new Date(parseInt(year), parseInt(month), 0).getDate()
      const startDate = `${year}-${month}-01`
      const endDate = `${year}-${month}-${daysInMonth}`

      console.log("[TimelineOverview] 点击月份:", item.date, "日期范围:", [startDate, endDate])
      state.setDateRange([startDate, endDate])
      state.setGranularity("week")
      state.fetchTrendData()
      state.fetchCaseList()
      state.fetchSummaryData()
    })
  }, [summary])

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
  }, [summary, showChart, initChart])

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
      <div style={{ padding: "12px 16px", borderBottom: "1px solid #e8e8e8", fontSize: "14px", fontWeight: 600, color: "#262626", flexShrink: 0, display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <span>全年趋势概览</span>
        <span style={{ fontSize: "12px", fontWeight: 400, color: "#999" }}>点击某月查看该月详情</span>
      </div>
      <div style={{ flex: 1, padding: "8px", minHeight: 0 }}>
        <div ref={chartRef} style={{ width: "100%", height: "100%" }} />
      </div>
    </div>
  )
}
