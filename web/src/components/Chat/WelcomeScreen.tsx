import React from "react"
import { Typography, Card, Row, Col } from "antd"
import {
  BarChartOutlined,
  LineChartOutlined,
  PieChartOutlined,
} from "@ant-design/icons"

const { Title, Paragraph } = Typography

const features = [
  {
    icon: <BarChartOutlined style={{ fontSize: 28, color: "#1677ff" }} />,
    title: "供应商分析",
    desc: "统计采购金额排名，生成排名表和饼图，识别头部客户集中度",
  },
  {
    icon: <PieChartOutlined style={{ fontSize: 28, color: "#c4963c" }} />,
    title: "发票检测",
    desc: "识别红冲与负金额发票异常，按公司汇总异常分布",
  },
  {
    icon: <LineChartOutlined style={{ fontSize: 28, color: "#52c41a" }} />,
    title: "趋势洞察",
    desc: "按时间维度分析发票数据变化趋势，发现增长与季节性规律",
  },
]

export const WelcomeScreen: React.FC = () => {
  return (
    <div
      style={{
        flex: 1,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        padding: "48px 24px",
      }}
    >
      <div
        style={{
          width: 64,
          height: 64,
          borderRadius: 16,
          background: "linear-gradient(135deg, #1677ff, #c4963c)",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          marginBottom: 24,
        }}
      >
        <span style={{ color: "#fff", fontSize: 28, fontWeight: 700 }}>INV</span>
      </div>
      <Title level={3} style={{ marginBottom: 8 }}>
        发票智能助手
      </Title>
      <Paragraph
        type="secondary"
        style={{ marginBottom: 36, textAlign: "center", maxWidth: 460 }}
      >
        输入您的查询，助手将分析发票数据并生成可视化图表，辅助您的采购分析决策。
      </Paragraph>
      <Row gutter={[16, 16]} style={{ maxWidth: 600, width: "100%" }}>
        {features.map((f) => (
          <Col span={8} key={f.title}>
            <Card
              hoverable
              style={{ textAlign: "center", borderRadius: 12, height: "100%" }}
              styles={{ body: { padding: "20px 12px" } }}
            >
              <div style={{ marginBottom: 8 }}>{f.icon}</div>
              <div style={{ fontWeight: 600, marginBottom: 4, fontSize: 14 }}>
                {f.title}
              </div>
              <div style={{ fontSize: 12, color: "#999", lineHeight: 1.5 }}>
                {f.desc}
              </div>
            </Card>
          </Col>
        ))}
      </Row>
    </div>
  )
}
