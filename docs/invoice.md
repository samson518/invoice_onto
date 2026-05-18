# Invoice Analysis 系统设计规范

## 1. 概述

将现有反洗钱（AML）AI Agent 分析系统改造为**发票数据分析（Invoice Analysis）**系统。保持 FastAPI + DeepAgents + Docker 沙箱架构不变，替换业务技能、系统提示词和前端文案。

### 版本

- 版本: 1.0.0
- 日期: 2026-05-16

---

## 2. 架构

```mermaid
graph TD
    A["用户输入（分析发票数据、统计采购排名等）"] --> B["FastAPI POST /agent/chat"]
    B --> C["LLM 推理（PatchedChatOpenAI）"]
    C --> D{"意图识别（SkillsMiddleware）"}
    D -->|"匹配 invoice-analysis 描述"| E["read SKILL.md（获取执行指令 + SPARQL 模板）"]
    E --> F["沙箱执行（DockerSandboxBackend）"]
    F --> G["curl Fuseki SPARQL（或 Python 脚本）"]
    G --> H["结果 + 报告 + ECharts 图表"]
```

### 网络拓扑

```
agent-networks (172.20.0.0/16)
├── fuseki    172.20.0.2:3030    ← TDB2 invoice 数据集
├── rustfs    172.20.0.4:9000    ← MinIO (skills 存储)
├── postgres  172.20.0.5:5432    ← 会话 / 沙箱映射
└── sandbox*                     ← 每个会话的动态 Docker 容器
```

- 沙箱容器在 `agent-networks` 上，可直接通过 `curl http://fuseki:3030/invoice/sparql` 查询 Fuseki
- Fuseki 数据集 `invoice` 使用 TDB2 持久化，数据目录挂载于 Docker volume

---

## 3. Invoice 本体

### 3.1 命名空间

| 前缀 | URI |
|------|-----|
| `:` | `http://invoice.onto/ontology#` |
| `data:` | `http://invoice.onto/data#` |

### 3.2 类

| 类 | 说明 |
|----|------|
| `:Invoice` | 发票（含销方、购方、开票日期、状态等） |
| `:InvoiceLine` | 发票行项目（数量、单价、金额、税率） |
| `:Company` | 公司（销方 / 购方） |

### 3.3 对象属性

| 属性 | Domain → Range |
|------|----------------|
| `:seller` | Invoice → Company (销方) |
| `:buyer` | Invoice → Company (购方) |
| `:hasLineItem` | Invoice → InvoiceLine |
| `:belongsToInvoice` | InvoiceLine → Invoice |

### 3.4 数据属性

**Invoice**: `:invoiceNumber`, `:invoiceDate`, `:taxCategoryCode`, `:invoiceSource`, `:invoiceCategory`, `:invoiceStatus`, `:isPositive`, `:riskLevel`, `:issuer`

**InvoiceLine**: `:lineNumber`, `:goodsName`, `:specification`, `:unit`, `:quantity`, `:unitPrice`, `:amount`, `:taxRate`, `:taxAmount`, `:totalAmount`, `:bizType`

**Company**: `:taxId`, `:companyName`

---

## 4. Invoice Analysis 技能

### 4.1 技能元数据

```yaml
name: invoice-analysis
description: 发票数据分析技能。当用户要求分析发票数据、统计供应商采购、检测红冲/异常发票、月度趋势分析、公司采购详情时触发。
```

### 4.2 执行流程 (Phase 1 → 2 → 3)

| 阶段 | 名称 | 说明 | 工具 |
|------|------|------|------|
| Phase 1 | 数据查询 | 根据用户意图生成 SPARQL → curl http://fuseki:3030/invoice/sparql | `execute_command` |
| Phase 2 | 分析推理 | LLM 分析 JSON 结果，识别异常/趋势/排名 | LLM 推理 |
| Phase 3 | 报告输出 | Markdown 报告 + ECharts 图表，保存到 `/workspace/` | `write_file` |

### 4.3 预置 Actions

