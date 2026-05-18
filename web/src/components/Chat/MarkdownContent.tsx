import React from "react"
import ReactMarkdown from "react-markdown"
import remarkGfm from "remark-gfm"
import rehypeHighlight from "rehype-highlight"

interface MarkdownContentProps {
  content: string
}

const tableStyle: React.CSSProperties = {
  borderCollapse: "collapse",
  width: "100%",
  margin: "12px 0",
  fontSize: 13,
  display: "table",
}

const cellStyle: React.CSSProperties = {
  border: "1px solid #e8e8e8",
  padding: "8px 12px",
  textAlign: "left",
  display: "table-cell",
}

const thStyle: React.CSSProperties = {
  ...cellStyle,
  background: "#fafafa",
  fontWeight: 600,
}

const tdStyle: React.CSSProperties = {
  ...cellStyle,
}

const rowStyle: React.CSSProperties = {
  display: "table-row",
}

export const MarkdownContent: React.FC<MarkdownContentProps> = ({ content }) => {
  if (!content.trim()) return null

  return (
    <div className="markdown-body" style={{ lineHeight: 1.7 }}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={[rehypeHighlight]}
        components={{
          table: ({ children }) => <table style={tableStyle}>{children}</table>,
          thead: ({ children }) => <thead style={{ display: "table-header-group" }}>{children}</thead>,
          tbody: ({ children }) => <tbody style={{ display: "table-row-group" }}>{children}</tbody>,
          tr: ({ children }) => <tr style={rowStyle}>{children}</tr>,
          th: ({ children }) => <th style={thStyle}>{children}</th>,
          td: ({ children }) => <td style={tdStyle}>{children}</td>,
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  )
}
