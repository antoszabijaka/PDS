from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from .analysis import ScanResult, analyze_judgment, scan_appeals
from .api import SaosClient
from .reports import write_analysis_reports, write_count_report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Fetch and analyze criminal appellate judgments from SAOS."
    )
    parser.add_argument(
        "--mode",
        choices=("sample", "all", "count"),
        default="sample",
        help=(
            "sample: random sample; all: every AKa judgment; "
            "count: count repertories without individual judgment requests"
        ),
    )
    parser.add_argument(
        "--sample-size", type=int, default=100, help="number of judgments in the sample"
    )
    parser.add_argument("--seed", type=int, default=1, help="random seed")
    parser.add_argument(
        "--max-per-page",
        type=int,
        default=5,
        help="maximum sample judgments from each page; 0 means no per-page limit",
    )
    parser.add_argument(
        "--page-size", type=int, default=100, help="results per page (1-100)"
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        help="optional page limit for testing; results may be partial",
    )
    parser.add_argument(
        "--pause", type=float, default=0.4, help="delay after a successful API request, in seconds"
    )
    parser.add_argument(
        "--retries", type=int, default=5, help="number of attempts for each API request"
    )
    parser.add_argument(
        "--skip-lower-court-check",
        action="store_true",
        help="skip the separate lookup for first-instance judgments",
    )
    parser.add_argument(
        "--year",
        dest="years",
        action="append",
        type=int,
        default=[],
        help="filter by judgment year; option can be repeated",
    )
    parser.add_argument(
        "--court",
        dest="courts",
        action="append",
        default=[],
        help="filter by appellate court name (substring match); option can be repeated",
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        help="API response cache directory (default: cache next to the entry point)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="output directory (default: results next to the entry point)",
    )
    return parser


def _validate_args(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    if args.sample_size < 1:
        parser.error("--sample-size must be greater than zero")
    if args.max_per_page < 0:
        parser.error("--max-per-page must not be negative")
    if not 1 <= args.page_size <= 100:
        parser.error("--page-size must be between 1 and 100")
    if args.max_pages is not None and args.max_pages < 1:
        parser.error("--max-pages must be greater than zero")
    if args.pause < 0:
        parser.error("--pause must not be negative")
    if args.retries < 1:
        parser.error("--retries must be greater than zero")
    if any(year < 1000 or year > 9999 for year in args.years):
        parser.error("--year must be a four-digit year")
    if any(not court.strip() for court in args.courts):
        parser.error("--court must not be empty")


def run(args: argparse.Namespace, *, script_dir: Path) -> ScanResult:
    cache_dir = args.cache_dir or script_dir / "cache"
    output_dir = args.output_dir or script_dir / "results"
    output_dir.mkdir(parents=True, exist_ok=True)
    client = SaosClient(
        cache_dir=cache_dir,
        pause=args.pause,
        retries=args.retries,
    )

    scan_all_pages = args.mode in ("all", "count")
    count_only = args.mode == "count"
    scan = scan_appeals(
        client,
        page_size=args.page_size,
        sample_size=args.sample_size,
        seed=args.seed,
        max_per_page=args.max_per_page,
        scan_all_pages=scan_all_pages,
        count_only=count_only,
        max_pages=args.max_pages,
        years=tuple(dict.fromkeys(args.years)),
        courts=tuple(dict.fromkeys(court.strip() for court in args.courts)),
    )

    if count_only:
        write_count_report(scan, output_dir)
        return scan

    rows: list[dict[str, Any]] = []
    check_lower_court = not args.skip_lower_court_check
    for index, judgment in enumerate(scan.selected, 1):
        row = analyze_judgment(
            client,
            judgment,
            check_lower_court=check_lower_court,
        )
        rows.append(row)
        print(
            f"[{index}/{len(scan.selected)}] {row['appeal_case_number']:16} "
            f"{row['judgment_type']:9} -> "
            f"{row['lower_case_number'] or '-':16} {row['lower_court_status']}"
        )

    mode = "all" if args.mode == "all" else "sample"
    write_analysis_reports(
        scan,
        rows,
        mode=mode,
        seed=args.seed,
        output_dir=output_dir,
    )
    return scan


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    _validate_args(parser, args)
    run(args, script_dir=Path(__file__).resolve().parent.parent)
