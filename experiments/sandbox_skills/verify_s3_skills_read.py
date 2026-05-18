"""
验证1：从 S3 直接读取 Skills 文件（绕过沙箱容器）

目标：
  1. 使用 boto3 将示例 SKILL.md 上传到 S3 的 skills/ 前缀
  2. 列举 S3 中 skills/ 前缀下的所有目录
  3. 批量下载 SKILL.md 文件并解析 YAML frontmatter
  4. 验证此方案是否可以作为 Skills 的主加载路径
"""

import asyncio
import sys

sys.path.insert(0, "src")

from config import minio_config


def get_s3_client():
    """获取 S3 客户端（直接连接 MinIO/RustFS）"""
    import boto3
    from botocore.config import Config as BotoConfig

    # 解析 endpoint（去掉 http:// 前缀）
    endpoint = minio_config.endpoint
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=minio_config.access_key,
        aws_secret_access_key=minio_config.secret_key,
        config=BotoConfig(signature_version="s3v4"),
        region_name="us-east-1",
    )


def ensure_bucket(s3, bucket: str):
    """确保 bucket 存在"""
    try:
        s3.head_bucket(Bucket=bucket)
        print(f"  bucket '{bucket}' 已存在")
    except Exception:
        s3.create_bucket(Bucket=bucket)
        print(f"  bucket '{bucket}' 已创建")


def upload_sample_skills(s3, bucket: str):
    """将本地示例 Skills 上传到 S3"""
    import os

    skills_dir = "experiments/sandbox_skills/sample_skills"
    uploaded = 0

    for skill_name in os.listdir(skills_dir):
        skill_md = os.path.join(skills_dir, skill_name, "SKILL.md")
        if not os.path.isfile(skill_md):
            continue

        s3_key = f"skills/{skill_name}/SKILL.md"
        with open(skill_md, "rb") as f:
            s3.put_object(Bucket=bucket, Key=s3_key, Body=f.read())
        print(f"  已上传: s3://{bucket}/{s3_key}")
        uploaded += 1

    # 同时上传一个脚本文件用于后续验证
    script_content = b'#!/usr/bin/env python3\nimport datetime\nprint(f"Hello from Skill! {datetime.datetime.now()}")\n'
    s3.put_object(Bucket=bucket, Key="skills/hello-skill/hello.py", Body=script_content)
    print(f"  已上传: s3://{bucket}/skills/hello-skill/hello.py")

    return uploaded


def list_skills_from_s3(s3, bucket: str) -> list[dict]:
    """从 S3 扫描 Skills 目录结构"""
    import re

    # 列举 skills/ 下的所有对象
    paginator = s3.get_paginator("list_objects_v2")
    pages = paginator.paginate(Bucket=bucket, Prefix="skills/", Delimiter="/")

    # 找到所有 skill 目录
    skill_dirs = []
    for page in pages:
        for prefix in page.get("CommonPrefixes", []):
            skill_dirs.append(prefix["Prefix"])  # e.g. "skills/hello-skill/"

    print(f"\n  发现 {len(skill_dirs)} 个 Skill 目录:")
    for d in skill_dirs:
        print(f"    {d}")

    # 下载并解析每个 SKILL.md
    skills_metadata = []
    for skill_dir in skill_dirs:
        skill_md_key = f"{skill_dir}SKILL.md"
        try:
            resp = s3.get_object(Bucket=bucket, Key=skill_md_key)
            content = resp["Body"].read().decode("utf-8")

            # 解析 YAML frontmatter
            match = re.match(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
            if match:
                import yaml
                frontmatter = yaml.safe_load(match.group(1))
                skill_name = frontmatter.get("name", "")
                description = frontmatter.get("description", "")
                allowed_tools = frontmatter.get("allowed_tools", [])

                metadata = {
                    "name": skill_name,
                    "description": description,
                    "allowed_tools": allowed_tools,
                    "path": skill_md_key,
                    "full_content": content,
                }
                skills_metadata.append(metadata)
                print(f"\n  解析 Skill: {skill_name}")
                print(f"    描述: {description}")
                print(f"    工具: {allowed_tools}")
                print(f"    内容长度: {len(content)} 字符")
            else:
                print(f"  警告: {skill_md_key} 没有 YAML frontmatter")
        except Exception as e:
            print(f"  警告: 无法读取 {skill_md_key}: {e}")

    return skills_metadata


def download_skill_script(s3, bucket: str, skill_name: str, script_name: str) -> bytes | None:
    """从 S3 下载 Skill 脚本文件"""
    key = f"skills/{skill_name}/{script_name}"
    try:
        resp = s3.get_object(Bucket=bucket, Key=key)
        content = resp["Body"].read()
        print(f"  已下载脚本: s3://{bucket}/{key} ({len(content)} 字节)")
        return content
    except Exception as e:
        print(f"  下载失败: {e}")
        return None


def simulate_system_prompt_injection(skills: list[dict]) -> str:
    """模拟将 Skills 注入到 system prompt"""
    lines = ["\n## Skills System\n"]
    lines.append("**Available Skills:**\n")
    for skill in skills:
        lines.append(f"- **{skill['name']}**: {skill['description']}")
        if skill["allowed_tools"]:
            lines.append(f"  -> Allowed tools: {', '.join(skill['allowed_tools'])}")
        lines.append(f"  -> Read `{skill['path']}' for full instructions")
    lines.append("")
    return "\n".join(lines)


def main():
    print("=" * 60)
    print("  验证1：从 S3 直接读取 Skills 文件")
    print("=" * 60)

    s3 = get_s3_client()
    bucket = minio_config.bucket

    print(f"\n  S3 endpoint: {minio_config.endpoint}")
    print(f"  Bucket: {bucket}")

    # Step 1: 确保 bucket 存在
    print("\n--- Step 1: 确保 bucket 存在 ---")
    ensure_bucket(s3, bucket)

    # Step 2: 上传示例 Skills
    print("\n--- Step 2: 上传示例 Skills 到 S3 ---")
    count = upload_sample_skills(s3, bucket)
    print(f"  共上传 {count} 个 Skill")

    # Step 3: 从 S3 列举和解析 Skills
    print("\n--- Step 3: 从 S3 读取并解析 Skills ---")
    skills = list_skills_from_s3(s3, bucket)

    # Step 4: 下载 Skill 脚本
    print("\n--- Step 4: 下载 Skill 脚本文件 ---")
    script_content = download_skill_script(s3, bucket, "hello-skill", "hello.py")

    # Step 5: 模拟 system prompt 注入
    print("\n--- Step 5: 模拟 system prompt 注入 ---")
    prompt_section = simulate_system_prompt_injection(skills)
    print(prompt_section)

    # 结论
    print("\n" + "=" * 60)
    print("  验证结论")
    print("=" * 60)
    if len(skills) > 0:
        print(f"  ✅ 从 S3 直接读取 Skills 可行！")
        print(f"  ✅ 共解析 {len(skills)} 个 Skill")
        print(f"  ✅ 可以直接注入到 system prompt")
        if script_content:
            print(f"  ✅ 脚本文件也可以从 S3 下载 ({len(script_content)} 字节)")
        print()
        print("  📋 优势：")
        print("    - 不依赖沙箱容器运行状态")
        print("    - 读取速度快（直接 S3 HTTP 请求）")
        print("    - 可以精确控制 Skills 路径（skills/ 前缀）")
        print("    - 不需要修改沙箱容器配置")
    else:
        print("  ❌ 未能从 S3 读取任何 Skill")


if __name__ == "__main__":
    main()
