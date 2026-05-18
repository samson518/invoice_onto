"""
将项目 skills/ 目录下的文件上传到 S3 的 skills/ 前缀。

功能：
  - 递归扫描 skills/ 下所有文件
  - 通过 MD5 hash 比对，跳过未变更的文件
  - 删除 S3 中本地已不存在的文件
  - 输出变更摘要

使用方法：
  .venv/bin/python scripts/upload_skills.py           # 上传并同步
  .venv/bin/python scripts/upload_skills.py --dry-run  # 仅预览变更
"""

import hashlib
import os
import sys

sys.path.insert(0, "src")

from config import minio_config

SKILLS_DIR = os.path.join(os.path.dirname(__file__), "..", "skills")
S3_PREFIX = "skills/"


def get_s3_client():
    import boto3
    from botocore.config import Config as BotoConfig

    return boto3.client(
        "s3",
        endpoint_url=minio_config.endpoint,
        aws_access_key_id=minio_config.access_key,
        aws_secret_access_key=minio_config.secret_key,
        config=BotoConfig(signature_version="s3v4"),
        region_name="us-east-1",
    )


def md5_bytes(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def collect_local_skills(skills_dir: str) -> dict[str, str]:
    """收集本地 skills 目录下所有文件的 {s3_key: md5} 映射。"""
    files = {}
    skills_abs = os.path.abspath(skills_dir)
    for root, _, filenames in os.walk(skills_abs):
        for fname in filenames:
            full_path = os.path.join(root, fname)
            rel_path = os.path.relpath(full_path, skills_abs)
            s3_key = S3_PREFIX + rel_path.replace(os.sep, "/")
            with open(full_path, "rb") as f:
                files[s3_key] = md5_bytes(f.read())
    return files


def collect_s3_skills(s3, bucket: str) -> dict[str, str]:
    """收集 S3 skills/ 前缀下所有文件的 {key: etag(md5)} 映射。"""
    files = {}
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=S3_PREFIX):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            # S3 ETag 对于非分段上传就是 MD5（带引号）
            etag = obj.get("ETag", "").strip('"')
            files[key] = etag
    return files


def sync_skills(dry_run: bool = False):
    s3 = get_s3_client()
    bucket = minio_config.bucket

    local_files = collect_local_skills(SKILLS_DIR)
    s3_files = collect_s3_skills(s3, bucket)

    # 需要上传的文件（本地有但 S3 没有，或 hash 不同）
    to_upload = []
    for key, local_md5 in local_files.items():
        s3_md5 = s3_files.get(key)
        if s3_md5 != local_md5:
            to_upload.append(key)

    # 需要删除的文件（S3 有但本地没有）
    to_delete = [key for key in s3_files if key not in local_files]

    # 输出变更计划
    print(f"本地 Skills 文件: {len(local_files)} 个")
    print(f"S3 Skills 文件:    {len(s3_files)} 个")
    print(f"需要上传: {len(to_upload)} 个")
    print(f"需要删除: {len(to_delete)} 个")

    if not to_upload and not to_delete:
        print("\n无需变更，S3 Skills 已是最新。")
        return

    if dry_run:
        print("\n[dry-run] 变更预览:")
        for key in sorted(to_upload):
            print(f"  ↑ 上传: {key}")
        for key in sorted(to_delete):
            print(f"  ✗ 删除: {key}")
        return

    # 上传
    skills_abs = os.path.abspath(SKILLS_DIR)
    for key in sorted(to_upload):
        rel_path = key[len(S3_PREFIX):]
        local_path = os.path.join(skills_abs, rel_path.replace("/", os.sep))
        with open(local_path, "rb") as f:
            s3.put_object(Bucket=bucket, Key=key, Body=f.read())
        print(f"  ↑ 已上传: {key}")

    # 删除
    if to_delete:
        # S3 delete_objects 最多 1000 个一批
        for i in range(0, len(to_delete), 1000):
            batch = to_delete[i:i+1000]
            s3.delete_objects(
                Bucket=bucket,
                Delete={"Objects": [{"Key": k} for k in batch]},
            )
        for key in sorted(to_delete):
            print(f"  ✗ 已删除: {key}")

    print(f"\n同步完成: 上传 {len(to_upload)} 个, 删除 {len(to_delete)} 个")


if __name__ == "__main__":
    dry_run = "--dry-run" in sys.argv
    sync_skills(dry_run=dry_run)
