import argparse
import logging
import sys

from collector import CollectorSettings
from collector.client import OpenDotaClient
from collector.details import MatchDetailsFetcher
from collector.scanner import PublicMatchScanner
from collector.state import CollectorState
from collector.storage import BronzeStorage


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO)

    settings = CollectorSettings()

    parser = argparse.ArgumentParser(prog="collector")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("migrate")

    scan_p = sub.add_parser("scan")
    scan_p.add_argument("--pages", type=int, default=settings.scan_pages_per_run)

    fetch_p = sub.add_parser("fetch")
    fetch_p.add_argument("--limit", type=int, default=settings.details_per_run)

    args = parser.parse_args(argv)
    state = CollectorState(settings)

    try:
        if args.command == "migrate":
            versions = state.migrate()
            print(f"Applied versions: {versions}")

        elif args.command == "scan":
            client = OpenDotaClient(settings)
            scanner = PublicMatchScanner(client, state, settings.public_matches_page_size)
            res = scanner.scan(pages=args.pages)
            print(
                f"pages_scanned={res.pages_scanned} "
                f"matches_seen={res.matches_seen} "
                f"matches_enqueued={res.matches_enqueued}"
            )

        elif args.command == "fetch":
            client = OpenDotaClient(settings)
            storage = BronzeStorage(settings)
            fetcher = MatchDetailsFetcher(client, state, storage, settings)
            res = fetcher.fetch_pending(limit=args.limit)
            print(
                f"processed={res.processed} "
                f"loaded={res.loaded} "
                f"deferred={res.deferred} "
                f"failed={res.failed}"
            )

        return 0
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        state.close()

if __name__ == "__main__":
    sys.exit(main())