| Action | 说明 | 触发条件 |
|--------|------|----------|
| 供应商采购排名 | 按购方统计采购总额降序排列 | "排名" "top" "哪些公司" |
| 发票红冲分析 | 找出已红冲和负金额行项目 | "红冲" "异常" "负数" |
| 月度趋势统计 | 按月统计发票数量与金额 | "趋势" "月度" "增长" |
| 单公司深度分析 | 查某公司所有发票及明细 | "公司X" "某个公司" |
| 税率分布 | 按税率分组统计 | "税率" "13%" |
| 金额分布 | 按金额区间分组统计发票分布 | "大额" "分布" "区间" |

### 4.4 SPARQL 端点

```
URL:      http://fuseki:3030/invoice/sparql
Method:   POST
Headers:  Accept: application/json
          Content-Type: application/x-www-form-urlencoded
Body:     query=<url-encoded SPARQL>
```

### 4.5 SPARQL 查询模板

**供应商采购排名**：
```sparql
PREFIX : <http://invoice.onto/ontology#>
PREFIX data: <http://invoice.onto/data#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
SELECT ?companyName (SUM(xsd:decimal(?total)) AS ?purchaseTotal) (COUNT(?inv) AS ?invCount)
WHERE {
  GRAPH <http://invoice.onto/data> {
    ?inv a :Invoice ; :buyer ?buyer .
    ?buyer :companyName ?companyName .
    ?line :belongsToInvoice ?inv ; :totalAmount ?total .
  }
}
GROUP BY ?companyName ORDER BY DESC(?purchaseTotal)
```

**发票红冲分析**：
```sparql
PREFIX : <http://invoice.onto/ontology#>
PREFIX data: <http://invoice.onto/data#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
SELECT ?invNum ?status ?companyName ?total
WHERE {
  GRAPH <http://invoice.onto/data> {
    ?inv a :Invoice ; :invoiceNumber ?invNum ; :invoiceStatus ?status ; :buyer ?buyer .
    ?buyer :companyName ?companyName .
    ?line :belongsToInvoice ?inv ; :totalAmount ?total .
    FILTER(?status != "正常" || xsd:decimal(?total) < 0)
  }
} ORDER BY DESC(xsd:decimal(?total))
```

**月度趋势统计**：
```sparql
PREFIX : <http://invoice.onto/ontology#>
PREFIX data: <http://invoice.onto/data#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
SELECT ?month (COUNT(DISTINCT ?inv) AS ?invCount) (SUM(xsd:decimal(?total)) AS ?totalAmt)
WHERE {
  GRAPH <http://invoice.onto/data> {
    ?inv a :Invoice ; :invoiceDate ?date .
    ?line :belongsToInvoice ?inv ; :totalAmount ?total .
  }
  BIND(SUBSTR(STR(?date), 1, 7) AS ?month)
}
GROUP BY ?month ORDER BY ?month
```

**单公司发票明细**：
```sparql
PREFIX : <http://invoice.onto/ontology#>
PREFIX data: <http://invoice.onto/data#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
SELECT ?invNum ?date ?unitName ?qty ?unitPrice ?amount ?taxAmount ?totalAmount ?status
WHERE {
  GRAPH <http://invoice.onto/data> {
    ?inv a :Invoice ; :invoiceNumber ?invNum ; :invoiceDate ?date ; :invoiceStatus ?status ; :buyer ?buyer .
    ?buyer :companyName ?companyName .
    ?line :belongsToInvoice ?inv ; :unit ?unitName ; :quantity ?qty ; :unitPrice ?unitPrice ;
          :amount ?amount ; :taxAmount ?taxAmount ; :totalAmount ?totalAmount .
    FILTER(?companyName = "公司X")
  }
} ORDER BY ?date ?invNum
```

---

## 5. System Prompt 变更

`src/agent/agent.py` 中的 `SYSTEM_PROMPT` 需要将 AML 相关内容替换为发票分析。

### 变更前后对照

| 行 | 变更前 | 变更后 |
|----|--------|--------|
| 57 | `你是一个银行反洗钱业务的功能助手` | `你是一个发票数据分析助手` |
| 59-62 | AML 调查技能段落 | 发票分析技能段落，说明 Fuseki SPARQL 端点 |
| 整体 | 反洗钱业务场景 | 发票数据分析场景 |

