import { describe, it, expect } from 'vitest';
import { TOOL_LABELS, getToolSummary } from '../toolLabels';

describe('toolLabels', () => {
  // 所有已知工具名列表
  const knownTools = [
    'ls',
    'execute',
    'read_file',
    'write_file',
    'edit_file',
    'glob',
    'grep',
    'task',
    'start_async_task',
    'check_async_task',
    'update_async_task',
    'cancel_async_task',
  ];

  it('test_all_tools_have_labels', () => {
    for (const tool of knownTools) {
      expect(TOOL_LABELS[tool], `工具 "${tool}" 缺少中文标签`).toBeDefined();
      expect(typeof TOOL_LABELS[tool], `工具 "${tool}" 的标签应为字符串`).toBe('string');
      expect(TOOL_LABELS[tool].length, `工具 "${tool}" 的标签不应为空`).toBeGreaterThan(0);
    }
  });

  it('test_get_summary_read_file', () => {
    // read_file 返回文件路径的 basename
    expect(getToolSummary('read_file', { file_path: '/workspace/data/test.csv' })).toBe('test.csv');

    // write_file 同样返回 basename
    expect(getToolSummary('write_file', { file_path: '/home/user/report.json' })).toBe('report.json');

    // edit_file 同样返回 basename
    expect(getToolSummary('edit_file', { file_path: '/src/index.ts' })).toBe('index.ts');

    // 缺少 file_path 时返回空字符串
    expect(getToolSummary('read_file', {})).toBe('');
    expect(getToolSummary('read_file', { file_path: null })).toBe('');
  });

  it('test_get_summary_execute', () => {
    // 短命令完整返回
    expect(getToolSummary('execute', { command: 'ls -la' })).toBe('ls -la');

    // 超过 60 字符截断并加 "..."
    const longCmd = 'a'.repeat(80);
    const result = getToolSummary('execute', { command: longCmd });
    expect(result).toBe('a'.repeat(60) + '...');
    expect(result.length).toBe(63); // 60 + 3

    // 缺少 command 时返回空字符串
    expect(getToolSummary('execute', {})).toBe('');
    expect(getToolSummary('execute', { command: undefined })).toBe('');
  });

  it('test_get_summary_task', () => {
    // args.description 存在时返回它
    expect(getToolSummary('task', { description: '分析数据文件' })).toBe('分析数据文件');

    // description 超过 60 字符时截断
    const longDesc = 'b'.repeat(80);
    expect(getToolSummary('task', { description: longDesc })).toBe('b'.repeat(60) + '...');

    // 缺少 description 时尝试从 messages 提取
    expect(
      getToolSummary('task', {
        messages: [{ content: '请完成这项任务' }],
      })
    ).toBe('请完成这项任务');

    // description 和 messages 都不存在时返回空字符串
    expect(getToolSummary('task', {})).toBe('');
  });

  it('test_get_summary_unknown_tool', () => {
    // 未知工具返回空字符串
    expect(getToolSummary('unknown_tool', { foo: 'bar' })).toBe('');
    expect(getToolSummary('random', {})).toBe('');
  });
});
