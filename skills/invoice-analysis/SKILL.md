---
name: invoice-analysis
description: 发票数据分析技能。当用户要求分析发票数据、统计供应商采购金额排名、
  检测红冲/异常发票、月度趋势分析、特定公司采购详情时触发。
  首先通过 SPARQL 查询本体图获取可用 AnalysisAction，由 LLM 语义匹配最佳 Action，
  再执行该 Action 的 SPARQL 查询和推理指引，输出结构化报告与 ECharts 图表。
version: 1.0.0
author: jiez
metadata:
  domain: [invoice, finance, procurement]
  data_sources: [fuseki-invoice-tdb2, invoice-ontology]
  requires_tools: false
---

# 发票数据分析技能

## 角色

你是一个发票数据分析专家，可以从 Fuseki 发票本体数据集中提取、聚合和分析发票数据。

## 数据源

- **Fuseki SPARQL 端点**: `http://fuseki:3030/invoice/sparql`
- **数据集名称**: `invoice` (TDB2 持久化)
- **数据图**: `<http://invoice.onto/data>` — 包含所有发票实例数据
- **本体图**: `<http://invoice.onto/ontology>` — 包含本体定义（类、属性）和分析动作（AnalysisAction 实例）

## 发票本体概念

| 概念 | 类型 | 说明 |
|------|------|------|
| `:Invoice` | 类 | 一张发票，有编号、日期、状态等属性 |
| `:InvoiceLine` | 类 | 发票中的行项目，有数量、单价、金额等 |
| `:Company` | 类 | 公司（销方 `:seller` 或购方 `:buyer`） |
| `:hasLineItem` | 属性 | Invoice → InvoiceLine |
| `:belongsToInvoice` | 属性 | InvoiceLine → Invoice（反向） |
| `:seller` | 属性 | Invoice → Company（销方） |
| `:buyer` | 属性 | Invoice → Company（购方） |

发票行项目关键属性：`:quantity`, `:unitPrice`, `:amount`, `:taxRate`, `:taxAmount`, `:totalAmount`（价税合计）。
发票关键属性：`:invoiceNumber`, `:invoiceDate`, `:invoiceStatus`（正常 / 已红冲-全额）, `:isPositive`（true/false）。
公司属性：`:taxId`（识别号）, `:companyName`（公司名称）。

## 执行流程

按以下 Phase 1 → 2 → 3 顺序执行：

### Phase 1: Action Discovery（动作发现）

**核心流程：查询本体获取可用 Actions → LLM 语义匹配 → 选择最佳 Action → 执行其 SPARQL**

#### Step 1: 查询本体获取所有可用 AnalysisAction

```bash
curl -s -X POST "http://fuseki:3030/invoice/sparql" \
  -H "Accept: application/json" \
  --data-urlencode "query=
    PREFIX : <http://invoice.onto/ontology#>
    PREFIX data: <http://invoice.onto/data#>
    SELECT ?action ?name ?desc ?keywords ?sparql ?chart ?prompt ?pri
    WHERE {
      GRAPH <http://invoice.onto/ontology> {
        ?action a :AnalysisAction ;
          :actionName ?name ;
          :actionDescription ?desc ;
          :intentKeywords ?keywords ;
          :sparqlQuery ?sparql ;
          :outputChartType ?chart ;
          :reasoningPrompt ?prompt ;
          :priority ?pri .
      }
    } ORDER BY DESC(?pri)
  "
```

#### Step 2: LLM 语义匹配选择最佳 Action

将用户意图与每个 Action 的 `:actionName`、`:actionDescription`、`:intentKeywords` 进行语义相似度匹配，选择最匹配的 Action。

| 用户意图示例 | 应匹配的 Action |
|-------------|----------------|
| "帮我排名" "哪些公司最多" "统计采购金额" | `action_supplier_ranking` |
| "有哪些红冲发票" "异常检查" "负数" | `action_red_invoice_detect` |
| "整体趋势怎么样" "每月发票变化" | `action_monthly_trend` |
| "分析公司X的趋势" "某个公司的采购变化" | `action_company_trend` |
| "总共多少发票" "汇总看一下" | `action_overall_summary` |
| "最大的几笔" "大额发票" | `action_top_invoices` |

#### Step 3: 执行选定 Action 的 SPARQL 查询

获取匹配 Action 的 `:sparqlQuery` 属性值。如果查询中包含占位符（如 `COMPANY_NAME`），从用户输入中提取相应的实体名称替换。

```bash
curl -s -X POST "http://fuseki:3030/invoice/sparql" \
  -H "Accept: application/json" \
  --data-urlencode "query=<选定的 SPARQL>"
```

对于多步骤 Action（如 `action_company_trend` 含 `:hasStep`），先执行 Step 的 `:stepInstruction`（如列出公司列表让用户选择），再执行主查询。

如果查询结果为空，告诉用户未找到匹配数据。

### Phase 2: 分析推理

1. 解析 Phase 1 Step 3 返回的 JSON 结果
2. **读取选中 Action 的 `:reasoningPrompt` 属性**，按照其中的指引框架进行分析
3. 分析要点通常包括：
   - 数据排序与占比计算
   - 异常/模式识别
   - 趋势判断
   - 业务建议生成
4. 得出分析结论（用中文自然语言表述）

### Phase 3: 报告输出

1. 生成结构化的 Markdown 分析报告，包含：
   - 标题和摘要
   - 关键数据指标（总金额、发票数、涉及公司数）
   - 排名表格或异常列表
   - 分析结论
2. **根据选中 Action 的 `:outputChartType` 属性**生成对应图表（使用 ```chart 代码块格式）：
   - `bar`: ECharts 柱状图
   - `pie`: ECharts 饼图
   - `line`: ECharts 折线图
   - `none`: 不生成图表
3. 将报告保存到 `/workspace/invoice_report.md`

## 查询注意事项

- 所有 SPARQL 查询必须包裹在 `GRAPH <http://invoice.onto/data> { ... }` 中
- 价格/金额字段需要 `xsd:decimal()` 转换后再做聚合
- 公司名称是 `:companyName`，不是 `rdfs:label`
- 发票状态含"已红冲-全额"表示该发票已作废
- 负数量的行项目表示冲红/退货
- `curl --data-urlencode` 需在引号内使用，且需对 URI 中的 `&`, `#` 做 shell 转义
