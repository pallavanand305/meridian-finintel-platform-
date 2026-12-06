"""Replay dead-lettered ingestion events back onto the primary queue.

Usage:
  python scripts/replay_dlq.py --limit 100          # replay up to 100
  python scripts/replay_dlq.py --limit 100 --dry-run

The operation is idempotent: ingestion and graph handling deduplicate by
(tenant, accession) and chunk id, so replayed events are safe.
"""

from __future__ import annotations

import argparse
import asyncio

from libs.common.config import get_settings


async def replay(limit: int, dry_run: bool) -> int:
    settings = get_settings()
    if settings.queue_backend != "redis":
        print(f"queue backend is '{settings.queue_backend}'; no Redis DLQ to replay")
        return 0
    import redis.asyncio as redis

    client = redis.from_url(settings.queue_url)
    entries = await client.xrange(settings.queue_dlq_name, count=limit)
    if not entries:
        print("DLQ is empty")
        return 0
    replayed = 0
    for entry_id, fields in entries:
        payload = fields.get(b"event") or fields.get("event")
        if not payload:
            print(f"skipping {entry_id}: no event payload")
            continue
        if dry_run:
            print(f"would replay {entry_id}: {payload[:120]}")
        else:
            await client.xadd(settings.queue_name, {"event": payload})
            await client.xdel(settings.queue_dlq_name, entry_id)
            print(f"replayed {entry_id}")
        replayed += 1
    print(f"{'would replay' if dry_run else 'replayed'} {replayed} event(s)")
    return replayed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    asyncio.run(replay(args.limit, args.dry_run))


if __name__ == "__main__":
    main()
