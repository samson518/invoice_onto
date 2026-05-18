import { useEffect, useRef } from 'react'
import * as echarts from 'echarts'
import type { SummaryData } from '../../api/types'

interface PieChartByTypeProps {
  summary: SummaryData[]
}

const TYPE_COLORS: Record<string, string> = {
  telecom_fraud: '#52c41a',
  corruption: '#1890ff',
  drug: '#722ed1',
  gambling: '#eb2f96',
  underground_bank: '#1677ff',
  fundraising: '#fa8c16',
  tax: '#faad14',
  smuggling: '#a0d911',
  other: '#d48806',
}

const TYPE_LABELS: Record<string, string> = {
  telecom_fraud: '电信诈骗',
  corruption: '腐败洗钱',
  drug: '毒品洗钱',
  gambling: '赌博洗钱',
  underground_bank: '地下钱庄',
  fundraising: '集资洗钱',
  tax: '涉税洗钱',
  smuggling: '走私洗钱',
  other: '其他',
}

export default function PieChartByType({ summary }: PieChartByTypeProps) {
  const chartRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!chartRef.current) return
    
    const container = chartRef.current
    const chart = echarts.init(container)

    const handleResize = () => {
      chart.resize()
    }

    window.addEventListener('resize', handleResize)

    const currentYear = new Date().getFullYear()
    const yearData = summary.filter(s => s.date.startsWith(`${currentYear}-`))
    
    if (yearData.length === 0) {
      chart.setOption({
        tooltip: { trigger: 'item', formatter: '{b}: {d}%' },
        series: [],
      })
      return () => {
        window.removeEventListener('resize', handleResize)
        chart.dispose()
      }
    }

    const ytd = yearData.reduce(
      (acc, m) => ({
        telecom_fraud: acc.telecom_fraud + (m.telecomFraudCount || 0),
        corruption: acc.corruption + (m.corruptionCount || 0),
        drug: acc.drug + (m.drugCount || 0),
        gambling: acc.gambling + (m.gamblingCount || 0),
        underground_bank: acc.underground_bank + (m.undergroundBankCount || 0),
        fundraising: acc.fundraising + (m.fundraisingCount || 0),
        tax: acc.tax + (m.taxCount || 0),
        smuggling: acc.smuggling + (m.smugglingCount || 0),
        other: acc.other + (m.otherCount || 0),
      }),
      { 
        telecom_fraud: 0, 
        corruption: 0, 
        drug: 0, 
        gambling: 0, 
        underground_bank: 0, 
        fundraising: 0, 
        tax: 0, 
        smuggling: 0, 
        other: 0 
      }
    )

    const pieData = [
      { name: TYPE_LABELS['telecom_fraud'], value: ytd.telecom_fraud, itemStyle: { color: TYPE_COLORS['telecom_fraud'] } },
      { name: TYPE_LABELS['corruption'], value: ytd.corruption, itemStyle: { color: TYPE_COLORS['corruption'] } },
      { name: TYPE_LABELS['drug'], value: ytd.drug, itemStyle: { color: TYPE_COLORS['drug'] } },
      { name: TYPE_LABELS['gambling'], value: ytd.gambling, itemStyle: { color: TYPE_COLORS['gambling'] } },
      { name: TYPE_LABELS['underground_bank'], value: ytd.underground_bank, itemStyle: { color: TYPE_COLORS['underground_bank'] } },
      { name: TYPE_LABELS['fundraising'], value: ytd.fundraising, itemStyle: { color: TYPE_COLORS['fundraising'] } },
      { name: TYPE_LABELS['tax'], value: ytd.tax, itemStyle: { color: TYPE_COLORS['tax'] } },
      { name: TYPE_LABELS['smuggling'], value: ytd.smuggling, itemStyle: { color: TYPE_COLORS['smuggling'] } },
      { name: TYPE_LABELS['other'], value: ytd.other, itemStyle: { color: TYPE_COLORS['other'] } },
    ].filter(item => item.value > 0)

    if (pieData.length === 0) {
      chart.setOption({
        tooltip: { trigger: 'item', formatter: '{b}: {d}%' },
        series: [],
      })
      return () => {
        window.removeEventListener('resize', handleResize)
        chart.dispose()
      }
    }

    chart.setOption({
      tooltip: { 
        trigger: 'item', 
        formatter: '{b}: {c} ({d}%)',
        backgroundColor: 'rgba(255, 255, 255, 0.95)',
        borderColor: '#e8e8e8',
        borderWidth: 1,
        textStyle: {
          color: '#333',
        },
      },
      legend: {
        show: false,
      },
      series: [
        {
          type: 'pie',
          radius: ['55%', '75%'],
          center: ['50%', '50%'],
          avoidLabelOverlap: true,
          zlevel: 1,
          label: {
            show: true,
            position: 'outside',
            formatter: '{b}\n{d}%',
            lineHeight: 14,
            fontSize: 10,
            color: '#333',
            fontWeight: 'normal',
            padding: [2, 4, 2, 4],
            overflow: 'none',
            alignTo: 'labelLine',
            minMargin: 4,
            zlevel: 2,
          },
          labelLine: {
            show: true,
            length: 6,
            length2: 15,
            smooth: true,
            lineStyle: {
              width: 1,
              type: 'solid',
              color: '#999',
            },
            zlevel: 2,
          },
          emphasis: {
            scale: true,
            scaleSize: 8,
            itemStyle: {
              shadowBlur: 10,
              shadowOffsetX: 0,
              shadowColor: 'rgba(0, 0, 0, 0.2)',
            },
          },
          data: pieData,
        },
      ],
    })

    return () => {
      window.removeEventListener('resize', handleResize)
      chart.dispose()
    }
  }, [summary])

  return (
    <div style={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
      <div style={{ padding: '8px 12px', borderBottom: '1px solid #e8e8e8' }}>
        <span>案例类型分布（{new Date().getFullYear()}年）</span>
      </div>
      <div ref={chartRef} style={{ flex: 1, minHeight: '200px' }} />
    </div>
  )
}