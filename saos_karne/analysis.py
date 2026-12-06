from __future__ import annotations

import collections
import random
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from typing import Any

from .api import SaosClient
from .text import (
    clean_text,
    find_lower_court_reference,
    normalize_court_name,
    repertory,
)


Judgment = dict[str, Any]


@dataclass
class ScanResult:
    """Wybrane orzeczenia, liczniki skanowania i aktywne filtry wyszukiwania."""

    selected: list[Judgment] = field(default_factory=list)
    repertories: collections.Counter[str] = field(
        default_factory=collections.Counter
    )
    divisions: collections.Counter[str] = field(
        default_factory=collections.Counter
    )
    total_results: int = 0
    total_pages: int = 0
    scanned_pages: int = 0
    years: tuple[int, ...] = ()
    courts: tuple[str, ...] = ()


def _judgment_matches_filters(
    judgment: Judgment,
    *,
    years: tuple[int, ...],
    courts: tuple[str, ...],
) -> bool:
    """Sprawdza, czy wynik wyszukiwania pasuje do wybranych lat i sądów."""
    if years:
        judgment_date = judgment.get("judgmentDate", "")
        try:
            judgment_year = int(str(judgment_date).split("-", 1)[0])
        except ValueError:
            return False
        if judgment_year not in years:
            return False

    if courts:
        division = judgment.get("division") or {}
        court_data = division.get("court") or {}
        court_name = court_data.get("name", "")
        normalized_court = normalize_court_name(court_name)
        court_matches = False
        for court_filter in courts:
            normalized_filter = normalize_court_name(court_filter)
            if normalized_filter in normalized_court:
                court_matches = True
                break
            if (
                len(normalized_filter) >= 5
                and normalized_filter[:4] in normalized_court
            ):
                court_matches = True
                break
        if not court_matches:
            return False
    return True


def scan_appeals(
    client: SaosClient,
    *,
    page_size: int = 100,
    sample_size: int = 100,
    seed: int = 1,
    max_per_page: int = 5,
    scan_all_pages: bool = False,
    count_only: bool = False,
    max_pages: int | None = None,
    years: tuple[int, ...] = (),
    courts: tuple[str, ...] = (),
    workers: int = 4,
) -> ScanResult:
    """Skanuje strony sądów apelacyjnych, wybiera orzeczenia AKa i zbiera statystyki."""
    if workers < 1:
        raise ValueError("workers must be greater than zero")
    query = {
        "courtType": "COMMON",
        "ccCourtType": "APPEAL",
        "pageSize": page_size,
        "sortingField": "DATABASE_ID",
        "sortingDirection": "ASC",
    }
    if years:
        query["judgmentDateFrom"] = f"{min(years):04d}-01-01"
        query["judgmentDateTo"] = f"{max(years):04d}-12-31"

    print("Fetching first search page...", flush=True)
    first_page = client.search(**query, pageNumber=0)
    total_results = first_page["info"]["totalResults"]
    total_pages = (total_results + page_size - 1) // page_size
    page_numbers = list(range(total_pages))
    randomizer = random.Random(seed)
    if not scan_all_pages:
        randomizer.shuffle(page_numbers)
    if max_pages is not None:
        page_numbers = page_numbers[:max_pages]

    result = ScanResult(
        total_results=total_results,
        total_pages=total_pages,
        years=years,
        courts=courts,
    )
    filters = []
    if years:
        filters.append("year " + ", ".join(map(str, sorted(years))))
    if courts:
        filters.append("court " + ", ".join(courts))
    print(
        "Filters: " + "; ".join(filters)
        if filters
        else "Filters: none"
    )
    print(
        f"Appellate court judgments in SAOS: {total_results} "
        f"({total_pages} pages of up to {page_size}; "
        f"scanning {len(page_numbers)})"
    )

    def fetch_page(page_number: int) -> dict[str, Any]:
        """Pobiera stronę wyników, korzystając z pierwszej odpowiedzi, jeśli to możliwe."""
        if page_number == 0:
            return first_page
        return client.search(**query, pageNumber=page_number)

    def iter_pages():
        """Udostępnia skanowane strony; przy pełnym skanie pobiera je równolegle."""
        if scan_all_pages and workers > 1:
            with ThreadPoolExecutor(max_workers=workers) as executor:
                futures = {
                    executor.submit(fetch_page, page_number): page_number
                    for page_number in page_numbers
                }
                pending = set(futures)
                while pending:
                    completed, pending = wait(
                        pending,
                        timeout=15,
                        return_when=FIRST_COMPLETED,
                    )
                    if not completed:
                        print(
                            f"  Waiting for SAOS: {len(pending)} search pages remain...",
                            flush=True,
                        )
                        continue
                    for future in completed:
                        yield futures[future], future.result()
        else:
            for page_number in page_numbers:
                yield page_number, fetch_page(page_number)

    selected_by_page: dict[int, list[Judgment]] = {}
    for completed_pages, (page_number, page) in enumerate(iter_pages(), 1):
        page_aka: list[Judgment] = []
        for judgment in page["items"]:
            if not _judgment_matches_filters(
                judgment,
                years=years,
                courts=courts,
            ):
                continue
            cases = judgment.get("courtCases") or []
            case_number = cases[0].get("caseNumber", "") if cases else ""
            case_repertory = repertory(case_number)
            result.repertories[case_repertory] += 1
            if case_repertory != "AKa":
                continue

            division_name = judgment["division"]["name"]
            result.divisions[division_name] += 1
            if not count_only:
                page_aka.append(judgment)

        result.scanned_pages += 1
        if scan_all_pages:
            selected_by_page[page_number] = page_aka
        elif max_per_page == 0:
            result.selected.extend(page_aka)
        else:
            result.selected.extend(
                randomizer.sample(page_aka, min(max_per_page, len(page_aka)))
            )

        print(
            f"  pages completed {completed_pages}/{len(page_numbers)} "
            f"(page {page_number}); processed "
            f"{sum(result.repertories.values())} judgments, "
            f"found {result.repertories['AKa']} AKa",
            flush=True,
        )
        if (
            not scan_all_pages
            and not count_only
            and len(result.selected) >= sample_size
        ):
            break

    if scan_all_pages:
        for page_number in page_numbers:
            result.selected.extend(selected_by_page[page_number])
    else:
        result.selected = result.selected[:sample_size]
    return result


