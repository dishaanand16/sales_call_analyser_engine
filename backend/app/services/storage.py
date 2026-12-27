"""Audio storage behind one interface: S3 API (SeaweedFS locally, any S3 in production)."""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.core.config import get_settings

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client


class Storage(Protocol):
    def put_file(self, key: str, path: Path, content_type: str) -> None: ...
    def download(self, key: str, path: Path) -> None: ...
    def stream(self, key: str) -> tuple[Iterator[bytes], int]: ...
    def delete(self, key: str) -> None: ...


@lru_cache
def get_s3() -> S3Client:
    settings = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url,
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.s3_secret_key.get_secret_value(),
        region_name="us-east-1",
        config=Config(
            connect_timeout=3,
            read_timeout=30,
            retries={"max_attempts": 2},
            s3={"addressing_style": "path"},
        ),
    )


def ensure_bucket() -> None:
    """Create the audio bucket if it is missing."""
    s3, bucket = get_s3(), get_settings().s3_bucket
    try:
        s3.head_bucket(Bucket=bucket)
    except ClientError as exc:
        if exc.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
            raise
        s3.create_bucket(Bucket=bucket)


class S3Storage:
    def __init__(self) -> None:
        self.s3, self.bucket = get_s3(), get_settings().s3_bucket

    def put_file(self, key: str, path: Path, content_type: str) -> None:
        ensure_bucket()
        self.s3.upload_file(str(path), self.bucket, key, ExtraArgs={"ContentType": content_type})

    def download(self, key: str, path: Path) -> None:
        self.s3.download_file(self.bucket, key, str(path))

    def stream(self, key: str) -> tuple[Iterator[bytes], int]:
        obj = self.s3.get_object(Bucket=self.bucket, Key=key)
        return obj["Body"].iter_chunks(64 * 1024), obj["ContentLength"]

    def delete(self, key: str) -> None:
        self.s3.delete_object(Bucket=self.bucket, Key=key)


def get_storage() -> Storage:
    return S3Storage()