---

## 6. 前端变更

### WelcomeScreen.tsx 功能卡片

| 序号 | 变更前 | 变更后 |
|------|--------|--------|
| 1 | 趋势分析 / 查询交易趋势... | 供应商分析 / 统计采购金额排名，生成柱状图 |
| 2 | 关系图谱 / 分析账户资金往来... | 发票检测 / 识别红冲与负金额发票异常 |
| 3 | 数据统计 / 汇总可疑交易... | 趋势洞察 / 按时间维度分析发票变化趋势 |

---

## 7. 文件变更清单

| 文件 | 操作 | 说明 |
|------|------|------|
| `docs/invoice.md` | 新建 | 本设计规范文档 |
| `ontology/invoice-ontology.ttl` | 修改 | 新增 Action Framework 类/属性 |
| `ontology/invoice-actions.ttl` | 新建 | 6 个预置 AnalysisAction 实例 |
| `skills/invoice-analysis/SKILL.md` | 新建 | 发票分析技能主文件（含 Action Discovery 流程） |
| `skills/invoice-analysis/references/invoice-ontology.md` | 新建 | 本体概念参考 |
| `src/agent/agent.py` | 修改 | 更新 SYSTEM_PROMPT |
| `web/src/components/Chat/WelcomeScreen.tsx` | 修改 | 功能卡片改为发票分析场景 |
| `skills/aml-case-investigation/` | 删除 | 归档旧 AML 技能 |
| `skills/invoice-analysis/references/sparql-queries.md` | 删除 | 查询模板已迁移到本体 Actions |

---

## 8. 执行步骤

1. 扩展 `ontology/invoice-ontology.ttl` 新增 Action Framework 类/属性
2. 创建 `ontology/invoice-actions.ttl` 定义 6 个预置 Action 实例
3. 加载 Actions 到 Fuseki 本体图 `<http://invoice.onto/ontology>`
4. 修改 `skills/invoice-analysis/SKILL.md` Phase 1 为 Action Discovery 流程
5. 删除旧 `skills/invoice-analysis/references/sparql-queries.md`
6. 更新 `src/agent/agent.py` SYSTEM_PROMPT
7. 更新 `web/src/components/Chat/WelcomeScreen.tsx`
8. 删除 `skills/aml-case-investigation/`
9. 运行 `scripts/upload_skills.py` 上传新技能到 S3
10. 重启后端服务验证

---

## 9. 测试用例集

### 9.1 Action Discovery 匹配测试

验证 LLM 能否正确将用户自然语言输入匹配到正确的 AnalysisAction。

| # | 用户输入 | 预期匹配 Action | 匹配关键词 |
|---|----------|----------------|-----------|
| T01 | "帮我统计一下各供应商的采购金额排名" | `action_supplier_ranking` | 供应商、排名、采购金额 |
| T02 | "看看哪些公司花钱最多，排个序" | `action_supplier_ranking` | 公司、最多、排序 |
| T03 | "采购Top10的客户是哪些" | `action_supplier_ranking` | Top、客户、采购 |
| T04 | "哪个公司采购占了大头" | `action_supplier_ranking` | 公司、采购、占比 |
| T05 | "有哪些发票被红冲了" | `action_red_invoice_detect` | 发票、红冲 |
| T06 | "帮我检查一下有没有异常的发票" | `action_red_invoice_detect` | 检查、异常、发票 |
| T07 | "负数金额的是什么情况" | `action_red_invoice_detect` | 负数、金额 |
| T08 | "最近几个月发票数量和金额的变化趋势" | `action_monthly_trend` | 最近、几个月、变化趋势 |
| T09 | "每个月的开票情况怎么样" | `action_monthly_trend` | 每个月、开票情况 |
| T10 | "整体业务是在增长还是下降" | `action_monthly_trend` | 整体、增长、下降 |
| T11 | "帮我分析一下公司I的采购趋势，给点市场建议" | `action_company_trend` | 公司I、趋势、建议 |
| T12 | "公司C最近采购有什么变化？怎么看这个客户" | `action_company_trend` | 公司C、变化、怎么看 |
| T13 | "公司T这几个月的采购金额走向如何" | `action_company_trend` | 公司T、几个月、走向 |
| T14 | "给我汇总一下全部的发票数据" | `action_overall_summary` | 汇总、全部、发票数据 |
| T15 | "总共开了多少张发票？总金额是多少" | `action_overall_summary` | 总共、多少张、总金额 |
| T16 | "看一下整体概览" | `action_overall_summary` | 整体、概览 |
| T17 | "最大的一笔发票是哪张？多少钱" | `action_top_invoices` | 最大、一笔、发票 |
| T18 | "金额最高的10笔交易明细" | `action_top_invoices` | 金额最高、10笔、明细 |
| T19 | "哪些公司有大额采购" | `action_top_invoices` | 大额、采购 |
| T20 | "统计采购金额排名，并用饼图显示" | `action_supplier_ranking` | 排名、饼图 |

