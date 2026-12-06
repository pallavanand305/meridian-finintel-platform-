"""HTTP clients for control-plane and query-service."""

from __future__ import annotations

from typing import Any

import httpx

from libs.common.config import Settings
from libs.common.logging import get_logger

log = get_logger(__name__)


class UpstreamClient:
    def __init__(self, settings: Settings, *, client: httpx.AsyncClient | None = None) -> None:
        self.settings = settings
        self._client = client or httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=10.0))
        self.internal_token = getattr(settings, "internal_api_token", settings.secret_key)

    async def verify(self, authorization: str | None, api_key: str | None) -> dict[str, Any] | None:
        headers = {"X-Internal-Token": self.internal_token}
        if authorization:
            headers["Authorization"] = authorization
        if api_key:
            headers["X-API-Key"] = api_key
        try:
            resp = await self._client.post(
                f"{self.settings.control_plane_url.rstrip('/')}/api/v1/auth/verify", headers=headers
            )
            if resp.status_code != 200:
                return None
            data = resp.json()
            return data if data.get("valid") else None
        except httpx.HTTPError as exc:
            log.warning("verify_upstream_error", error=str(exc))
            return None

    async def forward(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        url = f"{self.settings.query_service_url.rstrip('/')}{path}"
        return await self._client.request(method, url, json=json, headers=headers)

    async def stream(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        url = f"{self.settings.query_service_url.rstrip('/')}{path}"
        request = self._client.build_request(method, url, json=json, headers=headers)
        return await self._client.send(request, stream=True)

    async def ingest(self, payload: dict[str, Any], headers: dict[str, str]) -> httpx.Response:
        url = f"{self.settings.ingestion_service_url.rstrip('/')}/v1/ingest"
        return await self._client.request("POST", url, json=payload, headers=headers)

    async def record_usage(self, tenant_id: str, kind: str = "query", quantity: int = 1) -> None:
        try:
            await self._client.post(
                f"{self.settings.control_plane_url.rstrip('/')}/api/v1/usage/record",
                json={"tenant_id": tenant_id, "kind": kind, "quantity": quantity},
                headers={"X-Internal-Token": self.internal_token},
                timeout=3.0,
            )
        except httpx.HTTPError as exc:
            log.warning("usage_record_failed", error=str(exc))
