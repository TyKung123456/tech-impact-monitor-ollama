import argparse
import asyncio
from typing import Iterable, Optional

from app.api_extensions import process_scraping_ids


async def _run(ids: Optional[Iterable[int]], force: bool) -> None:
    scraping_ids = list(ids) if ids else []
    result = await process_scraping_ids(scraping_ids=scraping_ids, force_reprocess=force)
    print("Processed", result["processed_count"], "records")
    print("  success:", result["success_count"])
    print("  failed:", result["failed_count"])
    if result["errors"]:
        print("Errors:")
        for err in result["errors"]:
            print(" -", err)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Process web_scraping rows with AI analysis and store results in articles table.",
    )
    parser.add_argument(
        "--ids",
        metavar="ID",
        type=int,
        nargs="*",
        help="Optional specific web_scraping IDs to process. If omitted, pending rows are processed (or all when --force).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Reprocess rows even if previously processed (processes all rows when no IDs provided).",
    )
    args = parser.parse_args()
    asyncio.run(_run(args.ids, args.force))


if __name__ == "__main__":
    main()