---

### 9.2 供应商采购排名（action_supplier_ranking）

| # | 用户输入 | 预期 Step 1: Action Discovery | 预期 Step 2: SPARQL 查询 | 预期 Step 3: 输出 |
|---|----------|------------------------------|--------------------------|-------------------|
| T21 | "帮我统计一下各公司采购金额的排名" | 匹配 `action_supplier_ranking` priority=100 | `GROUP BY ?companyName ORDER BY DESC(?purchaseTotal)` | 42 家公司的排名表 + 饼图 |
| T22 | "采购金额占比前十的公司有哪些" | 匹配 `action_supplier_ranking` | 同上 | Top10 排名表 |
| T23 | "哪个公司采购总额最高" | 匹配 `action_supplier_ranking` | 同上 | Top1 高亮 + 柱状图 |
| T24 | "采购集中度怎么样，有没有特别依赖几个大客户" | 匹配 `action_supplier_ranking` | 同上 | 排名表 + 集中度分析（如"Top5 占比 XX%"） |

**T21 预期输出要素**：
- Markdown 排名表（公司名称、采购总额、发票数、占比）
- ECharts 饼图（前 8 名 + 其他）
- 集中度分析结论（识别 Top5 累计占比）

---

### 9.3 发票异常/红冲检测（action_red_invoice_detect）

| # | 用户输入 | 预期 Step 1 | 预期 Step 2: SPARQL | 预期 Step 3: 输出 |
|---|----------|-------------|---------------------|-------------------|
| T25 | "帮我查一下有哪些红冲发票" | 匹配 `action_red_invoice_detect` priority=90 | `FILTER(?status != "正常" \|\| xsd:decimal(?total) < 0 \|\| xsd:decimal(?qty) < 0)` | 异常发票列表 |
| T26 | "有没有负数的发票行项目，帮我列出来" | 同上 | 同上 | 负金额行项目明细表 |
| T27 | "哪些发票被全额红冲了，涉及多少金额" | 同上 | 同上 + `?status = "已红冲-全额"` | 红冲汇总 + 金额统计 |
| T28 | "分析一下异常发票集中在哪些公司" | 同上 | 同上 | 按公司汇总异常分布 |

**T25 预期输出要素**：
- 红冲发票列表（发票号、公司、状态、金额）
- 正常但金额为负的行项目（可能是退货/纠错）
- 异常占比分析（正常应 < 5%）

---

### 9.4 月度趋势分析（action_monthly_trend）

| # | 用户输入 | 预期 | 输出 |
|---|----------|------|------|
| T29 | "帮我分析一下这几个月发票的变化趋势" | 匹配 `action_monthly_trend` priority=85 | 月度折线图 + 趋势判断 |
| T30 | "发票数量和金额的月度走势怎样" | 同上 | 双轴折线图（数量 + 金额） |
| T31 | "最近几个月是在增长还是下降" | 同上 | 趋势判断 + 环比分析 |
| T32 | "有没有季节性规律，哪个月发票最多" | 同上 | 峰值月份标注 + 季节性分析 |

