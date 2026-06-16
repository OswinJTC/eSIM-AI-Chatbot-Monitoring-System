import logging
from functools import lru_cache

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from .config import settings

log = logging.getLogger(__name__)


@lru_cache
def s3_client():
    return boto3.client(
        "s3",
        endpoint_url=settings.object_storage_endpoint,
        aws_access_key_id=settings.object_storage_access_key,
        aws_secret_access_key=settings.object_storage_secret_key,
        region_name=settings.object_storage_region,
        config=Config(signature_version="s3v4"),
    )


def ensure_bucket() -> None:
    client = s3_client()
    bucket = settings.object_storage_bucket
    try:
        client.head_bucket(Bucket=bucket)
    except ClientError:
        log.info("creating object storage bucket=%s", bucket)
        client.create_bucket(Bucket=bucket)


def put_document(key: str, body: bytes, content_type: str) -> None:
    ensure_bucket()
    s3_client().put_object(
        Bucket=settings.object_storage_bucket,
        Key=key,
        Body=body,
        ContentType=content_type,
    )


def delete_document(key: str) -> None:
    s3_client().delete_object(Bucket=settings.object_storage_bucket, Key=key)


def get_document_body(key: str) -> tuple[bytes, str]:
    obj = s3_client().get_object(Bucket=settings.object_storage_bucket, Key=key)
    return obj["Body"].read(), obj.get("ContentType") or "application/octet-stream"


def put_avatar(key: str, body: bytes, content_type: str) -> None:
    ensure_bucket()
    s3_client().put_object(
        Bucket=settings.object_storage_bucket,
        Key=key,
        Body=body,
        ContentType=content_type,
        CacheControl="no-cache",
    )


def get_avatar(key: str):
    return s3_client().get_object(Bucket=settings.object_storage_bucket, Key=key)


def delete_avatar(key: str) -> None:
    s3_client().delete_object(Bucket=settings.object_storage_bucket, Key=key)
