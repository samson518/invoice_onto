# AGENTS.md

本项目为 FastAPI + DeepAgents(LangChain) 的 AI Agent Demo。

## 严格规范

- **所有交互过程请使用中文（包括推理、沟通、注释说明等）**
- **不要主动提交代码**（git commit / push），除非用户明确要求
- **动手编码前必须先列出方案**，经用户审核通过后再实施
- **严禁忽略或屏蔽编译器/工具的告警**，必须从根本上解决问题
- **禁止 ASCII 字符画绘制架构图、流程图（代码文件树除外）**，一律使用 Mermaid
- **禁止在宿主机安装软件包或全局工具**（项目 .venv 和 web/node_modules 除外）
- **严禁读取项目目录下的 .env 文件**（包含敏感凭证信息，绝对不可读取）
- **创建或移动文件前，必须先查阅 `docs/specs/project-guide.md` 中的目录用途规范**

## 参考文档

> 按需查阅，不需要预先加载。所有文档位于项目根目录 `docs/` 下。

| 场景 | 文档 |
|------|------|
| 项目结构 / 构建 / 环境 | `docs/specs/project-guide.md` |
| 编码风格 | `docs/standards/coding-standards.md` |
| 后端接口设计 | `docs/design/api-design.md` |
| 沙箱架构 | `docs/design/docker-sandbox-design.md` |
| 沙箱开发计划 | `docs/plans/sandbox-dev-plan.md` |
| 鉴权设计 | `docs/design/auth-design.md` |
| DeepAgents 框架 | `docs/references/deepagent-source-analysis.md` |
| 前端 UI | `docs/design/ui-design.md` |
| SandboxBackendProtocol 源码 | `.venv/.../deepagents/backends/protocol.py` |


