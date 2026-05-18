import type { ChartConfig, Segment } from "../api/types"

/**
 * 匹配 chart 代码块起始标记: ```chart 后面可以跟换行或直接结束
 * 容错: ```chart / ```chart\n / ```chart\r\n
 */
const CHART_START_RE = /```chart[^\S\r\n]*\r?\n/

/**
 * 匹配 chart 代码块闭合标记: 换行 + 可选空白 + 三个反引号
 * 容错: \n``` / \n  ``` / \r\n```
 */
const CHART_END_RE = /\r?\n\s*```/

/** 缓存: 相同 content + isStreaming 直接返回上次结果 */
let _cacheKey = ""
let _cacheResult: Segment[] = []

export function parseContent(content: string, isStreaming: boolean): Segment[] {
  // 缓存命中: 内容和流式状态都没变，直接返回
  const cacheKey = `${isStreaming ? "1" : "0"}:${content}`
  if (cacheKey === _cacheKey) {
    return _cacheResult
  }

  const result = doParse(content, isStreaming)

  _cacheKey = cacheKey
  _cacheResult = result
  return result
}

function doParse(content: string, isStreaming: boolean): Segment[] {
  const segments: Segment[] = []
  let remaining = content
  let chartIndex = 0

  while (remaining.length > 0) {
    const startMatch = remaining.match(CHART_START_RE)

    if (!startMatch) {
      // 没有更多 chart 块，剩余内容作为 text 段
      if (remaining.trim()) {
        segments.push({ type: "text", content: remaining })
      }
      break
    }

    const startIdx = startMatch.index!
    const startTagLen = startMatch[0].length

    // 起始标记前的文本作为 text 段
    if (startIdx > 0) {
      segments.push({ type: "text", content: remaining.substring(0, startIdx) })
    }

    // 起始标记之后的内容
    const afterStart = remaining.substring(startIdx + startTagLen)
    const endMatch = afterStart.match(CHART_END_RE)

    if (!endMatch) {
      // 未找到闭合标记
      if (isStreaming) {
        // 正在流式传输，可能是 JSON 还没传完
        segments.push({ type: "chart_incomplete", index: chartIndex, raw: afterStart })
      } else {
        // 流式结束但仍未闭合，降级为文本
        segments.push({
          type: "text",
          content: "```chart\n" + afterStart,
        })
      }
      break
    }

    // 提取闭合标记之间的 JSON 字符串
    const endIdx = endMatch.index!
    const jsonStr = afterStart.substring(0, endIdx)

    try {
      const config: ChartConfig = JSON.parse(jsonStr)
      segments.push({ type: "chart", index: chartIndex, config })
    } catch {
      // JSON 解析失败，降级为文本
      const endTag = endMatch[0]
      segments.push({
        type: "text",
        content: "```chart\n" + jsonStr + endTag,
      })
    }

    chartIndex++
    // 跳过闭合标记之后继续扫描
    remaining = afterStart.substring(endIdx + endMatch[0].length)
  }

  return segments
}

/** 重置缓存（切换会话时调用） */
export function resetParseCache(): void {
  _cacheKey = ""
  _cacheResult = []
}
