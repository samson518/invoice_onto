"""SSE（Server-Sent Events）事件格式化辅助模块。

提供 SSE 事件流格式化、工具名称中文映射等功能，
用于将 Agent 内部状态转换为前端可消费的结构化事件流。
"""

import json

# 工具英文名到中文名的映射字典
TOOL_LABELS: dict[str, str] = {
    "ls": "列出文件",
    "execute": "执行命令",
    "read_file": "读取文件",
    "write_file": "写入文件",
    "edit_file": "编辑文件",
    "glob": "搜索文件",
    "grep": "搜索内容",
    "task": "启动子 Agent",
    "start_async_task": "启动异步任务",
    "check_async_task": "检查异步任务",
    "update_async_task": "更新异步任务",
    "cancel_async_task": "取消异步任务",
}


def sse_event(event: str, data: dict) -> str:
    """将事件名和数据格式化为 SSE 协议字符串。

    格式为：
        event: {event}\n
        data: {json}\n
        \n        （即 event: xxx\\ndata: JSON\\n\\n，以双换行结尾）

    Args:
        event: SSE 事件类型名称。
        data: 要发送的事件数据字典。

    Returns:
        符合 SSE 协议格式的字符串。
    """
    json_str = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {json_str}\n\n"


def get_tool_label(name: str) -> str:
    """根据工具英文名获取中文标签。

    Args:
        name: 工具英文名。

    Returns:
        对应的中文名；如果未找到映射则返回原英文名。
    """
    return TOOL_LABELS.get(name, name)
