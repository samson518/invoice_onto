import { useState, useRef, useEffect } from "react"
import { Table, Tag, Button, Pagination, Select, Input, DatePicker } from "antd"
import { FilterOutlined } from "@ant-design/icons"
import type { ColumnsType } from "antd/es/table"
import { useDashboardStore } from "../../store/dashboardStore"
import { useChatStore } from "../../store/chatStore"
import { useTab } from "../../context/TabContext"
import type { CaseItem } from "../../api/types"
import dayjs from "dayjs"
import FilterBar from "./FilterBar"

const { RangePicker } = DatePicker

const STATUS_MAP = {
  pending: { text: "待处理", color: "orange" },
  reported: { text: "上报", color: "blue" },
  excluded: { text: "排除", color: "gray" },
  tracking: { text: "跟踪", color: "purple" },
}

const TYPE_MAP = {
  telecom_fraud: "电信诈骗",
  corruption: "腐败洗钱",
  drug: "毒品洗钱",
  gambling: "赌博洗钱",
  underground_bank: "地下钱庄",
  fundraising: "集资洗钱",
  tax: "涉税洗钱",
  smuggling: "走私洗钱",
  other: "其他",
}

const RISK_LEVEL_MAP = {
  high: { text: "高", color: "red" },
  medium: { text: "中", color: "orange" },
  low: { text: "低", color: "green" },
}

