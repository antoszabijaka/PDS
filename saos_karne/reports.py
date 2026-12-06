from __future__ import annotations

import collections
import csv
from pathlib import Path
from typing import Any

from .analysis import ScanResult
from .text import repertory


CSV_FIELDS = [
    "id",
    "appeal_case_number",
    "appeal_court",
    "judgment_type",
    "judgment_date",
    "text_length",
    "lower_court_judgments",
    "lower_court",
    "lower_case_number",
    "lower_court_date",
    "lower_court_status",
    "lower_court_ids",
    "lower_court_judgment_types",
    "excerpt",
]


def _partial_suffix(scan: ScanResult) -> str:
    """Zwraca dopisek do nazwy pliku, gdy skan nie objął wszystkich stron."""
    return "_partial" if scan.scanned_pages < scan.total_pages else ""


def write_count_report(scan: ScanResult, output_dir: Path) -> Path:
    """Zapisuje i wyświetla liczbę orzeczeń w poszczególnych repertoriach."""
    scope = (
        "all pages"
        if scan.scanned_pages == scan.total_pages
        else "a partial scan"
    )
    other_repertories = [
        f"{name}: {count}"
        for name, count in scan.repertories.most_common()
        if name != "AKa"
    ]
    lines = [
        f"Scanned {sum(scan.repertories.values())} judgments "
        f"({scan.scanned_pages}/{scan.total_pages} pages) across {scope}.",
        f"Found AKa case numbers: {scan.repertories['AKa']}",
        "Other repertories: " + ", ".join(other_repertories),
    ]
    if scan.years:
        lines.insert(1, "Years: " + ", ".join(map(str, sorted(scan.years))))
    if scan.courts:
        lines.insert(
            len(lines),
            "Courts: " + ", ".join(scan.courts),
        )
    text = "\n".join(lines)
    path = output_dir / f"sa_aka_count{_partial_suffix(scan)}.txt"
    path.write_text(text, encoding="utf-8")
    print("\n" + text)
    print(f"\nSaved: {path}")
    return path


def write_analysis_reports(
    scan: ScanResult,
    rows: list[dict[str, Any]],
    *,
    mode: str,
    seed: int,
    output_dir: Path,
) -> tuple[Path, Path]:
    """Zapisuje wybrane orzeczenia do CSV, a zbiorcze podsumowanie do TXT."""
    suffix = _partial_suffix(scan)
    csv_path = output_dir / f"sa_aka_{mode}{suffix}_seed{seed}.csv"
    summary_path = output_dir / f"summary_{mode}{suffix}_seed{seed}.txt"

    with csv_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    lines: list[str] = []
    add = lines.append
    if scan.years:
        add("Years: " + ", ".join(map(str, sorted(scan.years))))
    if scan.courts:
        add("Courts: " + ", ".join(scan.courts))
    add("=== Repertories on scanned appellate-court pages ===")
    for name, count in scan.repertories.most_common():
        add(f"  {name:6} {count}")
    add("\n=== Divisions with AKa judgments ===")
    for name, count in scan.divisions.most_common():
        add(f"  {count:5}  {name}")

    set_name = "All AKa judgments" if mode == "all" else "AKa sample"
    if suffix:
        set_name += " (partial scan)"
    add(f"\n=== {set_name}: {len(rows)} judgments ===")
    add(
        "Judgment types: "
        + str(collections.Counter(row["judgment_type"] for row in rows))
    )
    add(
        "Non-empty lowerCourtJudgments field: "
        + str(sum(bool(row["lower_court_judgments"]) for row in rows))
    )
    add("Appeal courts:")
    for name, count in collections.Counter(
        row["appeal_court"] for row in rows
    ).most_common():
        add(f"  {count:5}  {name}")
    add("Appeal judgment year:")
    years = collections.Counter(row["judgment_date"][:4] for row in rows)
    for year, count in sorted(years.items()):
        add(f"  {year}  {count}")
    add("Lower-court lookup status:")
    for status, count in collections.Counter(
        row["lower_court_status"] for row in rows
    ).most_common():
        add(f"  {count:5}  {status}")
    add("Lower-court type:")
    court_types = collections.Counter(
        " ".join(row["lower_court"].split()[:2])
        for row in rows
        if row["lower_court"]
    )
    for name, count in court_types.most_common():
        add(f"  {count:5}  {name}")
    add("Lower-court case repertories (K = criminal, Ko = compensation, etc.):")
    lower_repertories = collections.Counter(
        repertory(row["lower_case_number"])
        for row in rows
        if row["lower_case_number"]
    )
    for name, count in lower_repertories.most_common():
        add(f"  {count:5}  {name}")

    summary_path.write_text("\n".join(lines), encoding="utf-8")
    print("\n" + "\n".join(lines))
    print(f"\nSaved: {csv_path}\nSummary: {summary_path}")
    return csv_path, summary_path
