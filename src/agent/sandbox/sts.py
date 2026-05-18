import json
import logging

import boto3
from botocore.config import Config

logger = logging.getLogger(__name__)


def issue_sts_credentials(
    endpoint: str,
    access_key: str,
    secret_key: str,
    bucket: str,
    user_id: str,
    duration_seconds: int = 7200,
) -> dict:
    client = boto3.client(
        "sts",
        endpoint_url=endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name="us-east-1",
    )
    policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": [
                    "s3:GetObject",
                    "s3:PutObject",
                    "s3:DeleteObject",
                    "s3:ListBucket",
                ],
                "Resource": [
                    f"arn:aws:s3:::{bucket}/users/{user_id}/*",
                    f"arn:aws:s3:::{bucket}",
                ],
            },
            {
                "Effect": "Allow",
                "Action": [
                    "s3:GetObject",
                    "s3:ListBucket",
                ],
                "Resource": [
                    f"arn:aws:s3:::{bucket}/skills/*",
                    f"arn:aws:s3:::{bucket}",
                ],
            },
        ],
    }
    resp = client.assume_role(
        RoleArn="arn:xxx:xxx:xxx:xxx/sandbox-role",
        RoleSessionName=f"sandbox-{user_id}",
        Policy=json.dumps(policy),
        DurationSeconds=duration_seconds,
    )
    creds = resp["Credentials"]
    return {
        "access_key_id": creds["AccessKeyId"],
        "secret_access_key": creds["SecretAccessKey"],
        "session_token": creds["SessionToken"],
        "expiration": str(creds["Expiration"]),
    }


def generate_presigned_download_url(
    endpoint: str,
    access_key: str,
    secret_key: str,
    bucket: str,
    user_id: str,
    thread_id: str,
    object_key: str,
    expiration: int = 300,
) -> str:
    """生成 S3 预签名下载 URL。object_key 是相对于 users/{user_id}/tasks/{thread_id}/ 的路径。"""
    client = boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name="us-east-1",
        config=Config(signature_version="s3v4", connect_timeout=5, read_timeout=10),
    )
    full_key = f"users/{user_id}/tasks/{thread_id}/{object_key}"
    url = client.generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket, "Key": full_key},
        ExpiresIn=expiration,
    )
    return url