**T29 预期输出要素**：
- ECharts 折线图（X轴=月份，Y轴=发票数/金额）
- 关键指标：月均金额、环比增长率、峰值月、低谷月
- 趋势判断：增长期 / 平稳期 / 收缩期
- 1-2 条业务建议

---

### 9.5 单公司采购趋势 + 市场分析（action_company_trend）

这是两步动作（`:hasStep`），需先列出公司供用户选择。

| # | 用户输入 | 预期 Step 1 | 预期 Step 2 | 输出 |
|---|----------|-------------|-------------|------|
| T33 | "分析一下公司I的采购趋势，给点建议" | 关键词含"公司I" → LLM 直接从输入提取 `COMPANY_NAME`，跳过公司选择步骤 | SPARQL: `FILTER(?companyName = "公司I")` | 折线图 + 指标表 + 业务建议 |
| T34 | "帮我分析某家公司的采购变化" | 未指定公司 → 执行 `step_company_select`，先列出所有公司名供用户选择 | 用户选择后，替换 `COMPANY_NAME` 执行查询 | 折线图 + 趋势分析 + 建议 |
| T35 | "公司E最近在走下坡路吗" | 匹配 `action_company_trend`，关键词含"公司E" + "下坡" | 直接查询公司E | 趋势判断 + 流失风险评估 |
| T36 | "公司T采购量很大，怎么看这个客户的前景" | 匹配 `action_company_trend` | 查询公司T | 趋势分析 + 客户价值评估 + 建议 |

**T33 预期输出要素**：
- 公司I 月度采购折线图
- 关键指标表：月均金额、环比增长率、峰值月份、波动率
- 趋势判断（上升/下降/波动/平稳）
- 1-3 条具体可执行的业务建议

**T34 预期交互流程**：
1. LLM: "请先选择要分析的公司，目前有以下 42 家公司可用：" + 列表
2. 用户: "公司C"
3. LLM: 执行查询 → 输出分析报告

---

### 9.6 整体汇总统计（action_overall_summary）

| # | 用户输入 | 输出 |
|---|----------|------|
| T37 | "汇总一下所有发票的统计数据" | 全景指标卡片 |
| T38 | "给我一个整体概览" | 全景指标卡片 |
| T39 | "总共多少张发票，涉及多少家公司，金额范围是多少" | 详细指标展示 |
| T40 | "算一下从开始到现在的关键数据" | 时间跨度 + 关键指标 |

**T37 预期输出要素**：
- 总发票数
- 总行项目数
- 总金额（含税）
- 涉及采购方数量
- 时间跨度（最早 ~ 最晚开票日期）
- 月均发票数、月均金额

---

### 9.7 大额发票 Top-N（action_top_invoices）

| # | 用户输入 | 输出 |
|---|----------|------|
| T41 | "金额最大的10笔发票明细" | Top10 大额行项目列表 + 柱状图 |
| T42 | "最大的几笔交易是哪家的" | Top N 列表（默认10）|
| T43 | "帮我看看超过10万的发票有哪些" | 过滤金额 > 100000 |

---

### 9.8 边界/异常场景

| # | 用户输入 | 预期行为 |
|---|----------|----------|
| T44 | "帮我看一下" | 意图模糊 → LLM 列出可用的 Action 供用户选择 |
| T45 | "分析公司Z的采购趋势"（该公司可能数据量少） | 执行查询 → 如数据不足，说明"公司Z仅有少量采购数据" |
| T46 | "给我生成一个报告" | 意图模糊 → LLM 要求用户明确分析维度 |
| T47 | "分析一下不存在公司的采购" | LLM 应识别公司名不存在 → 提示"未找到该公司数据" |
| T48 | "红色发票有哪些" | 语义匹配 → "红色" ≈ "红冲" → 匹配 `action_red_invoice_detect` |
| T49 | "各个公司占比饼图" | 语义匹配 → "占比" + "饼图" → 匹配 `action_supplier_ranking` |
| T50 | 连续发问："先看排名" → "再看趋势" → "给我导出报告" | 连续多轮对话，每轮独立匹配 Action |

