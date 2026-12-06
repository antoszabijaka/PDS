from __future__ import annotations

import argparse
import csv
import json
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from functools import partial
from pathlib import Path
from typing import Any

from .analysis import (
    ScanResult,
    _judgment_matches_filters,
    analyze_judgment,
    scan_appeals,
)
from .api import API_URL, SaosClient
from .reports import write_analysis_reports, write_count_report
from .text import repertory
from uk2_parser import parse_judgment


def _write_parsed_result(
    judgment_id: int | str,
    parsed: dict[str, Any],
    output_dir: Path,
) -> Path:
    """Zapisuje sparsowany formularz UK 2 do pliku JSON nazwanego identyfikatorem."""
    output_dir.mkdir(parents=True, exist_ok=True)
    output_file = output_dir / f"{judgment_id}.json"
    output_file.write_text(
        json.dumps(parsed, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return output_file


def write_uk2_json(
    client: SaosClient,
    judgment_id: int | str,
    output_dir: Path,
) -> Path:
    """Parsuje zapisane w cache szczegóły orzeczenia i zapisuje wynik UK 2 jako JSON."""
    parsed = parse_judgment(client.judgment(judgment_id))
    return _write_parsed_result(judgment_id, parsed, output_dir)


def parse_cached_appeals(
    cache_dir: Path,
    output_dir: Path,
    *,
    years: tuple[int, ...] = (),
    courts: tuple[str, ...] = (),
) -> int:
    """Parsuje pełne szczegóły orzeczeń AKa z cache bez wysyłania żądań do API."""
    if not cache_dir.is_dir():
        raise FileNotFoundError(f"SAOS cache directory does not exist: {cache_dir}")

    cache_files = sorted(cache_dir.glob("*.json"))
    print(f"Scanning {len(cache_files)} cached SAOS responses...", flush=True)
    cached_judgments: list[tuple[int | str, dict[str, Any], str]] = []
    for cache_file in cache_files:
        response = json.loads(cache_file.read_text(encoding="utf-8"))
        data = response.get("data") if isinstance(response, dict) else None
        if not isinstance(data, dict):
            continue
        cases = data.get("courtCases") or []
        case_number = cases[0].get("caseNumber", "") if cases else ""
        if repertory(case_number) != "AKa":
            continue
        if not _judgment_matches_filters(
            data,
            years=years,
            courts=courts,
        ):
            continue
        judgment_id = data.get("id")
        if judgment_id is None:
            raise ValueError(f"Cached AKa judgment has no ID: {cache_file}")
        cached_judgments.append((judgment_id, response, case_number))

    print(f"Found {len(cached_judgments)} cached AKa judgments to parse.", flush=True)
    for index, (judgment_id, response, case_number) in enumerate(
        cached_judgments, 1
    ):
        output_file = _write_parsed_result(
            judgment_id,
            parse_judgment(response),
            output_dir,
        )
        print(
            f"[{index}/{len(cached_judgments)}] {case_number}: "
            f"saved {output_file.name}",
            flush=True,
        )
    return len(cached_judgments)


def parse_results_file(
    results_file: Path,
    cache_dir: Path,
    output_dir: Path,
) -> int:
    """Parsuje orzeczenia wskazane w CSV, korzystając z ich pełnych danych w cache."""
    if not results_file.is_file():
        raise FileNotFoundError(f"Results CSV file does not exist: {results_file}")
    if not cache_dir.is_dir():
        raise FileNotFoundError(f"SAOS cache directory does not exist: {cache_dir}")

    with results_file.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if not reader.fieldnames or "id" not in reader.fieldnames:
            raise ValueError(f"Results CSV must contain an 'id' column: {results_file}")
        judgment_ids: list[str] = []
        seen_ids: set[str] = set()
        for line_number, row in enumerate(reader, start=2):
            judgment_id = (row.get("id") or "").strip()
            if not judgment_id:
                raise ValueError(
                    f"Missing judgment ID in {results_file} at line {line_number}"
                )
            if judgment_id not in seen_ids:
                seen_ids.add(judgment_id)
                judgment_ids.append(judgment_id)

    print(
        f"Reading {len(judgment_ids)} unique judgment IDs from {results_file.name}...",
        flush=True,
    )
    if not judgment_ids:
        return 0

    client = SaosClient(cache_dir=cache_dir)
    responses: dict[str, dict[str, Any]] = {}
    missing_ids = []
    for judgment_id in judgment_ids:
        try:
            responses[judgment_id] = client.get_cached_json(
                f"{API_URL}/judgments/{judgment_id}"
            )
        except FileNotFoundError:
            missing_ids.append(judgment_id)
    if missing_ids:
        raise FileNotFoundError(
            "Full judgment details are missing from cache for IDs: "
            + ", ".join(missing_ids)
        )

    print(f"Found cached details for all {len(judgment_ids)} selected judgments.", flush=True)
    for index, judgment_id in enumerate(judgment_ids, 1):
        output_file = _write_parsed_result(
            judgment_id,
            parse_judgment(responses[judgment_id]),
            output_dir,
        )
        print(
            f"[{index}/{len(judgment_ids)}] {judgment_id}: saved {output_file.name}",
            flush=True,
        )
    return len(judgment_ids)


def build_parser() -> argparse.ArgumentParser:
    """Tworzy parser argumentów terminala i definiuje dostępne tryby oraz opcje."""
    parser = argparse.ArgumentParser(
        description="Fetch and analyze criminal appellate judgments from SAOS."
    )
    parser.add_argument(
        "--mode",
        choices=("sample", "all", "count", "parse-cache", "parse-results"),
        default="sample",
        help=(
            "sample: random sample; all: every AKa judgment; "
            "count: count repertories; parse-cache: parse cached AKa judgments; "
            "parse-results: parse judgments listed in a results CSV"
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
        "--workers",
        type=int,
        default=4,
        help="maximum concurrent API requests (use a low value to avoid rate limits)",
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
        "--uk2-output-dir",
        type=Path,
        help="optionally save one parsed UK 2 JSON per judgment in this directory",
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
    parser.add_argument(
        "--results-file",
        type=Path,
        help="CSV report to use as the judgment selection for parse-results mode",
    )
    return parser


def _validate_args(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Odrzuca nieprawidłowe lub niezgodne ze sobą argumenty terminala."""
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
    if args.workers < 1:
        parser.error("--workers must be greater than zero")
    if any(year < 1000 or year > 9999 for year in args.years):
        parser.error("--year must be a four-digit year")
    if any(not court.strip() for court in args.courts):
        parser.error("--court must not be empty")
    if args.mode == "count" and args.uk2_output_dir is not None:
        parser.error("--uk2-output-dir cannot be used with count mode")
    if args.mode == "parse-results" and args.results_file is None:
        parser.error("--results-file is required with --mode parse-results")
    if args.mode != "parse-results" and args.results_file is not None:
        parser.error("--results-file can only be used with --mode parse-results")


def run(args: argparse.Namespace, *, script_dir: Path) -> ScanResult | None:
    """Uruchamia wybrany tryb i zapisuje raporty albo sparsowane pliki z cache."""
    cache_dir = args.cache_dir or script_dir / "cache"
    output_dir = args.output_dir or script_dir / "results"
    output_dir.mkdir(parents=True, exist_ok=True)
    uk2_output_dir = args.uk2_output_dir or output_dir / "uk2"
    if args.mode == "parse-cache":
        parse_cached_appeals(
            cache_dir,
            uk2_output_dir,
            years=tuple(dict.fromkeys(args.years)),
            courts=tuple(dict.fromkeys(court.strip() for court in args.courts)),
        )
        return None
    if args.mode == "parse-results":
        parse_results_file(
            args.results_file,
            cache_dir,
            uk2_output_dir,
        )
        return None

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
        workers=args.workers,
    )

    if count_only:
        write_count_report(scan, output_dir)
        return scan

    check_lower_court = not args.skip_lower_court_check
    analyze = partial(
        analyze_judgment,
        client,
        check_lower_court=check_lower_court,
    )
    save_uk2 = args.uk2_output_dir is not None

    def process_judgment(
        judgment: dict[str, Any],
    ) -> tuple[dict[str, Any], Path | None]:
        """Analizuje orzeczenie i opcjonalnie zapisuje sparsowany formularz UK 2."""
        row = analyze(judgment)
        parsed_path = (
            write_uk2_json(client, judgment["id"], uk2_output_dir)
            if save_uk2
            else None
        )
        return row, parsed_path

    print(
        f"Analyzing {len(scan.selected)} judgments "
        f"with up to {args.workers} concurrent workers...",
        flush=True,
    )
    rows_by_index: dict[int, dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(process_judgment, judgment): index
            for index, judgment in enumerate(scan.selected)
        }
        pending = set(futures)
        completed_count = 0
        while pending:
            completed, pending = wait(
                pending,
                timeout=15,
                return_when=FIRST_COMPLETED,
            )
            if not completed:
                print(
                    f"  Waiting for SAOS: {len(pending)} judgments remain...",
                    flush=True,
                )
                continue
            for future in completed:
                completed_count += 1
                index = futures[future]
                row, parsed_path = future.result()
                rows_by_index[index] = row
                parsed_status = (
                    f" | UK 2 JSON: {parsed_path.name}"
                    if parsed_path is not None
                    else ""
                )
                print(
                    f"[{completed_count}/{len(futures)}] "
                    f"{row['appeal_case_number']:16} {row['judgment_type']:9} -> "
                    f"{row['lower_case_number'] or '-':16} "
                    f"{row['lower_court_status']}{parsed_status}",
                    flush=True,
                )

    rows = [rows_by_index[index] for index in range(len(scan.selected))]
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
    """Odczytuje argumenty, sprawdza je i uruchamia wybrany tryb pracy."""
    parser = build_parser()
    args = parser.parse_args()
    _validate_args(parser, args)
    run(args, script_dir=Path(__file__).resolve().parent.parent)
