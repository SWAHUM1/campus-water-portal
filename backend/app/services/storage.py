import logging
from functools import lru_cache
from typing import Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import Settings, get_settings
from app.core.errors import AppError

logger = logging.getLogger(__name__)


class StorageBackend(Protocol):
    bucket: str

    def put_bytes(self, key: str, data: bytes, content_type: str) -> None: ...

    def get_bytes(self, key: str) -> bytes: ...

    def delete_object(self, key: str) -> None: ...

    def signed_url(self, key: str, expires_in: int | None = None) -> str: ...


class S3Storage:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.bucket = settings.s3_bucket
        self._client = None

    def _get_client(self):
        if not self.settings.storage_configured:
            raise AppError(
                503,
                "STORAGE_UNAVAILABLE",
                "Photo storage is not configured.",
            )
        if self._client is None:
            self._client = boto3.client(
                "s3",
                endpoint_url=self.settings.s3_endpoint_url,
                aws_access_key_id=self.settings.s3_access_key,
                aws_secret_access_key=self.settings.s3_secret_key,
                region_name=self.settings.s3_region,
                use_ssl=self.settings.s3_use_ssl,
                config=Config(
                    signature_version="s3v4",
                    s3={"addressing_style": "path"},
                    connect_timeout=3,
                    read_timeout=10,
                    retries={"max_attempts": 2, "mode": "standard"},
                ),
            )
        return self._client

    def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        try:
            self._get_client().put_object(
                Bucket=self.bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
                CacheControl="private, max-age=0",
            )
        except AppError:
            raise
        except (BotoCoreError, ClientError) as exc:
            logger.exception("Object storage upload failed")
            raise AppError(
                503,
                "STORAGE_UNAVAILABLE",
                "Photo storage is unavailable. The log was not created.",
            ) from exc

    def get_bytes(self, key: str) -> bytes:
        try:
            response = self._get_client().get_object(Bucket=self.bucket, Key=key)
            return response["Body"].read()
        except AppError:
            raise
        except (BotoCoreError, ClientError) as exc:
            logger.exception("Object storage read failed")
            raise AppError(503, "STORAGE_UNAVAILABLE", "Photo storage is unavailable.") from exc

    def delete_object(self, key: str) -> None:
        try:
            self._get_client().delete_object(Bucket=self.bucket, Key=key)
        except AppError:
            raise
        except (BotoCoreError, ClientError) as exc:
            logger.exception("Object storage delete failed")
            raise AppError(503, "STORAGE_UNAVAILABLE", "Photo storage is unavailable.") from exc

    def signed_url(self, key: str, expires_in: int | None = None) -> str:
        expiry = expires_in or self.settings.signed_url_expire_seconds
        try:
            return self._get_client().generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket, "Key": key},
                ExpiresIn=expiry,
            )
        except AppError:
            raise
        except (BotoCoreError, ClientError) as exc:
            logger.exception("Object storage signing failed")
            raise AppError(503, "STORAGE_UNAVAILABLE", "Photo storage is unavailable.") from exc


@lru_cache
def get_storage() -> S3Storage:
    return S3Storage(get_settings())