def find_judgment_in_saos(
    client: SaosClient, court: str, case_number: str
) -> tuple[str, list[Judgment]]:
    """Wyszukuje sygnaturę w SAOS i rozróżnia wyniki z tego oraz innych sądów."""
    results = client.search(caseNumber=case_number, pageSize=50)["items"]

    def court_name(judgment: Judgment) -> str:
        """Zwraca nazwę sądu zapisaną w wyniku wyszukiwania SAOS."""
        division = judgment.get("division") or {}
        court_data = division.get("court") or {}
        return court_data.get("name", "")

    same_court = [
        judgment
        for judgment in results
        if normalize_court_name(court_name(judgment))
        == normalize_court_name(court)
    ]
    if same_court:
        return "found", same_court
    if results:
        return "case number found only at another court", results
    return "not found in SAOS", []


def analyze_judgment(
    client: SaosClient,
    search_result: Judgment,
    *,
    check_lower_court: bool = True,
) -> dict[str, Any]:
    """Tworzy wiersz raportu ze szczegółów orzeczenia i opcjonalnego wyszukania wyroku I instancji."""
    data = client.judgment(search_result["id"])["data"]
    text = clean_text(data.get("textContent"))
    case_number = data["courtCases"][0]["caseNumber"]
    row: dict[str, Any] = {
        "id": data["id"],
        "appeal_case_number": case_number,
        "appeal_court": data["division"]["court"]["name"],
        "judgment_type": data["judgmentType"],
        "judgment_date": data["judgmentDate"],
        "text_length": len(text),
        "lower_court_judgments": "; ".join(
            map(str, data.get("lowerCourtJudgments") or [])
        ),
        "lower_court": "",
        "lower_case_number": "",
        "lower_court_date": "",
        "lower_court_status": "",
        "lower_court_ids": "",
        "lower_court_judgment_types": "",
        "excerpt": "",
    }

    if not text:
        row["lower_court_status"] = "No judgment text"
        return row

    reference = find_lower_court_reference(text)
    if not reference:
        row["lower_court_status"] = "No lower-court reference found in text"
        row["excerpt"] = text[:300]
        return row

    court = reference["court"]
    lower_case_number = reference["case_number"]
    if not lower_case_number:
        row["lower_court_status"] = (
            "First-instance case number is anonymized"
            if reference["anonymized"]
            else "Could not read first-instance case number"
        )
        row["excerpt"] = reference["excerpt"]
        return row

    row.update(
        lower_court=court,
        lower_case_number=lower_case_number,
        lower_court_date=reference["date"],
        excerpt=reference["excerpt"],
    )
    if not check_lower_court:
        row["lower_court_status"] = "Lower-court lookup skipped"
        return row

    status, hits = find_judgment_in_saos(client, court, lower_case_number)
    row.update(
        lower_court_status=status,
        lower_court_ids=" ".join(str(hit["id"]) for hit in hits),
        lower_court_judgment_types=" ".join(
            hit["judgmentType"] for hit in hits
        ),
    )
    return row
