# 编码规范

## Python 代码规范

- **Python 版本**：>=3.12, <3.14
- **缩进**：4 空格
- **字符串**：优先使用双引号 `"`
- **import 排序**：标准库 → 第三方库 → 本地模块，各组之间空一行
- **类型注解**：鼓励使用，特别是函数参数和返回值
- **命名**：模块/变量/函数 `snake_case`，类 `PascalCase`，常量 `UPPER_SNAKE_CASE`
- **配置管理**：使用 Pydantic BaseSettings 从 `.env` 读取配置
- **路由定义**：使用 FastAPI APIRouter，设置 prefix 和 tags
- **注释**：不添加注释，除非用户明确要求

## 前端代码规范

- **框架**：React 18 + TypeScript，函数组件 + Hooks
- **UI 组件库**：Ant Design 5
- **状态管理**：Zustand
- **命名**：组件 `PascalCase`，变量/函数 `camelCase`，CSS 类名 `kebab-case`
- **样式**：Ant Design Token 系统 + CSS Modules
- **不使用 Tailwind**

## API 设计规范

- Agent 接口统一挂在 `/agent` 前缀下
- 沙箱管理接口挂在 `/sandbox` 前缀下
- 使用 POST 方法接收用户消息
- 流式响应使用 SSE（`text/event-stream`）
- JSON 请求体格式

## 测试规范

- **不要 mock 被测对象本身**，只 mock 外部依赖（Docker SDK、boto3、psycopg2）
- sandbox-agent 的 handlers/auth 使用真实 FastAPI TestClient + tmpdir 测试
- 测试文件按模块组织：`tests/unit/test_<module>.py`