---

### 9.9 端到端测试脚本

使用 curl 模拟完整请求链路（单会话内多轮对话）：

```bash
# 1. 创建会话
SESSION=$(curl -s -X POST http://localhost:8000/agent/sessions \
  -H "Content-Type: application/json" \
  -d '{"title":"测试-供应商分析"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")
echo "Session: $SESSION"

# 2. 发送第一条消息：供应商排名
curl -s -X POST "http://localhost:8000/agent/chat" \
  -H "Content-Type: application/json" \
  -d "{\"message\": \"帮我统计一下各公司采购金额排名，用饼图展示占比\", \"thread_id\": \"$SESSION\"}" \
  --max-time 120 2>&1 | grep 'event:' | sort | uniq -c

# 3. 在同会话中发送第二条消息：异常检测
curl -s -X POST "http://localhost:8000/agent/chat" \
  -H "Content-Type: application/json" \
  -d "{\"message\": \"有哪些红冲或者异常的发票\", \"thread_id\": \"$SESSION\"}" \
  --max-time 120 2>&1 | grep 'event:' | sort | uniq -c

# 4. 第三条消息：单公司趋势
curl -s -X POST "http://localhost:8000/agent/chat" \
  -H "Content-Type: application/json" \
  -d "{\"message\": \"分析一下公司I的采购趋势，给点市场建议\", \"thread_id\": \"$SESSION\"}" \
  --max-time 120 2>&1 | grep 'event:' | sort | uniq -c

# 5. 验证 Actions 是否在 Fuseki 中持久化
curl -s -X POST "http://localhost:3030/invoice/query" \
  -H "Accept: application/json" \
  --data-urlencode "query=
    PREFIX : <http://invoice.onto/ontology#>
    SELECT (COUNT(?a) AS ?actionCount) WHERE {
      GRAPH <http://invoice.onto/ontology> { ?a a :AnalysisAction }
    }"
```

**预期 SSE 事件类型**：
- `thinking` — LLM 思考过程
- `skill_used` — 技能触发通知
- `tool_call` / `tool_result` — 沙箱工具调用（read SKILL.md, execute_command curl）
- `text` — 分析报告文本
- `done` — 流结束

---

## 10. Action Framework（本体扩展）

### 10.1 新增类

| 类 | 说明 |
|----|------|
| `:AnalysisAction` | 可执行的数据分析动作，包含 SPARQL、推理提示、图表类型 |
| `:ActionStep` | 多步 Action 中的子步骤 |

### 10.2 新增属性

| 属性 | 域/值域 | 说明 |
|------|---------|------|
| `:actionName` | AnalysisAction → xsd:string | 动作中文名 |
| `:actionDescription` | AnalysisAction → xsd:string | LLM 语义匹配描述 |
| `:intentKeywords` | AnalysisAction → xsd:string | 逗号分隔触发关键词 |
| `:sparqlQuery` | AnalysisAction/ActionStep → xsd:string | 可执行 SPARQL |
| `:outputChartType` | AnalysisAction → xsd:string | bar / pie / line / none |
| `:reasoningPrompt` | AnalysisAction → xsd:string | LLM 推理指引 |
| `:priority` | AnalysisAction → xsd:integer | 匹配优先级 |
| `:hasStep` | AnalysisAction → ActionStep | 关联子步骤 |
| `:stepNumber` | ActionStep → xsd:integer | 步骤序号 |
| `:stepInstruction` | ActionStep → xsd:string | 步骤指令 |
| `:stepSparql` | ActionStep → xsd:string | 步骤级 SPARQL |

### 10.3 预置 Actions

| Action | 名称 | 输出 | 优先级 |
|--------|------|------|--------|
| `action_overall_summary` | 整体汇总统计 | 指标卡片 | 110 |
| `action_supplier_ranking` | 供应商采购排名 | 排名表 + 饼图 | 100 |
| `action_red_invoice_detect` | 发票异常检测 | 异常列表 + 柱状图 | 90 |
| `action_monthly_trend` | 月度发票趋势 | 折线图 + 趋势分析 | 85 |
| `action_company_trend` | 单公司采购趋势分析 | 折线图 + 市场建议 | 80 |
| `action_top_invoices` | 大额发票 Top-N | 排名列表 + 柱状图 | 70 |

