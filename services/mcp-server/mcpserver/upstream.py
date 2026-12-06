"""HTTP client for the query and ingestion services."""

from __future__ import annotations

from typing import Any

import httpx

from libs.common.config import Settings, get_settings


class Upstream:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def _request(
        self, method: str, url: str, *, tenant: str, json: Any = None
    ) -> dict[str, Any]:
        headers = {"X-Tenant-Id": tenant}
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.request(method, url, headers=headers, json=json)
            response.raise_for_status()
            return response.json()

    async def query(self, tenant: str, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request(
            "POST", f"{self.settings.query_service_url}/v1/query", tenant=tenant, json=payload
        )

    async def filing(self, tenant: str, accession: str) -> dict[str, Any]:
        return await self._request(
            "GET", f"{self.settings.query_service_url}/v1/filings/{accession}", tenant=tenant
        )

    async def graph(self, tenant: str, cik: str) -> dict[str, Any]:
        return await self._request(
            "GET", f"{self.settings.query_service_url}/v1/graph/{cik}", tenant=tenant
        )

    async def companies(self, tenant: str) -> dict[str, Any]:
        return await self._request(
            "GET", f"{self.settings.query_service_url}/v1/companies", tenant=tenant
        )

    async def ingest(self, tenant: str, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request(
            "POST", f"{self.settings.ingestion_service_url}/v1/ingest", tenant=tenant, json=payload
        )
