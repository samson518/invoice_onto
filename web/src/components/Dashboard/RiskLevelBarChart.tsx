import { useEffect, useRef } from 'react'
import * as echarts from 'echarts'
import type { SummaryData } from '../../api/types'

interface RiskLevelBarChartProps {
  summary: SummaryData[]
}

export default function RiskLevelBarChart({ summary }: RiskLevelBarChartProps) {
  const chartRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!chartRef.current || !summary.length) return
    const chart = echarts.init(chartRef.current)
    const year2026 = summary.filter(s => s.date.startsWith('2026-'))
    const high = year2026.reduce((sum, m) => sum + (m.highRiskCount || 0), 0)
    const medium = year2026.reduce((sum, m) => sum + (m.mediumRiskCount || 0), 0)
    const low = year2026.reduce((sum, m) => sum + (m.lowRiskCount || 0), 0)
    
    chart.setOption({
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      xAxis: { type: 'category', data: ['高风险', '中风险', '低风险'] },
      yAxis: { type: 'value', name: '案例数量' },
      series: [{ 
        type: 'bar', 
        data: [
          { value: high, itemStyle: { color: '#ff4d4f', borderRadius: [4, 4, 0, 0] } },
          { value: medium, itemStyle: { color: '#faad14', borderRadius: [4, 4, 0, 0] } },
          { value: low, itemStyle: { color: '#52c41a', borderRadius: [4, 4, 0, 0] } },
        ],
      }],
    })
    return () => chart.dispose()
  }, [summary])

  return (
    <div style={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
      <div style={{ padding: '8px 12px', borderBottom: '1px solid #e8e8e8' }}>风险等级分布（2026年）</div>
      <div ref={chartRef} style={{ flex: 1 }} />
    </div>
  )
}
