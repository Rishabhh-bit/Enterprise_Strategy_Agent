import contextlib
from typing import Any, Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from esa.config import get_settings


class VirusScanner(Protocol):
    def scan(self, bucket: str, key: str) -> None: ...


class NoOpVirusScanner:
    """Default virus-scan hook (no-op)."""

    def scan(self, bucket: str, key: str) -> None:
        return None


def get_s3_client() -> Any:
    settings = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint,
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.s3_secret_key,
        region_name="us-east-1",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def ensure_bucket() -> None:
    settings = get_settings()
    client = get_s3_client()
    try:
        client.head_bucket(Bucket=settings.s3_bucket)
    except ClientError:
        client.create_bucket(Bucket=settings.s3_bucket)
    with contextlib.suppress(ClientError):
        client.put_bucket_cors(
            Bucket=settings.s3_bucket,
            CORSConfiguration={
                "CORSRules": [
                    {
                        "AllowedHeaders": ["*"],
                        "AllowedMethods": ["GET", "POST", "PUT", "HEAD"],
                        "AllowedOrigins": ["*"],
                        "ExposeHeaders": ["ETag"],
                        "MaxAgeSeconds": 3600,
                    }
                ]
            },
        )


def create_presigned_post(key: str, mime: str, max_bytes: int) -> dict[str, Any]:
    settings = get_settings()
    ensure_bucket()
    client = get_s3_client()
    post: dict[str, Any] = client.generate_presigned_post(
        Bucket=settings.s3_bucket,
        Key=key,
        Fields={"Content-Type": mime},
        Conditions=[
            {"Content-Type": mime},
            ["content-length-range", 1, max_bytes],
        ],
        ExpiresIn=900,
    )
    return post


def delete_object(key: str) -> None:
    settings = get_settings()
    client = get_s3_client()
    with contextlib.suppress(ClientError):
        client.delete_object(Bucket=settings.s3_bucket, Key=key)
