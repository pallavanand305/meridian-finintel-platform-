"""CLI: serve the graph builder or rebuild a tenant's graph."""

from __future__ import annotations

import argparse
import asyncio
import json

from graphbuilder.container import build_container
from libs.common.logging import configure_logging


async def _rebuild(tenant_id: str) -> int:
    container = build_container()
    result = await container.builder.rebuild(tenant_id)
    print(json.dumps(result, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="graphbuilder")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("serve")
    rebuild = sub.add_parser("rebuild")
    rebuild.add_argument("--tenant", required=True)
    args = parser.parse_args(argv)
    configure_logging("graph-builder")
    if args.command == "serve":
        import uvicorn

        uvicorn.run("graphbuilder.service:app", host="0.0.0.0", port=8004)  # nosec B104
        return 0
    return asyncio.run(_rebuild(args.tenant))


if __name__ == "__main__":
    raise SystemExit(main())
