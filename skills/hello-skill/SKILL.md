---
name: hello-skill
description: 简单的问候 Skill，用于验证 Skills 加载和执行机制是否正常工作
allowed_tools:
  - execute_command
  - write_file
---

# Hello Skill

用于验证 Skills 系统的示例 Skill。

## 使用方法

当用户说 "hello skill" 或要求验证 Skills 功能时，执行以下步骤：

1. 使用 `write_file` 创建 Python 脚本 `/workspace/hello.py`
2. 使用 `execute_command` 运行该脚本
3. 报告执行结果

## 脚本内容

```python
#!/usr/bin/env python3
import datetime
print(f"Hello from Skill! 当前时间: {datetime.datetime.now()}")
print("Skills 执行验证成功!")
```
