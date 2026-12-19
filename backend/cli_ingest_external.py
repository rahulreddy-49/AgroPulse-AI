"""Bounded manual CLI entrypoint for verified Phase 3D.2 external data ingestion."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services.external_adapters import (  # noqa: E402
    DEFAULT_AUTO_MARKETS,
    EcAgriFoodCerealAdapter,
    MAX_AUTO_MARKETS,
    MAX_EXPLICIT_MARKETS,
    NasaPowerClimateAdapter,
    WorldBankPinkSheetAdapter,
)
from services.external_data_repository import ExternalDataRepository  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "AgroPulse-AI Phase 3D.2.1 bounded external real-world data ingestion CLI. "
            f"NASA POWER enforces MAX_AUTO_MARKETS={MAX_AUTO_MARKETS} and MAX_EXPLICIT_MARKETS={MAX_EXPLICIT_MARKETS}."
        )
    )
    parser.add_argument(
        "--source",
        required=True,
        choices=["ec", "worldbank", "nasa"],
        help="Verified external source adapter to execute.",
    )
    parser.add_argument("--db-path", default=None, help="Optional override path to SQLite DB.")
    parser.add_argument("--countries", default="FR,DE,ES,IT,PL", help="Comma-separated EU country codes for EC.")
    parser.add_argument("--date-from", default=None, help="Start date (YYYY-MM-DD for EC/NASA, YYYY-MM for WB).")
    parser.add_argument("--date-to", default=None, help="End date (YYYY-MM-DD for EC/NASA, YYYY-MM for WB).")
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help=(
            f"Max records per EC country (default: 500) OR auto-selected market count for NASA POWER "
            f"(default: {DEFAULT_AUTO_MARKETS}, allowed: 1..{MAX_AUTO_MARKETS}; rejected if exceeded, never clamped)."
        ),
    )
    parser.add_argument("--wb-local-xlsx", default=None, help="Optional local World Bank Pink Sheet .xlsx file path.")
    parser.add_argument(
        "--market-ids",
        default=None,
        help=f"Comma-separated canonical market IDs for NASA POWER (max {MAX_EXPLICIT_MARKETS}; verified coords only).",
    )
    parser.add_argument("--country-iso2", default=None, help="Country filter when auto-selecting NASA verified markets.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.limit is not None and args.limit <= 0:
        parser.error(f"--limit ({args.limit}) must be a positive integer.")

    if args.source == "nasa":
        mids = [m.strip() for m in args.market_ids.split(",") if m.strip()] if args.market_ids is not None else None
        if args.market_ids is not None and not mids:
            parser.error("--market-ids must contain at least one non-empty market ID when provided.")
        if mids is not None and len(mids) > MAX_EXPLICIT_MARKETS:
            parser.error(
                f"--market-ids count ({len(mids)}) exceeds MAX_EXPLICIT_MARKETS={MAX_EXPLICIT_MARKETS}; "
                "requests are rejected rather than truncated."
            )
        if args.limit is not None and (args.limit <= 0 or args.limit > MAX_AUTO_MARKETS):
            parser.error(
                f"--limit ({args.limit}) for --source nasa must be between 1 and MAX_AUTO_MARKETS={MAX_AUTO_MARKETS}; "
                "excessive limits are rejected rather than clamped."
            )

    repo = ExternalDataRepository(db_path=args.db_path)

    if args.source == "ec":
        adapter = EcAgriFoodCerealAdapter(repository=repo)
        codes = [c.strip().upper() for c in args.countries.split(",") if c.strip()]
        res = adapter.ingest(
            member_state_codes=codes,
            begin_date=args.date_from or "2026-01-01",
            end_date=args.date_to or "2026-12-31",
            max_records_per_country=args.limit if args.limit is not None else 500,
        )
    elif args.source == "worldbank":
        adapter = WorldBankPinkSheetAdapter(repository=repo)
        res = adapter.ingest(
            local_xlsx_path=args.wb_local_xlsx,
            date_from=args.date_from or "2020-01",
            date_to=args.date_to,
            max_rows=args.limit,
        )
    else:
        adapter = NasaPowerClimateAdapter(repository=repo)
        mids = [m.strip() for m in args.market_ids.split(",") if m.strip()] if args.market_ids else None
        effective_auto_limit = args.limit if args.limit is not None else DEFAULT_AUTO_MARKETS
        res = adapter.ingest_markets(
            market_ids=mids,
            auto_select_limit=effective_auto_limit,
            country_iso2=args.country_iso2,
            start_date=args.date_from or "2026-11-15",
            end_date=args.date_to or "2026-11-28",
        )

    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res.get("status") in {"completed", "partial"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
