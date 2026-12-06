"""CLI: ``python -m ingestion.cli ingest --ticker AAPL`` or ``... serve``."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from ingestion.container import build_container
from libs.common.config import Settings
from libs.common.logging import configure_logging, get_logger
from libs.schemas.models import FilingType

log = get_logger(__name__)


def _parse_types(value: str) -> list[FilingType]:
    types: list[FilingType] = []
    for raw in value.split(","):
        token = raw.strip().upper()
        if not token:
            continue
        if token in {f.value for f in FilingType}:
            types.append(FilingType(token))
        else:
            types.append(FilingType.OTHER)
    return types or [FilingType.TEN_K]


async def _run_ingest(args: argparse.Namespace) -> int:
    settings = Settings()
    container = build_container(settings)
    pipeline = container.pipeline
    try:
        if args.ticker:
            result = await pipeline.ingest_ticker(
                args.ticker, filing_types=_parse_types(args.types), limit=args.limit
            )
        elif args.cik:
            result = await pipeline.ingest_cik(
                args.cik, filing_types=_parse_types(args.types), limit=args.limit
            )
        else:
            print("error: provide --ticker or --cik", file=sys.stderr)
            return 2
    finally:
        await container.fetcher.close()
    print(json.dumps(result.model_dump(mode="json"), indent=2))
    return 0 if not result.errors else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ingestion")
    sub = parser.add_subparsers(dest="command", required=True)

    ingest = sub.add_parser("ingest", help="Fetch and index real EDGAR filings")
    ingest.add_argument("--ticker")
    ingest.add_argument("--cik")
    ingest.add_argument("--limit", type=int, default=1)
    ingest.add_argument("--types", default="10-K", help="Comma separated, e.g. 10-K,10-Q,8-K")
    ingest.add_argument("--tenant", default=None)

    sub.add_parser("serve", help="Run the ingestion HTTP service")

    args = parser.parse_args(argv)
    configure_logging("ingestion-worker", getattr(args, "log_level", None))
    if args.command == "serve":
        import uvicorn

        uvicorn.run("ingestion.service:app", host="0.0.0.0", port=8002)  # nosec B104
        return 0
    return asyncio.run(_run_ingest(args))


if __name__ == "__main__":
    raise SystemExit(main())
