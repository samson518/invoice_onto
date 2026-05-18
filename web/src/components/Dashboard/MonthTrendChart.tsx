import { useEffect, useRef, useState } from 'react'
import * as echarts from 'echarts'
import { Checkbox, Space } from 'antd'
import type { SummaryData } from '../../api/types'

interface MonthTrendChartProps {
  summary: SummaryData[]
}

const TYPE_MAPPING: Record<string, { name: string; color: string; dataKey: keyof SummaryData }> = {
  telecom_fraud: { name: '电信诈骗', color: '#52c41a', dataKey: 'telecomFraudCount' },
  corruption: { name: '腐败洗钱', color: '#1890ff', dataKey: 'corruptionCount' },
  drug: { name: '毒品洗钱', color: '#722ed1', dataKey: 'drugCount' },
  gambling: { name: '赌博洗钱', color: '#eb2f96', dataKey: 'gamblingCount' },
  underground_bank: { name: '地下钱庄', color: '#1677ff', dataKey: 'undergroundBankCount' },
  fundraising: { name: '集资洗钱', color: '#fa8c16', dataKey: 'fundraisingCount' },
  tax: { name: '涉税洗钱', color: '#faad14', dataKey: 'taxCount' },
  smuggling: { name: '走私洗钱', color: '#a0d911', dataKey: 'smugglingCount' },
  other: { name: '其他', color: '#d48806', dataKey: 'otherCount' },
}

export default function MonthTrendChart({ summary }: MonthTrendChartProps) {
  const chartRef = useRef<HTMLDivElement>(null)
  const [selected, setSelected] = useState(Object.keys(TYPE_MAPPING))
  const [showTotal, setShowTotal] = useState(false)

  useEffect(() => {
    if (!chartRef.current || !summary.length) return
    const chart = echarts.init(chartRef.current)
    
    const months: string[] = []
    const start = new Date(2025, 4, 1)
    const end = new Date(2026, 3, 1)
    for (let d = new Date(start); d <= end; d.setMonth(d.getMonth() + 1)) {
      months.push(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`)
    }
    
    const total = months.map(m => {
      const s = summary.find(s => s.date === m)
      return (s?.telecomFraudCount || 0) + 
             (s?.corruptionCount || 0) + 
             (s?.drugCount || 0) + 
             (s?.gamblingCount || 0) + 
             (s?.undergroundBankCount || 0) + 
             (s?.fundraisingCount || 0) + 
             (s?.taxCount || 0) + 
             (s?.smugglingCount || 0) + 
             (s?.otherCount || 0)
    })
    
    const series: any[] = []
    selected.forEach(type => {
      const mapping = TYPE_MAPPING[type]
      const data = months.map(m => {
        const s = summary.find(s => s.date === m)
        return s?.[mapping.dataKey] || 0
      })
      series.push({ 
        name: mapping.name, 
        type: 'line', 
        data, 
        smooth: true,
        lineStyle: { color: mapping.color, width: 2 },
        itemStyle: { color: mapping.color },
        animationDuration: 800,
        animationEasing: 'cubicOut',
      })
    })
    
    if (showTotal) {
      series.push({ 
        name: '总数', 
        type: 'line', 
        data: total, 
        smooth: true,
        lineStyle: { width: 3, type: 'dashed', color: '#333' },
        itemStyle: { color: '#333' },
        animationDuration: 800,
        animationEasing: 'cubicOut',
        zlevel: 10,
      })
    }
    
    const allData = showTotal ? [...series.map(s => s.data).flat(), ...total] : series.map(s => s.data).flat()
    const maxValue = Math.max(...allData)
    const padding = maxValue * 0.15
    
    chart.setOption({
      tooltip: { 
        trigger: 'axis',
        transitionDuration: 300,
      },
      legend: { 
        data: series.map(s => s.name), 
        top: 0,
        animationDuration: 300,
      },
      grid: { 
        left: '3%', 
        right: '4%', 
        bottom: '3%', 
        top: '15%', 
        containLabel: true 
      },
      xAxis: { 
        type: 'category', 
        data: months, 
        axisLabel: { rotate: 30, fontSize: 10 },
        animationDuration: 300,
      },
      yAxis: { 
        type: 'value',
        min: 0,
        max: maxValue + padding,
        axisLabel: {
          fontSize: 10,
        },
        splitLine: {
          lineStyle: {
            type: 'dashed',
            color: '#e8e8e8',
          }
        },
        animationDuration: 500,
        animationEasing: 'cubicOut',
      },
      series,
      animationDuration: 800,
      animationEasingUpdate: 'cubicOut',
    })

    const handleResize = () => {
      chart.resize()
    }
    
    window.addEventListener('resize', handleResize)
    
    return () => {
      window.removeEventListener('resize', handleResize)
      chart.dispose()
    }
  }, [summary, selected, showTotal])

  const toggle = (key: string) => {
    setSelected(prev => prev.includes(key) ? prev.filter(k => k !== key) : [...prev, key])
  }

  return (
    <div style={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
      <div style={{ padding: '8px 12px', borderBottom: '1px solid #e8e8e8' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <span>月度趋势（2025.05 - 2026.04）</span>
          <Checkbox 
            checked={showTotal} 
            onChange={(e) => setShowTotal(e.target.checked)}
          >
            显示总数
          </Checkbox>
        </div>
        <Space size="small" style={{ marginTop: 4, flexWrap: 'wrap' }}>
          <Checkbox checked={selected.includes('telecom_fraud')} onChange={() => toggle('telecom_fraud')}>电信诈骗</Checkbox>
          <Checkbox checked={selected.includes('corruption')} onChange={() => toggle('corruption')}>腐败洗钱</Checkbox>
          <Checkbox checked={selected.includes('drug')} onChange={() => toggle('drug')}>毒品洗钱</Checkbox>
          <Checkbox checked={selected.includes('gambling')} onChange={() => toggle('gambling')}>赌博洗钱</Checkbox>
          <Checkbox checked={selected.includes('underground_bank')} onChange={() => toggle('underground_bank')}>地下钱庄</Checkbox>
          <Checkbox checked={selected.includes('fundraising')} onChange={() => toggle('fundraising')}>集资洗钱</Checkbox>
          <Checkbox checked={selected.includes('tax')} onChange={() => toggle('tax')}>涉税洗钱</Checkbox>
          <Checkbox checked={selected.includes('smuggling')} onChange={() => toggle('smuggling')}>走私洗钱</Checkbox>
          <Checkbox checked={selected.includes('other')} onChange={() => toggle('other')}>其他</Checkbox>
        </Space>
      </div>
      <div ref={chartRef} style={{ flex: 1, minHeight: 200 }} />
    </div>
  )
}
