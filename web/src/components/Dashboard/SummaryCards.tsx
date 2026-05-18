import { Card, Statistic, Row, Col } from "antd"
import { useDashboardStore } from "../../store/dashboardStore"

export default function SummaryCards() {
  const { trendData } = useDashboardStore()

  const totalCases = trendData.reduce(
    (sum, item) => sum + (item.undergroundBankCount || 0) + (item.telecomFraudCount || 0) + (item.otherCount || 0),
    0
  )
  const undergroundBankCount = trendData.reduce((sum, item) => sum + (item.undergroundBankCount || 0), 0)
  const telecomFraudCount = trendData.reduce((sum, item) => sum + (item.telecomFraudCount || 0), 0)
  const pendingCount = trendData.reduce((sum, item) => sum + (item.pendingCount || 0), 0)
  const highRiskCount = trendData.reduce((sum, item) => sum + (item.highRiskCount || 0), 0)
  const highRiskRatio = totalCases > 0 ? Math.round((highRiskCount / totalCases) * 100) : 0

  const cards = [
    { title: "案例总数", value: totalCases, color: "#1890ff", icon: "📊" },
    { title: "地下钱庄", value: undergroundBankCount, color: "#1677ff", icon: "🏦" },
    { title: "电信诈骗", value: telecomFraudCount, color: "#52c41a", icon: "📱" },
    { title: "待处理", value: pendingCount, color: "#faad14", icon: "⏳" },
    { title: "高风险占比", value: `${highRiskRatio}%`, color: "#f5222d", icon: "⚠️" }
  ]

  return (
    <div style={{ marginBottom: "8px", flexShrink: 0 }}>
      <Row gutter={[8, 8]}>
        {cards.map((card, index) => (
          <Col key={index} xs={12} sm={8} md={6} lg={4} xl={4}>
            <Card
              size="small"
              style={{
                borderRadius: "4px",
                border: "1px solid #e8e8e8",
                boxShadow: "none",
                padding: "0 8px",
              }}
              bodyStyle={{ padding: "8px 0" }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: "6px", marginBottom: "4px" }}>
                <span style={{ fontSize: "14px" }}>{card.icon}</span>
                <span style={{ fontSize: "11px", color: "#666" }}>{card.title}</span>
              </div>
              <Statistic
                value={card.value}
                valueStyle={{ fontSize: "18px", fontWeight: 600, color: card.color }}
              />
            </Card>
          </Col>
        ))}
      </Row>
    </div>
  )
}