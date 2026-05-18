# 发票本体概念参考

## 命名空间

| 前缀 | URI |
|------|-----|
| `:` | `http://invoice.onto/ontology#` |
| `data:` | `http://invoice.onto/data#` |

## 类 (Classes)

| URI | 标签 | 说明 |
|-----|------|------|
| `:Invoice` | 发票 | 一张电子发票，由销方开给购方 |
| `:InvoiceLine` | 发票行项目 | 发票中的一行业务明细 |
| `:Company` | 公司 | 可作为销方或购方出现 |

## 对象属性 (Object Properties)

| URI | Domain → Range | 说明 |
|-----|----------------|------|
| `:seller` | Invoice → Company | 发票的销方（开票方） |
| `:buyer` | Invoice → Company | 发票的购方（购买方） |
| `:hasLineItem` | Invoice → InvoiceLine | 发票包含的行项目 |
| `:belongsToInvoice` | InvoiceLine → Invoice | 行项目所属的发票（`:hasLineItem` 的逆属性） |

## 数据属性 - Invoice

| URI | 类型 | 说明 |
|-----|------|------|
| `:invoiceNumber` | xsd:string | 数电发票号码，如 INV001 |
| `:invoiceCode` | xsd:string | 发票代码 |
| `:invoiceDate` | xsd:dateTime | 开票日期，如 2024-12-26T13:12:14 |
| `:taxCategoryCode` | xsd:string | 税收分类编码 |
| `:invoiceSource` | xsd:string | 发票来源（如"电子发票服务平台"） |
| `:invoiceCategory` | xsd:string | 发票票种（如"数电发票（增值税专用发票）"） |
| `:invoiceStatus` | xsd:string | 发票状态："正常"、"已红冲-全额" |
| `:isPositive` | xsd:boolean | 是否正数发票 |
| `:riskLevel` | xsd:string | 风险等级，通常为"正常" |
| `:issuer` | xsd:string | 开票人 |

## 数据属性 - InvoiceLine

| URI | 类型 | 说明 |
|-----|------|------|
| `:lineNumber` | xsd:integer | 序号 |
| `:goodsName` | xsd:string | 货物或应税劳务名称 |
| `:specification` | xsd:string | 规格型号 |
| `:unit` | xsd:string | 单位（个、台、件、千克等） |
| `:quantity` | xsd:decimal | 数量（负数表示冲红） |
| `:unitPrice` | xsd:decimal | 单价 |
| `:amount` | xsd:decimal | 金额（不含税） |
| `:taxRate` | xsd:string | 税率（如"13%"） |
| `:taxAmount` | xsd:decimal | 税额 |
| `:totalAmount` | xsd:decimal | 价税合计 |
| `:bizType` | xsd:string | 特定业务类型 |

## 数据属性 - Company

| URI | 类型 | 说明 |
|-----|------|------|
| `:taxId` | xsd:string | 税务识别号 |
| `:companyName` | xsd:string | 公司名称 |

## 数据统计

- 销方数量：1（A公司，识别号 AAAA）
- 购方数量：42
- 发票数量：313
- 发票行项目：920
- 发票日期范围：2024-09-20 至 2024-12-26

## 实例 URI 模式

| 类型 | 模式 | 示例 |
|------|------|------|
| Invoice | `data:inv_{数电发票号码}` | `data:inv_INV001` |
| InvoiceLine | `data:line_{序号}` | `data:line_1` |
| Buyer Company | `data:buyer_{识别号}` | `data:buyer_IDA` |
| Seller Company | `data:seller_{识别号}` | `data:seller_AAAA` |
