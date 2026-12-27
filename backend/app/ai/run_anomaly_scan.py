"""Run daily anomaly checks for explicitly configured cafés."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import uuid
from dataclasses import asdict
from zoneinfo import ZoneInfoNotFoundError

from sqlalchemy.exc import SQLAlchemyError

from app.ai.anomalies import scan_organization
from app.database.session import dispose_engine


async def _run(organizations: list[uuid.UUID], *, publish: bool, watch: bool) -> int:
    try:
        while True:
            failed = False
            for organization_id in organizations:
                try:
                    result = await scan_organization(organization_id, publish=publish)
                except (SQLAlchemyError, ValueError, ZoneInfoNotFoundError) as exc:
                    failed = True
                    sys.stderr.write(f"Scan failed for {organization_id} ({type(exc).__name__})\n")
                else:
                    if not watch or not result.already_scanned:
                        sys.stdout.write(json.dumps(asdict(result), default=str) + "\n")
                        sys.stdout.flush()
            if not watch:
                return int(failed)
            await asyncio.sleep(15 * 60)
    finally:
        await dispose_engine()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--organization-id", action="append", type=uuid.UUID, required=True)
    parser.add_argument("--publish", action="store_true", help="Create in-app notifications")
    parser.add_argument(
        "--watch", action="store_true", help="Poll for a new business day every 15 min"
    )
    args = parser.parse_args()
    try:
        return asyncio.run(_run(args.organization_id, publish=args.publish, watch=args.watch))
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
