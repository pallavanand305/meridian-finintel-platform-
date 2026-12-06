"""Knowledge graph stores: in-memory for tests/local, Neo4j 5 adapter.

Every node and edge written by graph-builder carries provenance: the source
chunk id and accession that justified it.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from libs.common.logging import get_logger

log = get_logger(__name__)


def _merge_provenance(existing: list[dict], new: list[dict]) -> list[dict]:
    seen = {(p.get("chunk_id"), p.get("accession")) for p in existing}
    merged = list(existing)
    for item in new:
        sig = (item.get("chunk_id"), item.get("accession"))
        if sig not in seen:
            seen.add(sig)
            merged.append(item)
    return merged


class InMemoryGraphStore:
    def __init__(self) -> None:
        # tenant -> key -> node
        self._nodes: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
        # tenant -> list of edges
        self._edges: dict[str, list[dict[str, Any]]] = defaultdict(list)

    def _tenant(self, tenant_id: str) -> None:
        if not tenant_id:
            raise ValueError("tenant_id is required")

    async def upsert_entities(self, tenant_id: str, entities: list[dict[str, Any]]) -> None:
        self._tenant(tenant_id)
        for entity in entities:
            key = entity["key"]
            existing = self._nodes[tenant_id].get(key)
            if existing is None:
                self._nodes[tenant_id][key] = {
                    "key": key,
                    "type": entity["type"],
                    "name": entity["name"],
                    "properties": dict(entity.get("properties", {})),
                    "provenance": list(entity.get("provenance", [])),
                }
            else:
                existing["provenance"] = _merge_provenance(
                    existing["provenance"], entity.get("provenance", [])
                )
                existing["properties"].update(entity.get("properties", {}))

    async def upsert_relations(self, tenant_id: str, relations: list[dict[str, Any]]) -> None:
        self._tenant(tenant_id)
        seen = {(e["source"], e["type"], e["target"]) for e in self._edges[tenant_id]}
        for rel in relations:
            sig = (rel["source"], rel["type"], rel["target"])
            if sig in seen:
                for edge in self._edges[tenant_id]:
                    if (edge["source"], edge["type"], edge["target"]) == sig:
                        edge["provenance"] = _merge_provenance(
                            edge["provenance"], rel.get("provenance", [])
                        )
                        break
                continue
            seen.add(sig)
            self._edges[tenant_id].append(
                {
                    "source": rel["source"],
                    "type": rel["type"],
                    "target": rel["target"],
                    "properties": dict(rel.get("properties", {})),
                    "provenance": list(rel.get("provenance", [])),
                }
            )

    async def get_company_graph(self, tenant_id: str, cik: str) -> dict[str, Any]:
        self._tenant(tenant_id)
        key = f"Company:{cik}"
        nodes = list(self._nodes[tenant_id].values())
        edges = [e for e in self._edges[tenant_id] if e["source"] == key or e["target"] == key]
        return {"company": self._nodes[tenant_id].get(key), "nodes": nodes, "edges": edges}

    async def expand(self, tenant_id: str, cik: str, *, limit: int = 20) -> list[dict[str, Any]]:
        """Return related entities (neighbours) for graph-expanded retrieval."""
        self._tenant(tenant_id)
        root = f"Company:{cik}"
        related: list[dict[str, Any]] = []
        for edge in self._edges[tenant_id]:
            if edge["source"] == root:
                node = self._nodes[tenant_id].get(edge["target"])
            elif edge["target"] == root:
                node = self._nodes[tenant_id].get(edge["source"])
            else:
                continue
            if node:
                related.append({**node, "relation": edge["type"]})
        return related[:limit]


class Neo4jGraphStore:
    def __init__(self, uri: str, user: str, password: str) -> None:
        self.uri = uri
        self.user = user
        self.password = password
        self._driver: Any = None

    def _driver_or_create(self) -> Any:
        if self._driver is None:
            from neo4j import AsyncGraphDatabase

            self._driver = AsyncGraphDatabase.driver(self.uri, auth=(self.user, self.password))
        return self._driver

    async def ensure_constraints(self) -> None:
        driver = self._driver_or_create()
        async with driver.session() as session:
            await session.run(
                "CREATE CONSTRAINT entity_key IF NOT EXISTS FOR (n:Entity) REQUIRE (n.tenant_id, n.key) IS UNIQUE"
            )

    async def upsert_entities(self, tenant_id: str, entities: list[dict[str, Any]]) -> None:
        if not tenant_id:
            raise ValueError("tenant_id is required")
        driver = self._driver_or_create()
        async with driver.session() as session:
            for e in entities:
                await session.run(
                    """
                    MERGE (n:Entity {tenant_id: $tenant_id, key: $key})
                    SET n.type = $type, n.name = $name,
                        n += $properties,
                        n.provenance = coalesce(n.provenance, []) + $provenance
                    """,
                    tenant_id=tenant_id,
                    key=e["key"],
                    type=e["type"],
                    name=e["name"],
                    properties=e.get("properties", {}),
                    provenance=e.get("provenance", []),
                )

    async def upsert_relations(self, tenant_id: str, relations: list[dict[str, Any]]) -> None:
        if not tenant_id:
            raise ValueError("tenant_id is required")
        driver = self._driver_or_create()
        async with driver.session() as session:
            for r in relations:
                rel_type = (
                    "".join(ch for ch in r["type"].upper() if ch.isalnum() or ch == "_")
                    or "RELATED_TO"
                )
                await session.run(
                    f"""
                    MATCH (a:Entity {{tenant_id: $tenant_id, key: $source}})
                    MATCH (b:Entity {{tenant_id: $tenant_id, key: $target}})
                    MERGE (a)-[rel:{rel_type}]->(b)
                    SET rel += $properties,
                        rel.provenance = coalesce(rel.provenance, []) + $provenance
                    """,
                    tenant_id=tenant_id,
                    source=r["source"],
                    target=r["target"],
                    properties=r.get("properties", {}),
                    provenance=r.get("provenance", []),
                )

    async def get_company_graph(self, tenant_id: str, cik: str) -> dict[str, Any]:
        driver = self._driver_or_create()
        async with driver.session() as session:
            result = await session.run(
                """
                MATCH (c:Entity {tenant_id: $tenant_id, key: $key})
                OPTIONAL MATCH (c)-[r]-(n:Entity {tenant_id: $tenant_id})
                RETURN c, collect(DISTINCT {source: startNode(r).key, type: type(r), target: endNode(r).key}) AS edges,
                       collect(DISTINCT n) AS neighbours
                """,
                tenant_id=tenant_id,
                key=f"Company:{cik}",
            )
            record = await result.single()
            if not record:
                return {"company": None, "nodes": [], "edges": []}
            company = dict(record["c"]) if record["c"] else None
            neighbours = [dict(n) for n in record["neighbours"] if n]
            return {"company": company, "nodes": neighbours, "edges": record["edges"]}

    async def expand(self, tenant_id: str, cik: str, *, limit: int = 20) -> list[dict[str, Any]]:
        graph = await self.get_company_graph(tenant_id, cik)
        return graph["nodes"][:limit]


GraphStore = InMemoryGraphStore
