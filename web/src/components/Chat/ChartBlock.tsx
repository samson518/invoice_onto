import React from "react"
import ReactECharts from "echarts-for-react"
import type { ChartConfig } from "../../api/types"
import { buildEChartsOption } from "../../utils/chartOptionBuilder"

interface ChartBlockProps {
  config: ChartConfig
}

const SERIES_COUNT_FOR_COMPACT = 5

function isCompact(config: ChartConfig): boolean {
  if (config.type === "graph") return false
  const dataLen = config.xAxis?.length ?? config.series?.[0]?.data?.length ?? 0
  return dataLen <= SERIES_COUNT_FOR_COMPACT
}

/**
 * 浅比较两个 ChartConfig 是否相同。
 * 只比较影响渲染的关键字段，避免 JSON.stringify 的属性顺序问题。
 */
function isSameConfig(a: ChartConfig, b: ChartConfig): boolean {
  if (a.type !== b.type) return false
  if (a.title !== b.title) return false

  if (a.type === "graph" || b.type === "graph") {
    // graph 类型: 比较 nodes/links 长度 + 最后一项的 id
    const aNodes = a.nodes ?? []
    const bNodes = b.nodes ?? []
    const aLinks = a.links ?? []
    const bLinks = b.links ?? []
    if (aNodes.length !== bNodes.length || aLinks.length !== bLinks.length)
      return false
    if (aNodes.length > 0 && aNodes[aNodes.length - 1].id !== bNodes[bNodes.length - 1].id)
      return false
    if (aLinks.length > 0) {
      const al = aLinks[aLinks.length - 1]
      const bl = bLinks[bLinks.length - 1]
      if (al.source !== bl.source || al.target !== bl.target) return false
    }
  } else {
    // line/bar/pie: 比较 xAxis + series 数据
    const aX = a.xAxis
    const bX = b.xAxis
    if (aX?.length !== bX?.length) return false
    if (aX && aX.length > 0 && aX[aX.length - 1] !== bX![bX!.length - 1])
      return false

    const aS = a.series ?? []
    const bS = b.series ?? []
    if (aS.length !== bS.length) return false
    if (aS.length > 0) {
      const aLast = aS[aS.length - 1]
      const bLast = bS[bS.length - 1]
      if (aLast.name !== bLast.name) return false
      const aD = aLast.data ?? []
      const bD = bLast.data ?? []
      if (aD.length !== bD.length) return false
      if (aD.length > 0 && aD[aD.length - 1] !== bD[bD.length - 1])
        return false
    }
  }

  return true
}

export const ChartBlock = React.memo<ChartBlockProps>(
  ({ config }) => {
    const option = buildEChartsOption(config)
    const height = config.type === "graph" ? 650 : 400
    const compact = isCompact(config)
    const maxWidth = compact ? 620 : 940

    return (
      <div
        style={{
          margin: "12px 0",
          borderRadius: 8,
          overflow: "hidden",
          maxWidth,
        }}
      >
        <ReactECharts
          option={option}
          style={{ height, width: "100%" }}
          notMerge={true}
          lazyUpdate={true}
        />
      </div>
    )
  },
  (prev, next) => isSameConfig(prev.config, next.config),
)

ChartBlock.displayName = "ChartBlock"
