# AGENTS.md

本项目为 FastAPI + DeepAgents(LangChain) 的 AI Agent Demo。

## 严格规范

- **所有交互过程请使用中文**（包括推理、沟通、注释说明等）
- **不要主动提交代码**（git commit / push），除非用户明确要求
- **动手编码前必须先列出方案**，经用户审核通过后再实施
- **严禁忽略或屏蔽编译器/工具的告警**，必须从根本上解决问题
- **禁止 ASCII 字符画**绘制架构图、流程图（代码文件树除外），一律使用 Mermaid
- **禁止在宿主机安装软件包或全局工具**（项目 .venv 和 web/node_modules 除外）

## 参考文档

> 按需查阅，不需要预先加载。所有文档位于项目根目录 `docs/` 下。

| 场景 | 文档 |
|------|------|
| 项目结构 / 构建 / 环境 | `docs/project-guide.md` |
| 编码风格 | `docs/coding-standards.md` |
| 后端接口设计 | `docs/api-design.md` |
| 沙箱架构 | `docs/docker-sandbox-design.md` |
| 沙箱开发计划 | `docs/sandbox-dev-plan.md` |
| 鉴权设计 | `docs/auth-design.md` |
| DeepAgents 框架 | `docs/deepagent-source-analysis.md` |
| 前端 UI | `docs/ui/ui-design.md` |
| SandboxBackendProtocol 源码 | `.venv/.../deepagents/backends/protocol.py` |
