from __future__ import annotations

import argparse
import collections
import csv
import json
import shutil
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from functools import partial
from pathlib import Path
from typing import Any

from .analysis import (
    ScanResult,
    _judgment_matches_filters,
    analyze_judgment,
    find_judgment_in_saos,
    scan_appeals,
)
from .api import API_URL, SaosClient
from .reports import write_analysis_reports, write_count_report
from .text import _nominative_court_name, repertory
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


def explore_uk2_json(
    uk2_dir: Path,
    output_dir: Path,
) -> tuple[int, Path, Path]:
    """Eksploruje sparsowane JSON-y UK 2 i zapisuje tabelę oraz podsumowanie."""
    if not uk2_dir.is_dir():
        raise FileNotFoundError(f"UK 2 JSON directory does not exist: {uk2_dir}")

    csv_path = output_dir / "uk2_exploration.csv"
    summary_path = output_dir / "uk2_exploration_summary.txt"
    fields = [
        "id",
        "sygnatura",
        "data_orzeczenia",
        "rodzaj_orzeczenia",
        "sad",
        "wydzial",
        "formularz_typ",
        "podmiot_wnoszacy",
        "kierunek_zaskarzenia",
        "zakres_zaskarzenia",
        "liczba_zalacznikow",
        "liczba_zarzutow",
        "wnioski",
        "stanowisko_sadu",
        "blad",
    ]

    courts = collections.Counter()
    directions = collections.Counter()
    scopes = collections.Counter()
    appellants = collections.Counter()
    objections = collections.Counter()
    motions = collections.Counter()
    years = collections.Counter()
    invalid_count = 0
    form_count = 0
    error_count = 0
    excluded_count = 0
    processed_count = 0

    output_dir.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()

        for json_file in sorted(uk2_dir.glob("*.json")):
            processed_count += 1
            try:
                result = json.loads(json_file.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                invalid_count += 1
                excluded_count += 1
                continue
            if not isinstance(result, dict):
                invalid_count += 1
                excluded_count += 1
                continue

            metadata = result.get("metadane") or {}
            form = result.get("formularz_uk2") or {}
            error = result.get("blad")
            if not isinstance(metadata, dict):
                metadata = {}
            if not isinstance(form, dict):
                form = {}

            if not form:
                excluded_count += 1
                if error:
                    error_count += 1
                else:
                    invalid_count += 1
                continue

            row: dict[str, Any] = {
                "id": metadata.get("id") or json_file.stem,
                "sygnatura": metadata.get("sygnatura"),
                "data_orzeczenia": metadata.get("data_orzeczenia"),
                "rodzaj_orzeczenia": metadata.get("rodzaj_orzeczenia"),
                "sad": metadata.get("sad"),
                "wydzial": metadata.get("wydzial"),
                "formularz_typ": form.get("typ"),
                "liczba_zalacznikow": form.get("liczba_zalacznikow"),
                "blad": error,
            }

            form_count += 1

            court = metadata.get("sad")
            if court:
                courts[str(court)] += 1

            date = metadata.get("data_orzeczenia")
            if isinstance(date, str) and len(date) >= 4:
                years[date[:4]] += 1

            initial = form.get("czesc_wstepna") or {}
            if not isinstance(initial, dict):
                initial = {}

            applicant = initial.get("podmiot_wnoszacy_apelacje") or {}
            applicant_choices = (
                applicant.get("wybrane", [])
                if isinstance(applicant, dict)
                else []
            )
            applicant_text = "; ".join(
                str(choice) for choice in applicant_choices
                if choice
            )
            row["podmiot_wnoszacy"] = applicant_text or None
            for choice in applicant_choices:
                if choice:
                    appellants[str(choice)] += 1

            boundaries = initial.get("granice_zaskarzenia") or {}
            if not isinstance(boundaries, dict):
                boundaries = {}
            direction = boundaries.get("kierunek")
            scope = boundaries.get("zakres")
            row["kierunek_zaskarzenia"] = direction
            row["zakres_zaskarzenia"] = scope
            if direction:
                directions[str(direction)] += 1
            if scope:
                scopes[str(scope)] += 1

            objections_data = boundaries.get("zarzuty") or {}
            raised = (
                objections_data.get("podniesione", [])
                if isinstance(objections_data, dict)
                else []
            )
            row["liczba_zarzutow"] = len(raised) if isinstance(raised, list) else 0
            if isinstance(raised, list):
                for objection in raised:
                    if isinstance(objection, dict):
                        label = objection.get("podstawa") or objection.get("opis")
                        if label:
                            objections[str(label)] += 1

            motions_data = boundaries.get("wnioski") or {}
            motion_choices = (
                motions_data.get("wybrane", [])
                if isinstance(motions_data, dict)
                else []
            )
            motion_text = "; ".join(
                str(choice) for choice in motion_choices
                if choice
            )
            row["wnioski"] = motion_text or None
            for choice in motion_choices:
                if choice:
                    motions[str(choice)] += 1

            position = form.get("stanowisko")
            if isinstance(position, dict):
                position_text = position.get("tekst") or position.get("opis")
            else:
                position_text = position
            row["stanowisko_sadu"] = position_text

            writer.writerow(row)

    def counter_lines(title: str, counter: collections.Counter) -> list[str]:
        lines = [f"\n=== {title} ==="]
        for name, count in counter.most_common():
            lines.append(f"  {count:6}  {name}")
        return lines

    lines = [
        f"Skanowane pliki JSON: {processed_count}",
        f"Poprawne obiekty: {processed_count - invalid_count}",
        f"Pliki z formularzem UK 2: {form_count}",
        f"Wykluczone z tabeli: {excluded_count}",
        f"  Niepoprawne JSON-y lub wartości: {invalid_count}",
        f"  Bez formularza, z polem blad: {error_count}",
    ]
    lines.extend(counter_lines("Sądy", courts))
    lines.extend(counter_lines("Rok orzeczenia", years))
    lines.extend(counter_lines("Podmiot wnoszący apelację", appellants))
    lines.extend(counter_lines("Kierunek zaskarzenia", directions))
    lines.extend(counter_lines("Zakres zaskarzenia", scopes))
    lines.extend(counter_lines("Wnioski", motions))
    lines.extend(counter_lines("Zarzuty", objections))
    summary_path.write_text("\n".join(lines), encoding="utf-8")

    printable_lines = "\n".join(lines).encode("ascii", "replace").decode("ascii")
    print("\n" + printable_lines)
    print(f"\nSaved: {csv_path}\nSummary: {summary_path}")
    return processed_count, csv_path, summary_path


def organize_uk2_json(
    uk2_dir: Path,
    output_dir: Path,
    *,
    move: bool = False,
) -> tuple[int, Path]:
    """Kopiuje albo przenosi pliki z formularzem UK 2 do podfolderów lat."""
    if not uk2_dir.is_dir():
        raise FileNotFoundError(f"UK 2 JSON directory does not exist: {uk2_dir}")

    destination = output_dir / "uk2_by_year"
    destination.mkdir(parents=True, exist_ok=True)
    copied_count = 0
    years = collections.Counter()

    for json_file in sorted(uk2_dir.glob("*.json")):
        try:
            result = json.loads(json_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        if not isinstance(result, dict):
            continue

        form = result.get("formularz_uk2")
        if not isinstance(form, dict) or not form:
            continue

        metadata = result.get("metadane") or {}
        date = metadata.get("data_orzeczenia") if isinstance(metadata, dict) else None
        year = str(date[:4]) if isinstance(date, str) and len(date) >= 4 and date[:4].isdigit() else "bez_daty"
        year_dir = destination / year
        year_dir.mkdir(parents=True, exist_ok=True)

        target = year_dir / json_file.name
        if move:
            shutil.move(str(json_file), str(target))
        elif target.resolve() != json_file.resolve():
            shutil.copy2(json_file, target)

        copied_count += 1
        years[year] += 1

    lines = [
        f"Pliki {'przeniesione' if move else 'skopiowane'} z UK 2: {copied_count}",
        f"Katalog wynikowy: {destination}",
        "\n=== Liczba plików według lat ===",
    ]
    lines.extend(f"  {count:6}  {year}" for year, count in sorted(years.items()))
    summary_path = output_dir / "uk2_by_year_summary.txt"
    summary_path.write_text("\n".join(lines), encoding="utf-8")
    print("\n" + "\n".join(lines))
    print(f"\nSaved: {summary_path}")
    return copied_count, summary_path


def match_lower_court_in_saos(
    uk2_dir: Path,
    cache_dir: Path,
    output_dir: Path,
    *,
    pause: float = 0.4,
    retries: int = 5,
    workers: int = 4,
) -> tuple[int, Path, Path]:
    """Wyszukuje wyroki I instancji z UK 2 w API SAOS po sygnaturze."""
    if not uk2_dir.is_dir():
        raise FileNotFoundError(f"UK 2 JSON directory does not exist: {uk2_dir}")

    records: list[dict[str, Any]] = []
    seen_signatures: set[str] = set()
    csv_fallback: dict[str, dict[str, str]] = {}
    fallback_file = output_dir / "sa_aka_all_seed1.csv"
    if fallback_file.is_file():
        with fallback_file.open(encoding="utf-8-sig", newline="") as file:
            for row in csv.DictReader(file):
                judgment_id = str(row.get("id") or "").strip()
                if judgment_id:
                    csv_fallback[judgment_id] = row

    for json_file in sorted(uk2_dir.glob("*.json")):
        try:
            result = json.loads(json_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        if not isinstance(result, dict):
            continue
        form = result.get("formularz_uk2")
        if not isinstance(form, dict):
            continue
        metadata = result.get("metadane") or {}
        appeal_id = (
            str(metadata.get("id"))
            if isinstance(metadata, dict) and metadata.get("id") is not None
            else json_file.stem
        )
        initial = form.get("czesc_wstepna") or {}
        lower = (
            initial.get("wyrok_sadu_pierwszej_instancji")
            if isinstance(initial, dict)
            else None
        )
        if isinstance(lower, dict):
            case_number = str(lower.get("sygnatura") or "").strip()
            court = str(lower.get("sad") or "").strip()
            lower_date = lower.get("data")
            lower_description = lower.get("opis")
        else:
            case_number = ""
            court = ""
            lower_date = None
            lower_description = None

        fallback = csv_fallback.get(appeal_id)
        if fallback:
            if not case_number:
                case_number = str(fallback.get("lower_case_number") or "").strip()
            if not court:
                court = str(fallback.get("lower_court") or "").strip()
            if not lower_date:
                lower_date = fallback.get("lower_court_date") or None
            if not lower_description:
                lower_description = fallback.get("excerpt") or None

        if not case_number or not court:
            continue

        normalized_signature = " ".join(case_number.replace("\xa0", " ").split())
        if normalized_signature in seen_signatures:
            continue
        seen_signatures.add(normalized_signature)

        records.append({
            "appeal_id": metadata.get("id") if isinstance(metadata, dict) else None,
            "appeal_case_number": (
                metadata.get("sygnatura") if isinstance(metadata, dict) else None
            ),
            "lower_court": _nominative_court_name(court),
            "lower_case_number": normalized_signature,
            "lower_court_date": lower_date,
            "lower_court_description": lower_description,
        })

    fields = [
        "appeal_id",
        "appeal_case_number",
        "lower_court",
        "lower_case_number",
        "lower_court_date",
        "lower_court_status",
        "lower_court_ids",
        "lower_court_judgment_types",
        "lower_court_description",
    ]
    csv_path = output_dir / "uk2_lower_court_saos.csv"
    summary_path = output_dir / "uk2_lower_court_saos_summary.txt"
    output_dir.mkdir(parents=True, exist_ok=True)
    client = SaosClient(cache_dir=cache_dir, pause=pause, retries=retries)

    statuses = collections.Counter()
    rows: list[dict[str, Any]] = []

    def lookup(record: dict[str, Any]) -> dict[str, Any]:
        status, hits = find_judgment_in_saos(
            client,
            record["lower_court"],
            record["lower_case_number"],
        )
        return {
            **record,
            "lower_court_status": status,
            "lower_court_ids": " ".join(str(hit["id"]) for hit in hits),
            "lower_court_judgment_types": " ".join(
                str(hit["judgmentType"]) for hit in hits
            ),
        }

    print(
        f"Searching SAOS for {len(records)} unique first-instance case numbers...",
        flush=True,
    )
    if workers > 1:
        with ThreadPoolExecutor(max_workers=workers) as executor:
            for index, row in enumerate(executor.map(lookup, records), start=1):
                rows.append(row)
                statuses[row["lower_court_status"]] += 1
                if index % 50 == 0 or index == len(records):
                    print(
                        f"  completed {index}/{len(records)} unique signatures",
                        flush=True,
                    )
    else:
        for index, record in enumerate(records, start=1):
            row = lookup(record)
            rows.append(row)
            statuses[row["lower_court_status"]] += 1
            if index % 50 == 0 or index == len(records):
                print(
                    f"  completed {index}/{len(records)} unique signatures",
                    flush=True,
                )

    with csv_path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    lines = [
        f"Unique first-instance case numbers searched: {len(records)}",
        f"Found directly in SAOS: {statuses['found']}",
        f"Found only at another court: {statuses['case number found only at another court']}",
        f"Not found in SAOS: {statuses['not found in SAOS']}",
        "\n=== Statusy SAOS ===",
    ]
    lines.extend(
        f"  {count:6}  {status}"
        for status, count in statuses.most_common()
    )
    summary_path.write_text("\n".join(lines), encoding="utf-8")
    print("\n" + "\n".join(lines))
    print(f"\nSaved: {csv_path}\nSummary: {summary_path}")
    return len(records), csv_path, summary_path


def build_parser() -> argparse.ArgumentParser:
    """Tworzy parser argumentów terminala i definiuje dostępne tryby oraz opcje."""
    parser = argparse.ArgumentParser(
        description="Fetch and analyze criminal appellate judgments from SAOS."
    )
    parser.add_argument(
        "--mode",
        choices=("sample", "all", "count", "parse-cache", "parse-results", "explore-uk2", "organize-uk2", "match-lower-court"),
        default="sample",
        help=(
            "sample: random sample; all: every AKa judgment; "
            "count: count repertories; parse-cache: parse cached AKa judgments; "
            "parse-results: parse judgments listed in a results CSV; "
            "explore-uk2: summarize parsed UK 2 JSON files; "
            "organize-uk2: copy or move UK 2 JSON files into year folders; "
            "match-lower-court: search first-instance case numbers from UK 2 in SAOS"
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
    parser.add_argument(
        "--move-uk2",
        action="store_true",
        help="move instead of copy when organizing UK 2 JSON files",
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
    if args.move_uk2 and args.mode != "organize-uk2":
        parser.error("--move-uk2 can only be used with --mode organize-uk2")


def run(args: argparse.Namespace, *, script_dir: Path) -> ScanResult | None:
    """Uruchamia wybrany tryb i zapisuje raporty albo sparsowane pliki z cache."""
    cache_dir = args.cache_dir or script_dir / "cache"
    output_dir = args.output_dir or script_dir / "results"
    output_dir.mkdir(parents=True, exist_ok=True)
    default_uk2_dir = output_dir / "uk2"
    fallback_uk2_dir = output_dir / "all_files"
    uk2_output_dir = (
        args.uk2_output_dir
        or (
            default_uk2_dir
            if default_uk2_dir.is_dir()
            else fallback_uk2_dir
            if fallback_uk2_dir.is_dir()
            else default_uk2_dir
        )
    )
    if args.mode == "match-lower-court":
        match_lower_court_in_saos(
            uk2_output_dir,
            cache_dir,
            output_dir,
            pause=args.pause,
            retries=args.retries,
            workers=args.workers,
        )
        return None
    if args.mode == "organize-uk2":
        organize_uk2_json(
            uk2_output_dir,
            output_dir,
            move=args.move_uk2,
        )
        return None
    if args.mode == "explore-uk2":
        explore_uk2_json(uk2_output_dir, output_dir)
        return None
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