export default function CaseTable() {
  const { caseList, page, pageSize, total, isLoading, setPage, setPageSize, fetchCaseList, exportData, filters, setIdFilter, setNameFilter, setTriggerDateRange, setLastProcessDateRange, setSelectedTypes, setRiskLevel, setStatus } = useDashboardStore()
  
  const [idFilterValue, setIdFilterValue] = useState(filters.id)
  const [nameFilterValue, setNameFilterValue] = useState(filters.name)
  const [triggerDateValue, setTriggerDateValue] = useState<any>(filters.triggerDateRange[0] ? [dayjs(filters.triggerDateRange[0]), dayjs(filters.triggerDateRange[1])] : null)
  const [lastProcessDateValue, setLastProcessDateValue] = useState<any>(filters.lastProcessDateRange[0] ? [dayjs(filters.lastProcessDateRange[0]), dayjs(filters.lastProcessDateRange[1])] : null)
  
  const [scrollY, setScrollY] = useState<number | undefined>(undefined)

  useEffect(() => {
    setIdFilterValue(filters.id)
  }, [filters.id])

  useEffect(() => {
    setNameFilterValue(filters.name)
  }, [filters.name])

  useEffect(() => {
    if (filters.triggerDateRange[0]) {
      setTriggerDateValue([dayjs(filters.triggerDateRange[0]), dayjs(filters.triggerDateRange[1])])
    } else {
      setTriggerDateValue(null)
    }
  }, [filters.triggerDateRange])

  useEffect(() => {
    if (filters.lastProcessDateRange[0]) {
      setLastProcessDateValue([dayjs(filters.lastProcessDateRange[0]), dayjs(filters.lastProcessDateRange[1])])
    } else {
      setLastProcessDateValue(null)
    }
  }, [filters.lastProcessDateRange])
  const tableContainerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    fetchCaseList()
  }, [])

  const handlePageSizeChange = (_current: number, newPageSize: number) => {
    setPageSize(newPageSize)
  }

  const handleIdFilterConfirm = () => {
    setIdFilter(idFilterValue)
  }

  const handleNameFilterConfirm = () => {
    setNameFilter(nameFilterValue)
  }

  const handleTriggerDateConfirm = () => {
    if (triggerDateValue && triggerDateValue[0] && triggerDateValue[1]) {
      setTriggerDateRange([triggerDateValue[0].format("YYYY-MM-DD"), triggerDateValue[1].format("YYYY-MM-DD")])
    } else {
      setTriggerDateRange(["", ""])
    }
  }

  const handleLastProcessDateConfirm = () => {
    if (lastProcessDateValue && lastProcessDateValue[0] && lastProcessDateValue[1]) {
      setLastProcessDateRange([lastProcessDateValue[0].format("YYYY-MM-DD"), lastProcessDateValue[1].format("YYYY-MM-DD")])
    } else {
      setLastProcessDateRange(["", ""])
    }
  }

  const columns: ColumnsType<CaseItem> = [
    // ... 保持原有 columns 定义不变
    {
      title: "sid",
      dataIndex: "sid",
      key: "sid",
      hidden: true,
    },
    {
      title: "案例编号",
      dataIndex: "id",
      key: "id",
      width: 100,
      ellipsis: true,
      sorter: (a, b) => Number(a.id) - Number(b.id),
      filterDropdown: (
        <div style={{ padding: "8px" }}>
          <Input
            placeholder="输入案例编号"
            value={idFilterValue}
            onChange={(e) => setIdFilterValue(e.target.value)}
            style={{ width: "150px", marginBottom: "8px" }}
            size="small"
            autoFocus
          />
          <div style={{ display: "flex", justifyContent: "flex-end", gap: "4px" }}>
            <Button size="small" onClick={() => { setIdFilterValue(""); setIdFilter(""); }}>重置</Button>
            <Button size="small" type="primary" onClick={handleIdFilterConfirm}>确认</Button>
          </div>
        </div>
      ),
      filterIcon: <FilterOutlined style={{ color: filters.id ? "#1677ff" : "#999" }} />,
    },
    {
      title: "案例名称",
      dataIndex: "name",
      key: "name",
      width: 140,
      ellipsis: true,
      filterDropdown: (
        <div style={{ padding: "8px" }}>
          <Input
            placeholder="输入案例名称"
            value={nameFilterValue}
            onChange={(e) => setNameFilterValue(e.target.value)}
            style={{ width: "150px", marginBottom: "8px" }}
            size="small"
            autoFocus
          />
          <div style={{ display: "flex", justifyContent: "flex-end", gap: "4px" }}>
            <Button size="small" onClick={() => { setNameFilterValue(""); setNameFilter(""); }}>重置</Button>
            <Button size="small" type="primary" onClick={handleNameFilterConfirm}>确认</Button>
          </div>
        </div>
      ),
      filterIcon: <FilterOutlined style={{ color: filters.name ? "#1677ff" : "#999" }} />,
    },
    {
      title: "场景类型",
      dataIndex: "type",
      key: "type",
      width: 80,
      render: (type: string) => TYPE_MAP[type as keyof typeof TYPE_MAP] || type,
      filterDropdown: (
        <div style={{ padding: "8px" }}>
          <Select
            placeholder="选择场景类型"
            mode="multiple"
            value={filters.selectedTypes}
            onChange={(val) => setSelectedTypes(val)}
            style={{ width: "150px", marginBottom: "8px" }}
            size="small"
            allowClear
            options={[
              { label: "电信诈骗", value: "telecom_fraud" },
              { label: "腐败洗钱", value: "corruption" },
              { label: "毒品洗钱", value: "drug" },
              { label: "赌博洗钱", value: "gambling" },
              { label: "地下钱庄", value: "underground_bank" },
              { label: "集资洗钱", value: "fundraising" },
              { label: "涉税洗钱", value: "tax" },
              { label: "走私洗钱", value: "smuggling" },
              { label: "其他", value: "other" },
            ]}
          />
          <div style={{ display: "flex", justifyContent: "flex-end", gap: "4px" }}>
            <Button size="small" onClick={() => setSelectedTypes([])}>重置</Button>
            <Button size="small" type="primary" onClick={() => fetchCaseList()}>确认</Button>
          </div>
        </div>
      ),
      filterIcon: <FilterOutlined style={{ color: filters.selectedTypes.length > 0 ? "#1677ff" : "#999" }} />,
    },
    {
      title: "风险等级",
      dataIndex: "riskLevel",
      key: "riskLevel",
      width: 70,
      render: (riskLevel: string) => {
        const config = RISK_LEVEL_MAP[riskLevel as keyof typeof RISK_LEVEL_MAP]
        return <Tag color={config.color}>{config.text}</Tag>
      },
      sorter: (a, b) => {
        const riskOrder = { high: 0, medium: 1, low: 2 }
        return riskOrder[a.riskLevel] - riskOrder[b.riskLevel]
      },
      filterDropdown: (
        <div style={{ padding: "8px" }}>
          <Select
            placeholder="选择风险等级"
            value={filters.riskLevel || ""}
            onChange={(val) => setRiskLevel(val as any || undefined)}
            style={{ width: "150px", marginBottom: "8px" }}
            size="small"
            allowClear
            options={[
              { label: "高", value: "high" },
              { label: "中", value: "medium" },
              { label: "低", value: "low" },
            ]}
          />
          <div style={{ display: "flex", justifyContent: "flex-end", gap: "4px" }}>
            <Button size="small" onClick={() => setRiskLevel(undefined)}>重置</Button>
            <Button size="small" type="primary" onClick={() => fetchCaseList()}>确认</Button>
          </div>
        </div>
      ),
      filterIcon: <FilterOutlined style={{ color: filters.riskLevel ? "#1677ff" : "#999" }} />,
    },
    {
      title: "数据日期",
      dataIndex: "triggerDate",
      key: "triggerDate",
      width: 90,
      sorter: (a, b) => new Date(a.triggerDate).getTime() - new Date(b.triggerDate).getTime(),
      defaultSortOrder: "descend",
      filterDropdown: (
        <div style={{ padding: "8px" }}>
          <RangePicker
            value={triggerDateValue}
            onChange={(dates) => setTriggerDateValue(dates)}
            size="small"
            style={{ width: "220px", marginBottom: "8px" }}
          />
          <div style={{ display: "flex", justifyContent: "flex-end", gap: "4px" }}>
            <Button size="small" onClick={() => { setTriggerDateValue(null); setTriggerDateRange(["", ""]); }}>重置</Button>
            <Button size="small" type="primary" onClick={handleTriggerDateConfirm}>确认</Button>
          </div>
        </div>
      ),
      filterIcon: <FilterOutlined style={{ color: filters.triggerDateRange[0] ? "#1677ff" : "#999" }} />,
    },
    {
      title: "当前状态",
      dataIndex: "status",
      key: "status",
      width: 80,
      render: (status: string) => {
        const config = STATUS_MAP[status as keyof typeof STATUS_MAP]
        return <Tag color={config.color}>{config.text}</Tag>
      },
      filterDropdown: (
        <div style={{ padding: "8px" }}>
          <Select
            placeholder="选择状态"
            value={filters.status || ""}
            onChange={(val) => setStatus(val as any || undefined)}
            style={{ width: "150px", marginBottom: "8px" }}
            size="small"
            allowClear
            options={[
              { label: "待处理", value: "pending" },
              { label: "上报", value: "reported" },
              { label: "排除", value: "excluded" },
              { label: "跟踪", value: "tracking" },
            ]}
          />
          <div style={{ display: "flex", justifyContent: "flex-end", gap: "4px" }}>
            <Button size="small" onClick={() => setStatus(undefined)}>重置</Button>
            <Button size="small" type="primary" onClick={() => fetchCaseList()}>确认</Button>
          </div>
        </div>
      ),
      filterIcon: <FilterOutlined style={{ color: filters.status ? "#1677ff" : "#999" }} />,
    },
    {
      title: "最近处理日期",
      dataIndex: "lastProcessDate",
      key: "lastProcessDate",
      width: 110,
      filterDropdown: (
        <div style={{ padding: "8px" }}>
          <RangePicker
            value={lastProcessDateValue}
            onChange={(dates) => setLastProcessDateValue(dates)}
            size="small"
            style={{ width: "220px", marginBottom: "8px" }}
          />
          <div style={{ display: "flex", justifyContent: "flex-end", gap: "4px" }}>
            <Button size="small" onClick={() => { setLastProcessDateValue(null); setLastProcessDateRange(["", ""]); }}>重置</Button>
            <Button size="small" type="primary" onClick={handleLastProcessDateConfirm}>确认</Button>
          </div>
        </div>
      ),
      filterIcon: <FilterOutlined style={{ color: filters.lastProcessDateRange[0] ? "#1677ff" : "#999" }} />,
    },
    {
      title: "操作",
      key: "action",
      width: 60,
      render: (_, record) => (
        <Button type="link" size="small" onClick={() => handleProcess(record)}>
          处理
        </Button>
      ),
    },
  ]

  const { setActiveTab } = useTab()
  const switchSession = useChatStore((s) => s.switchSession)

  const handleProcess = async (record: CaseItem) => {
    await switchSession(record.sid)
    setActiveTab("chat")
  }

  useEffect(() => {
    const updateTableHeight = () => {
      if (tableContainerRef.current) {
        const containerHeight = tableContainerRef.current.offsetHeight
        const titleBarHeight = 44
        const filterBarHeight = 50  // 新增 FilterBar 占用的高度
        const tableHeaderHeight = 32
        const paginationHeight = 56
        const borderOffset = 2
        const safeMargin = 8
        const calculatedScrollY = Math.max(100, containerHeight - titleBarHeight - filterBarHeight - tableHeaderHeight - paginationHeight - borderOffset - safeMargin)
        setScrollY(calculatedScrollY)
      }
    }

    const resizeObserver = new ResizeObserver((entries) => {
      for (const entry of entries) {
        if (entry.contentRect.height > 0) {
          updateTableHeight()
        }
      }
    })

    requestAnimationFrame(() => {
      updateTableHeight()
      if (tableContainerRef.current) {
        resizeObserver.observe(tableContainerRef.current)
      }
    })

    return () => {
      resizeObserver.disconnect()
    }
  }, [])

  const handleClearColumnFilters = () => {
    setIdFilter("")
    setNameFilter("")
    setTriggerDateRange(["", ""])
    setLastProcessDateRange(["", ""])
    setIdFilterValue("")
    setNameFilterValue("")
    setTriggerDateValue(null)
    setLastProcessDateValue(null)
    fetchCaseList()
  }

  return (
    <div ref={tableContainerRef} style={{ height: "100%", display: "flex", flexDirection: "column" }}>
      {/* 标题栏：左侧标题，右侧清空列筛选按钮 */}
      <div style={{ padding: "12px 16px", borderBottom: "1px solid #e8e8e8", flexShrink: 0, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <span style={{ fontSize: "14px", fontWeight: 600, color: "#262626" }}>案例详情</span>
        <Button size="small" onClick={handleClearColumnFilters}>清空列筛选</Button>
      </div>
      {/* FilterBar 内嵌在标题栏下方 */}
      <div style={{ padding: "8px 16px", borderBottom: "1px solid #e8e8e8", background: "#fff" }}>
        <FilterBar />
      </div>
      {/* 表格区域 */}
      <div style={{ flex: 1, minHeight: 0, overflow: "hidden" }}>
        <Table
          columns={columns}
          dataSource={caseList}
          rowKey="id"
          loading={isLoading}
          pagination={false}
          scroll={{ x: 660, y: scrollY || undefined }}
          size="small"
          style={{ fontSize: "13px" }}
        />
      </div>
      {/* 底部分页和导出 */}
      <div style={{ padding: "12px 16px", borderTop: "1px solid #e8e8e8", display: "flex", justifyContent: "space-between", alignItems: "center", background: "#fafafa", flexShrink: 0 }}>
        <Pagination
          size="small"
          current={page}
          pageSize={pageSize}
          total={total}
          onChange={(newPage) => setPage(newPage)}
          onShowSizeChange={handlePageSizeChange}
          showSizeChanger
          pageSizeOptions={["5", "10", "20"]}
          showTotal={(total) => `共 ${total} 条`}
        />
        <Button size="small" onClick={exportData}>导出</Button>
      </div>
    </div>
  )
}