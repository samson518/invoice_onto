---
name: hello-skill
description: 一个简单的示例 Skill，用于验证 Skills 加载和执行机制
allowed_tools:
  - execute_command
  - write_file
---

# Hello Skill

一个用于验证的示例 Skill。

## 使用方法

当用户说 "hello skill" 时，执行以下步骤：

1. 使用 `write_file` 创建一个 Python 脚本 `/workspace/hello.py`
2. 使用 `execute_command` 运行该脚本

## 脚本内容

```python
#!/usr/bin/env python3
import datetime
print(f"Hello from Skill! 当前时间: {datetime.datetime.now()}")
print("Skills 执行验证成功!")
```
