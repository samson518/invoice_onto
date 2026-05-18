# 后端接口设计

## Agent 接口

| 接口 | 方法 | 请求体 | 说明 |
|------|------|--------|------|
| `/agent/chat` | POST | `{ message, thread_id }` | SSE 流式返回 |
| `/agent/clear` | POST | `{ thread_id }` | 清空指定会话 |
| `/agent/sessions` | GET | — | 返回所有会话列表 |
| `/agent/sessions` | POST | `{ title? }` | 创建新会话 |
| `/agent/sessions/{id}` | DELETE | — | 删除会话 |

当前阶段 session 数据存在内存中（checkpointer 天然支持多 thread_id）。

## 沙箱管理接口

| 接口 | 方法 | 说明 |
|------|------|------|
| `/sandbox/health` | GET | 健康检查 |
| `/sandbox/status/{thread_id}` | GET | 查询沙箱状态 |
| `/sandbox/destroy/{thread_id}` | POST | 销毁沙箱 |

## 沙箱容器内接口（sandbox-agent）

由 DockerSandboxBackend 通过 HTTP 调用，监听端口 8000。

| 接口 | 方法 | 说明 |
|------|------|------|
| `/health` | GET | 健康检查 |
| `/execute` | POST | 执行 shell 命令 |
| `/ls` | POST | 列出目录 |
| `/read` | POST | 读取文件 |
| `/write` | POST | 写入文件 |
| `/edit` | POST | 编辑文件（字符串替换）|
| `/grep` | POST | 搜索文件内容 |
| `/glob` | POST | Glob 模式匹配 |
| `/upload` | POST | 上传文件（multipart/form-data）|
| `/download-file` | GET | 下载单个文件（二进制响应）|
| `/flush` | POST | 刷新 rclone 缓存 |
