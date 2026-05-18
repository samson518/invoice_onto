/**
 * 工具名映射与参数摘要工具
 * 与后端 src/agent/sse_events.py 中的 TOOL_LABELS 保持一致
 */

/** 工具英文名 → 中文名映射 */
export const TOOL_LABELS: Record<string, string> = {
  ls: '列出文件',
  execute: '执行命令',
  read_file: '读取文件',
  write_file: '写入文件',
  edit_file: '编辑文件',
  glob: '搜索文件',
  grep: '搜索内容',
  task: '启动子 Agent',
  start_async_task: '启动异步任务',
  check_async_task: '检查异步任务',
  update_async_task: '更新异步任务',
  cancel_async_task: '取消异步任务',
};

/** 工具英文名 → emoji 图标映射 */
export const TOOL_ICONS: Record<string, string> = {
  ls: '📁',
  execute: '⌨️',
  read_file: '📄',
  write_file: '✏️',
  edit_file: '✏️',
  glob: '🔍',
  grep: '🔎',
  task: '🤖',
  start_async_task: '🚀',
  check_async_task: '👀',
  update_async_task: '📝',
  cancel_async_task: '❌',
};

/** 截断阈值 */
const MAX_LENGTH = 60;

/**
 * 安全截断字符串，超过最大长度时追加 "..."
 */
function truncate(text: string, max: number = MAX_LENGTH): string {
  if (text.length <= max) return text;
  return text.slice(0, max) + '...';
}

/**
 * 提取文件路径的 basename（最后一个 "/" 后面的部分）
 */
function basename(filePath: string): string {
  const idx = filePath.lastIndexOf('/');
  return idx >= 0 ? filePath.slice(idx + 1) : filePath;
}

/**
 * 安全获取字符串值，非字符串或空值时返回空字符串
 */
function safeStr(value: unknown): string {
  if (typeof value === 'string' && value.length > 0) return value;
  return '';
}

/**
 * 根据工具名提取关键参数摘要
 * @param name  工具名
 * @param args  工具调用参数
 * @returns     参数摘要文本
 */
export function getToolSummary(
  name: string,
  args: Record<string, unknown>
): string {
  switch (name) {
    case 'read_file':
    case 'write_file':
    case 'edit_file': {
      const path = safeStr(args.file_path);
      return path ? basename(path) : '';
    }

    case 'execute': {
      const cmd = safeStr(args.command);
      return cmd ? truncate(cmd) : '';
    }

    case 'task': {
      // 优先使用 description
      const desc = safeStr(args.description);
      if (desc) return truncate(desc);

      // 其次尝试从 messages 数组中提取
      const messages = args.messages;
      if (Array.isArray(messages) && messages.length > 0) {
        const first = messages[0];
        if (first && typeof first === 'object' && 'content' in first) {
          const content = safeStr(first.content);
          if (content) return truncate(content);
        }
      }
      return '';
    }

    case 'glob': {
      // 优先使用 path，其次使用 pattern
      const path = safeStr(args.path);
      if (path) return path;
      return safeStr(args.pattern);
    }

    case 'grep': {
      return safeStr(args.pattern);
    }

    case 'ls': {
      return safeStr(args.path);
    }

    default:
      return '';
  }
}