---

## 附录 A：系统架构图

```mermaid
graph TD
    subgraph user["用户层"]
        F["React 前端（localhost:5173）"]
    end

    subgraph gateway["接入层"]
        API["FastAPI :8000（src/main.py）"]
        CSS["静态文件服务（web/dist/）"]
    end

    subgraph agent["Agent 推理层"]
        SP["System Prompt（角色 + 技能指引）"]
        LLM["LLM（PatchedChatOpenAI / DeepSeek / GLM）"]
        MW["DeepAgents Middleware（Skills/Filesystem/TodoList）"]
        CK["LangGraph Checkpoint（AsyncPostgresSaver）"]
    end

    subgraph exec["Docker 沙箱隔离执行"]
        SM["SandboxManager（按 thread_id 管理容器生命周期）"]
        SB["Docker 容器 x N（sandbox-agent / bwrap 隔离）"]
        WS["/workspace（rclone to S3）"]
        SK["/skills（rclone to S3 只读）"]
    end

    subgraph data["数据层"]
        PG["PostgreSQL（sessions / checkpoints / sandbox_mappings）"]
        S3["MinIO / S3（workspace 文件 / skills 目录）"]
        FSK["Fuseki TDB2 :3030（invoice 数据集 / 数据图 + 本体图）"]
    end

    subgraph knowledge["知识层（发票本体 + Actions）"]
        ONT["Invoice Ontology（类: Invoice, InvoiceLine, Company）"]
        ACT["AnalysisAction x 6（supplier_ranking / company_trend 等）"]
    end

    F -->|"SSE /agent/chat"| API
    API --> SP
    SP --> LLM
    LLM <--> MW
    MW --> CK
    MW --> SM
    SM --> SB
    SB --> WS
    SB --> SK
    SB -->|"curl SPARQL"| FSK
    API --> PG
    SB --> S3
    FSK --> ONT
    FSK --> ACT
```

## 附录 B：请求执行链路

```mermaid
sequenceDiagram
    participant U as 用户
    participant F as 前端
    participant API as "FastAPI :8000"
    participant AG as "Agent + LLM"
    participant SK as SkillsMiddleware
    participant SB as "Docker 沙箱"
    participant FK as "Fuseki :3030"

    Note over U,FK: 场景: 用户问"帮我统计各公司采购金额排名"

    U->>F: 输入"帮我统计各公司采购金额排名"
    F->>API: "POST /agent/chat"
    API->>AG: agent.astream(messages)

    Note over AG,SK: Step 1: 意图识别 (SkillsMiddleware)
    AG->>SK: "before_agent 注入 Skills System prompt"
    SK->>AG: "可用 Skills: [invoice-analysis]"
    AG->>AG: "LLM 将用户意图与 invoice-analysis 描述匹配"

    Note over AG,SB: Step 2: 读取技能文件
    AG->>SB: "read_file(/skills/invoice-analysis/SKILL.md)"
    SB-->>AG: "SKILL.md 完整内容 (Phase 1 to 3 指令)"

    Note over AG,FK: Step 3: Action Discovery (Phase 1)
    AG->>SB: "execute_command: curl Fuseki SPARQL 查询所有 AnalysisAction"
    SB->>FK: "POST /invoice/sparql 查询 Actions"
    FK-->>SB: "JSON: 6 个 Action 元数据"
    SB-->>AG: Action 列表
    AG->>AG: "LLM 语义匹配: 排名 -> action_supplier_ranking"

    Note over AG,FK: Step 4: 执行选定 Action
    AG->>SB: "execute_command: curl SPARQL (action_supplier_ranking)"
    SB->>FK: "POST /invoice/sparql (GROUP BY companyName)"
    FK-->>SB: "JSON: 42 家公司排名数据"
    SB-->>AG: 查询结果

    Note over AG: Step 5: 推理分析 (Phase 2)
    AG->>AG: "读取 Action 的 reasoningPrompt"
    AG->>AG: "LLM 后处理: 排序、计算占比、识别 Top5、集中度分析"

    Note over AG,U: Step 6: 报告 + 图表 (Phase 3)
    AG->>AG: "输出 Markdown 报告 + 饼图"
    AG->>SB: "write_file(/workspace/invoice_report.md)"
    AG-->>API: "SSE 事件流 (text + chart)"
    API-->>F: SSE 推送
    F-->>U: 显示排名表 + 饼图
```

