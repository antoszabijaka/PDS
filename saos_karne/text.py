"""Czyszczenie tekstu i wzorcowe rozpoznawanie odwołań do orzeczeń."""

from __future__ import annotations

import html
import re


CASE_NUMBER_PATTERN = (
    r"[IVXLC]+\s+[A-ZŁŚŻ][A-Za-złśż]{0,4}\s+\d+\s*/\s*\d{2,4}"
)
LOWER_COURT_REFERENCE_START = (
    r"(?:od|instancji)\s+(?:wyroku|wyroków|wyrok|orzeczenia)\s+"
    r"(?:łącznego\s+)?S[ąa]du\s+(?:Okręgowego|Rejonowego)\b"
)
LOWER_COURT_REFERENCE_PATTERN = re.compile(
    r"(?:od|instancji)\s+(?:wyroku|wyroków|wyrok|orzeczenia)\s+"
    r"(?:łącznego\s+)?"
    r"(?P<court>S[ąa]du\s+(?:Okręgowego|Rejonowego)\b.{0,120}?)"
    r"\s+z\s+(?:dnia\s+)?(?P<date>.{3,40}?)"
    r".{0,40}?(?P<case_number>" + CASE_NUMBER_PATTERN + ")",
    re.IGNORECASE,
)

COURT_ABBREVIATIONS = {
    r"\bwlkp\b\.?": "wielkopolskim",
    r"\bmaz\b\.?": "mazowieckim",
    r"\bśl\b\.?": "śląskim",
    r"\btryb\b\.?": "trybunalskim",
}


def clean_text(text: str | None) -> str:
    """Usuwa znaczniki HTML, dekoduje encje i porządkuje białe znaki."""
    without_tags = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", html.unescape(without_tags)).strip()


def repertory(case_number: str | None) -> str:
    """Wyodrębnia repertorium z sygnatury albo zwraca znak '?', gdy go brak."""
    match = re.match(
        r"^\s*[IVXLC]+\s+([A-Za-zŁłŻżŚś]+)", case_number or ""
    )
    return match.group(1) if match else "?"


def normalize_court_name(name: str | None) -> str:
    """Ujednolica odstępy, interpunkcję i znane skróty w nazwie sądu."""
    normalized = re.sub(r"[\s\-–.]+", " ", (name or "").lower()).strip()
    for abbreviation, full_form in COURT_ABBREVIATIONS.items():
        normalized = re.sub(abbreviation, full_form, normalized)
    return normalized


def _nominative_court_name(name: str) -> str:
    """Odmienia rozpoznaną nazwę sądu do mianownika i usuwa nazwę wydziału."""
    name = re.sub(
        r"^S[ąa]du\s+Okręgowego", "Sąd Okręgowy", name.strip(), flags=re.I
    )
    name = re.sub(
        r"^S[ąa]du\s+Rejonowego", "Sąd Rejonowy", name, flags=re.I
    )
    name = re.sub(r"\s+w\s+[IVX]+\s+Wydziale.*$", "", name)
    return name.strip(" ,.")


def find_lower_court_reference(text: str) -> dict[str, str | bool] | None:
    """Rozpoznaje sąd, datę i sygnaturę wyroku I instancji, jeśli są dostępne."""
    match = LOWER_COURT_REFERENCE_PATTERN.search(text)
    if not match:
        start = re.search(LOWER_COURT_REFERENCE_START, text, re.IGNORECASE)
        if not start:
            return None
        excerpt = text[start.start(): start.end() + 150]
        return {
            "court": "",
            "date": "",
            "case_number": "",
            "excerpt": excerpt,
            "anonymized": "(...)" in excerpt,
        }

    case_number = re.sub(
        r"\s*/\s*",
        "/",
        re.sub(r"\s+", " ", match.group("case_number")),
    )
    return {
        "court": _nominative_court_name(match.group("court")),
        "date": match.group("date").strip(" ,"),
        "case_number": case_number,
        "excerpt": text[match.start(): match.end() + 20],
        "anonymized": False,
    }
