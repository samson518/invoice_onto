import { DatePicker, Button, Space, Switch, Tooltip } from "antd"
import { ReloadOutlined } from "@ant-design/icons"
import dayjs from "dayjs"
import { useDashboardStore } from "../../store/dashboardStore"

const { RangePicker } = DatePicker

export default function FilterBar() {
  const {
    filters,
    setDateRange,
    fetchTrendData,
    fetchCaseList,
    fetchSummaryData,
    autoRefresh,
    setAutoRefresh,
  } = useDashboardStore()

  const handleSearch = () => {
    fetchTrendData()
    fetchCaseList()
    fetchSummaryData()
  }

  const handleReset = () => {
    setDateRange(["", ""])
  }

  const handleQuickDate = (type: "last7days" | "thisMonth" | "lastMonth") => {
    let startDate = ""
    let endDate = ""
    
    switch (type) {
      case "last7days":
        endDate = dayjs().format("YYYY-MM-DD")
        startDate = dayjs().subtract(7, "day").format("YYYY-MM-DD")
        break
      case "thisMonth":
        startDate = dayjs().startOf("month").format("YYYY-MM-DD")
        endDate = dayjs().format("YYYY-MM-DD")
        break
      case "lastMonth":
        startDate = dayjs().subtract(1, "month").startOf("month").format("YYYY-MM-DD")
        endDate = dayjs().subtract(1, "month").endOf("month").format("YYYY-MM-DD")
        break
    }
    
    setDateRange([startDate, endDate])
    handleSearch()
  }

  return (
    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: "8px" }}>
      <Space size="small" wrap>
        <RangePicker
          size="small"
          placeholder={["开始日期", "结束日期"]}
          value={filters.dateRange[0] && filters.dateRange[1] ? [dayjs(filters.dateRange[0]), dayjs(filters.dateRange[1])] : null}
          onChange={(dates) => {
            if (dates && dates[0] && dates[1]) {
              setDateRange([dates[0].format("YYYY-MM-DD"), dates[1].format("YYYY-MM-DD")])
            } else {
              setDateRange(["", ""])
            }
          }}
        />
        <Space size="small">
          <Button size="small" onClick={() => handleQuickDate("last7days")}>最近7天</Button>
          <Button size="small" onClick={() => handleQuickDate("thisMonth")}>本月</Button>
          <Button size="small" onClick={() => handleQuickDate("lastMonth")}>上个月</Button>
        </Space>
        <Button size="small" type="primary" onClick={handleSearch}>查询</Button>
        <Button size="small" onClick={handleReset}>重置</Button>
      </Space>

      <Space size="small">
        <Tooltip title="自动刷新">
          <span style={{ fontSize: "12px", color: "#666" }}>自动刷新</span>
        </Tooltip>
        <Switch size="small" checked={autoRefresh} onChange={setAutoRefresh} />
        <Tooltip title="手动刷新">
          <Button size="small" icon={<ReloadOutlined />} onClick={handleSearch} />
        </Tooltip>
      </Space>
    </div>
  )
}