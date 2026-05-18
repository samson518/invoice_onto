#!/usr/bin/env python3
"""
系统重置脚本 — 清空所有对话记录和 RustFS 存储数据，恢复到干净状态。

用法:
    uv run python scripts/reset_system.py          # 交互确认
    uv run python scripts/reset_system.py --force   # 跳过确认
"""

import os
import sys

import boto3
import psycopg

DB_URI = os.getenv(
    "DATABASE_URL",
    "postgresql://myuser:mypostgrespwd@localhost:5432/agent_demo",
)
S3_ENDPOINT = os.getenv("MINIO_ENDPOINT", "http://localhost:9000")
S3_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "admin")
S3_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "password123")
S3_BUCKET = os.getenv("MINIO_BUCKET", "agent-sandboxes")


def reset_postgres():
    """清空 PostgreSQL 中 checkpoint 和 sessions 数据。"""
    conn = psycopg.connect(DB_URI, autocommit=True)
    tables = ["checkpoint_writes", "checkpoint_blobs", "checkpoints", "sessions"]
    for table in tables:
        conn.execute(f"DELETE FROM {table}")
        count = conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        print(f"  {table}: 已清空 (剩余 {count} 行)")
    conn.close()
    print("PostgreSQL 数据已清空")


def reset_rustfs():
    """清空 RustFS/MinIO 中 agent-sandboxes bucket 的所有对象。"""
    s3 = boto3.client(
        "s3",
        endpoint_url=S3_ENDPOINT,
        aws_access_key_id=S3_ACCESS_KEY,
        aws_secret_access_key=S3_SECRET_KEY,
    )

    # 检查 bucket 是否存在
    try:
        s3.head_bucket(Bucket=S3_BUCKET)
    except Exception:
        print(f"  Bucket '{S3_BUCKET}' 不存在，跳过")
        return

    # 删除所有对象
    deleted_count = 0
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=S3_BUCKET):
        contents = page.get("Contents", [])
        if not contents:
            continue
        keys = [{"Key": obj["Key"]} for obj in contents]
        s3.delete_objects(Bucket=S3_BUCKET, Delete={"Objects": keys})
        deleted_count += len(keys)

    print(f"  RustFS bucket '{S3_BUCKET}': 已删除 {deleted_count} 个对象")


def reset_docker_containers():
    """停止并删除所有 sandbox 容器。"""
    import docker

    client = docker.from_env()
    containers = client.containers.list(all=True, filters={"ancestor": "sandbox-agent:latest"})
    for c in containers:
        c.remove(force=True)
        print(f"  已删除容器: {c.name}")
    if not containers:
        print("  无沙箱容器需要清理")
    client.close()


def main():
    if "--force" not in sys.argv:
        print("即将清空以下数据:")
        print("  - PostgreSQL: checkpoints, checkpoint_writes, checkpoint_blobs, sessions")
        print(f"  - RustFS bucket '{S3_BUCKET}': 所有对象")
        print("  - Docker: 所有 sandbox- 容器")
        confirm = input("\n确认执行? (y/N): ").strip().lower()
        if confirm != "y":
            print("已取消")
            return

    print("\n=== 重置 PostgreSQL ===")
    reset_postgres()

    print("\n=== 重置 RustFS ===")
    reset_rustfs()

    print("\n=== 清理 Docker 沙箱容器 ===")
    try:
        reset_docker_containers()
    except Exception as e:
        print(f"  Docker 清理失败（可能未安装 docker SDK）: {e}")

    print("\n✅ 系统重置完成")


if __name__ == "__main__":
    main()
