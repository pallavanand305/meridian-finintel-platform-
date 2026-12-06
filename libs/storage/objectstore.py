"""Object storage: in-memory for tests/local, S3/MinIO adapter for real runs."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from libs.common.logging import get_logger

log = get_logger(__name__)


class InMemoryObjectStore:
    def __init__(self) -> None:
        self._objects: dict[str, bytes] = {}

    async def put_bytes(
        self, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> str:
        self._objects[key] = data
        return key

    async def get_bytes(self, key: str) -> bytes:
        if key not in self._objects:
            raise KeyError(key)
        return self._objects[key]

    async def exists(self, key: str) -> bool:
        return key in self._objects

    async def put_json(self, key: str, payload: Any) -> str:
        return await self.put_bytes(
            key, json.dumps(payload, default=str).encode(), "application/json"
        )

    async def get_json(self, key: str) -> Any:
        return json.loads((await self.get_bytes(key)).decode())


class S3ObjectStore:
    """S3-compatible store (AWS S3 or local MinIO). Uses boto3 in a thread."""

    def __init__(
        self,
        bucket: str,
        *,
        endpoint_url: str | None = None,
        access_key_id: str | None = None,
        secret_access_key: str | None = None,
        region: str = "us-east-1",
    ) -> None:
        self.bucket = bucket
        self.region = region
        self._kwargs: dict[str, Any] = {"region_name": region}
        if endpoint_url:
            self._kwargs["endpoint_url"] = endpoint_url
        if access_key_id:
            self._kwargs["aws_access_key_id"] = access_key_id
        if secret_access_key:
            self._kwargs["aws_secret_access_key"] = secret_access_key
        self._client: Any = None

    def _client_or_create(self) -> Any:
        if self._client is None:
            import boto3

            self._client = boto3.client("s3", **self._kwargs)
        return self._client

    async def put_bytes(
        self, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> str:
        client = self._client_or_create()
        await asyncio.to_thread(
            client.put_object, Bucket=self.bucket, Key=key, Body=data, ContentType=content_type
        )
        return key

    async def get_bytes(self, key: str) -> bytes:
        client = self._client_or_create()
        response = await asyncio.to_thread(client.get_object, Bucket=self.bucket, Key=key)
        body = response["Body"]
        return await asyncio.to_thread(body.read)

    async def exists(self, key: str) -> bool:
        client = self._client_or_create()
        try:
            await asyncio.to_thread(client.head_object, Bucket=self.bucket, Key=key)
            return True
        except Exception:
            return False

    async def put_json(self, key: str, payload: Any) -> str:
        return await self.put_bytes(
            key, json.dumps(payload, default=str).encode(), "application/json"
        )

    async def get_json(self, key: str) -> Any:
        return json.loads((await self.get_bytes(key)).decode())


ObjectStore = InMemoryObjectStore
