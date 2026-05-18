import type { ChartConfig } from "../api/types"

/** 安全地将任意值转为 number，失败返回默认值 */
function toNumber(val: unknown, fallback = 0): number {
  if (typeof val === "number") return Number.isFinite(val) ? val : fallback
  if (typeof val === "string") {
    const n = Number(val)
    return Number.isFinite(n) ? n : fallback
  }
  return fallback
}

/** 安全地将任意值转为 string */
function toString(val: unknown, fallback = ""): string {
  return typeof val === "string" ? val : fallback
}

/** 确保返回 unknown[] 数组 */
function ensureArray(val: unknown): unknown[] {
  return Array.isArray(val) ? val : []
}

export function buildEChartsOption(config: ChartConfig): object {
  const title = config.title
    ? { text: String(config.title), left: "center" as const }
    : undefined

  switch (config.type) {
    case "line":
    case "bar": {
      const xAxisData = (ensureArray(config.xAxis) as string[]).map((v) =>
        toString(v),
      )
      const safeSeries = ensureArray(config.series) as ChartConfig["series"]
      return {
        title,
        tooltip: { trigger: "axis" },
        xAxis: { type: "category", data: xAxisData },
        yAxis: { type: "value" },
        series: (safeSeries ?? []).map((s) => ({
          name: toString(s?.name),
          type: config.type,
          data: ensureArray(s?.data).map((v) => toNumber(v)),
        })),
      }
    }

    case "pie": {
      const raw = ensureArray(config.series?.[0]?.data)
      let pieData: Array<{ name: string; value: number }>

      if (
        raw.length > 0 &&
        typeof raw[0] === "object" &&
        raw[0] !== null
      ) {
        // 对象数组格式: [{ name: "x", value: 10 }]
        pieData = raw.map((item) => {
          const obj = item as Record<string, unknown>
          return {
            name: toString(obj["name"]),
            value: toNumber(obj["value"]),
          }
        })
      } else {
        // 纯数值数组格式: [10, 20, 30]
        const xAxisLabels = ensureArray(config.xAxis) as string[]
        pieData = raw.map((v, i) => ({
          name: toString(xAxisLabels[i], `项${i + 1}`),
          value: toNumber(v),
        }))
      }

      return {
        title,
        tooltip: { trigger: "item" },
        legend: { orient: "vertical", left: "left" },
        series: [
          {
            type: "pie",
            radius: "55%",
            center: ["50%", "55%"],
            data: pieData,
            emphasis: {
              itemStyle: {
                shadowBlur: 10,
                shadowOffsetX: 0,
                shadowColor: "rgba(0, 0, 0, 0.5)",
              },
            },
          },
        ],
      }
    }

    case "graph": {
      const safeNodes = ensureArray(config.nodes) as ChartConfig["nodes"]
      const safeLinks = ensureArray(config.links) as ChartConfig["links"]
      const safeCategories = ensureArray(config.categories) as ChartConfig["categories"]
      return {
        title,
        tooltip: {},
        legend: { data: (safeCategories ?? []).map((c) => toString(c?.name)) },
        series: [
          {
            type: "graph",
            layout: "force",
            roam: true,
            draggable: true,
            label: { show: true, position: "right", formatter: "{b}" },
            force: {
              repulsion: 300,
              edgeLength: [100, 200],
              gravity: 0.1,
            },
            data: (safeNodes ?? []).map((n) => ({
              id: toString(n?.id),
              name: toString(n?.name || n?.id),
              symbolSize: toNumber(n?.symbolSize, 30),
              category: n?.category,
            })),
            links: (safeLinks ?? []).map((l) => ({
              source: toString(l?.source),
              target: toString(l?.target),
              value: l?.value != null ? toNumber(l.value) : undefined,
            })),
            categories: (safeCategories ?? []).map((c) => ({
              name: toString(c?.name),
            })),
            emphasis: { focus: "adjacency" },
            lineStyle: { opacity: 0.9, width: 2, curveness: 0.1 },
          },
        ],
      }
    }

    default:
      return { title, tooltip: { trigger: "axis" } }
  }
}
