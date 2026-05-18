"""调用 RustFS STS AssumeRole 签发临时凭证，输出为 JSON"""
import boto3
import json
import sys

def issue_sts(access_key, secret_key, endpoint, duration=3600, session_name="test-session"):
    client = boto3.client("sts",
        endpoint_url=endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name="us-east-1",
    )
    resp = client.assume_role(
        RoleArn="arn:xxx:xxx:xxx:xxx/role",
        RoleSessionName=session_name,
        DurationSeconds=duration,
    )
    creds = resp["Credentials"]
    return {
        "access_key_id": creds["AccessKeyId"],
        "secret_access_key": creds["SecretAccessKey"],
        "session_token": creds["SessionToken"],
        "expiration": str(creds["Expiration"]),
    }

if __name__ == "__main__":
    endpoint = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:9000"
    duration = int(sys.argv[2]) if len(sys.argv) > 2 else 3600
    result = issue_sts("admin", "password123", endpoint, duration)
    print(json.dumps(result, indent=2))