## 附录 C：Action Discovery 匹配流程

```mermaid
graph TD
    A["LLM 收到用户意图: 统计各公司采购排名"] --> B["SKILL.md Phase 1 指令: 查询本体获取可用 Actions"]
    B --> C["沙箱 curl Fuseki"]
    C --> D["SPARQL: 查询所有 AnalysisAction 实例"]
    D --> E["返回 6 个 Action 元数据"]
    E --> F{"LLM 语义匹配"}

    F -->|"高分: 排名 + 供应商 + 采购"| G1["action_supplier_ranking"]
    F -->|"中分: 排名 + 大额"| G2["action_top_invoices"]
    F -->|"低分: 排名 + 趋势"| G3["action_monthly_trend"]

    G1 --> H["选择 action_supplier_ranking"]
    H --> I["提取 sparqlQuery 并替换占位符"]
    I --> J["执行查询获取原始数据"]
    J --> K["读取 reasoningPrompt 按指引推理"]
    K --> L["读取 outputChartType=pie 生成饼图"]
    L --> M["输出报告"]

    style G1 fill:#1677ff,color:#fff
    style G2 fill:#e8e8e8
    style G3 fill:#e8e8e8
```

## 附录 D：改造前后对比

```mermaid
graph LR
    B1["阅读 SKILL.md 全文"] --> B2["人工在文档中找对应 SPARQL 模板"]
    B2 --> B3["手动替换占位符"]
    B3 --> B4["执行查询"]

    A1["SPARQL 查询获取所有 Actions"] --> A2["LLM 语义匹配自动选择最佳 Action"]
    A2 --> A3["自动提取 SPARQL + reasoningPrompt + chartType"]
    A3 --> A4["执行 -> 推理 -> 输出"]

    B1 -.->|"扩展性差 人工维护"| B2
    A1 -.->|"动态发现 语义匹配"| A2

    style A1 fill:#f6ffed,stroke:#52c41a
    style A2 fill:#f6ffed,stroke:#52c41a
    style A3 fill:#f6ffed,stroke:#52c41a
    style A4 fill:#f6ffed,stroke:#52c41a
    style B1 fill:#fff7e6,stroke:#fa8c16
    style B2 fill:#fff7e6,stroke:#fa8c16
    style B3 fill:#fff7e6,stroke:#fa8c16
    style B4 fill:#fff7e6,stroke:#fa8c16
```

## 附录 E：组件映射

| 本规范中的组件 | 项目实际位置 |
|---------------|-------------|
| React 前端 | `web/src/` — React 19 + Ant Design |
| FastAPI 接入层 | `src/main.py` — `agent_router` |
| System Prompt | `src/agent/agent.py` — `SYSTEM_PROMPT` 常量 |
| LLM | `src/agent/agent.py` — `PatchedChatOpenAI` |
| DeepAgents Middleware | `.venv/.../deepagents/middleware/` |
| LangGraph Checkpoint | `src/agent/agent.py` — `AsyncPostgresSaver` |
| SandboxManager | `src/agent/sandbox/manager.py` |
| Docker 沙箱 | `sandbox_agent/` 目录 + 动态容器 |
| Fuseki TDB2 | `jena/` 目录 — Docker Compose |
| Invoice Ontology | `ontology/invoice-ontology.ttl` → 已加载 |
| AnalysisAction 实例 | `ontology/invoice-actions.ttl` → 待加载 |
| Skills S3 存储 | `skills/` 目录 → `scripts/upload_skills.py` |
| PostgreSQL | `deploy/docker-compose.yaml` — postgres 服务 |
