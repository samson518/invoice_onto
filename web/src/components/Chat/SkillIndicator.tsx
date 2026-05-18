import React from "react"
import { Tooltip } from "antd"

interface SkillIndicatorProps {
  name: string
  description: string
}

export const SkillIndicator: React.FC<SkillIndicatorProps> = ({
  name,
  description,
}) => {
  return (
    <Tooltip title={description} placement="top">
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 5,
          padding: "5px 10px",
          background: "#f6ffed",
          border: "1px solid #b7eb8f",
          borderRadius: 6,
          fontSize: 10,
          color: "#389e0d",
          marginTop: 4,
          marginBottom: 4,
          cursor: "default",
        }}
      >
        <span>⚡</span>
        <span style={{ fontWeight: 600 }}>使用 Skill:</span>
        <span>{name}</span>
      </div>
    </Tooltip>
  )
}
