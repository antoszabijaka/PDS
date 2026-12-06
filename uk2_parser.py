#!/usr/bin/env python3
"""
Parser formularza UK 2 (uzasadnienie wyroku sądu odwoławczego w sprawie karnej)
-> JSON.

Wejście:
  * plik JSON z API SAOS (pojedyncze orzeczenie: {"data": {"textContent": "<html>..."}}),
    lista takich orzeczeń albo odpowiedź wyszukiwania z kluczem "items",
  * albo surowy plik HTML z treścią orzeczenia.

Użycie:
  python uk2_parser.py orzeczenie.json -o wynik.json
  python uk2_parser.py orzeczenie.html
  cat orzeczenie.json | python uk2_parser.py -

Wymaga: beautifulsoup4 (opcjonalnie lxml – szybszy parser).
    pip install beautifulsoup4 lxml

Jak to działa (w skrócie):
  1. Wszystkie wiersze <tr> formularza są spłaszczane do listy wierszy z komórkami
     (z zachowaniem colspan/rowspan i akapitów <p>).
  2. Wiersze z jedną komórką i krótkim tekstem pasującym do znanych nagłówków
     (np. "Podniesione zarzuty", "STANOWISKO SĄDU ODWOŁAWCZEGO") dzielą formularz
     na sekcje.
  3. Każda sekcja ma osobną funkcję, która zamienia jej wiersze na strukturę JSON.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from typing import Any

from bs4 import BeautifulSoup, Tag

# --------------------------------------------------------------------------- #
# Stałe
# --------------------------------------------------------------------------- #

CHECKED = "☒☑✔✓"
UNCHECKED = "☐"
CHECKBOX_RE = re.compile(rf"^\s*([{UNCHECKED}{CHECKED}])\s*(.*)$", re.S)
DASH_PLACEHOLDER_RE = re.compile(r"^[-‐‑‒–—―−]{2,}$")
NUM_RE = re.compile(r"^\d+(\.\d+)*\.?$")

MONTHS = {
    "stycznia": 1, "lutego": 2, "marca": 3, "kwietnia": 4, "maja": 5,
    "czerwca": 6, "lipca": 7, "sierpnia": 8, "września": 9,
    "października": 10, "listopada": 11, "grudnia": 12,
}

# (nazwa sekcji, wyrażenie dopasowywane do początku nagłówka bez numeracji)
SECTION_PATTERNS: list[tuple[str, re.Pattern]] = [
    (name, re.compile(rx, re.I))
    for name, rx in [
        ("czesc_wstepna", r"CZĘŚĆ WSTĘPNA"),
        ("oznaczenie_wyroku", r"Oznaczenie wyroku sądu pierwszej instancji"),
        ("podmiot_wnoszacy", r"Podmiot wnoszący apelację$"),
        ("granice_zaskarzenia", r"Granice zaskarżenia$"),
        ("kierunek_zakres", r"Kierunek i zakres zaskarżenia"),
        ("zarzuty", r"Podniesione zarzuty"),
        ("wnioski", r"Wnioski$"),
        ("ustalenie_faktow", r"Ustalenie faktów"),
        ("fakty_udowodnione", r"Fakty uznane za udowodnione"),
        ("fakty_nieudowodnione", r"Fakty uznane za nieudowodnione"),
        ("ocena_dowodow", r"Ocena dowodów$"),
        ("dowody_podstawa", r"Dowody będące podstawą"),
        ("dowody_pominiete", r"Dowody nieuwzględnione"),
        ("stanowisko", r"STANOWISKO SĄDU ODWOŁAWCZEGO"),
        ("z_urzedu", r"OKOLICZNOŚCI PODLEGAJĄCE"),
        ("rozstrzygniecie", r"ROZSTRZYGNIĘCIE SĄDU ODWOŁAWCZEGO"),
        ("utrzymanie", r"Utrzymanie w mocy"),
        ("zmiana", r"Zmiana wyroku"),
        ("uchylenie", r"Uchylenie wyroku"),
        ("uchylenie_przyczyna", r"Przyczyna, zakres i podstawa prawna uchylenia"),
        ("uchylenie_zapatrywania", r"Zapatrywania prawne"),
        ("inne_rozstrzygniecia", r"Inne rozstrzygnięcia"),
        ("koszty", r"Koszty procesu"),
        ("podpis", r"PODPIS$"),
    ]
]


# --------------------------------------------------------------------------- #
# Model: komórka / wiersz
# --------------------------------------------------------------------------- #

def norm(text: str) -> str:
    """Normalizuje białe znaki i zamienia same kreski będące placeholderem na pusty tekst."""
    normalized = re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip()
    return "" if DASH_PLACEHOLDER_RE.fullmatch(normalized) else normalized


@dataclass
class Cell:
    """Komórka tabeli HTML z tekstem, pozycją w siatce, scaleniami i odnośnikami."""

    paragraphs: list[str]          # niepuste akapity komórki
    col: int                       # indeks pierwszej kolumny (wg colspan)
    colspan: int = 1
    rowspan: int = 1
    links: list[dict] = field(default_factory=list)   # linki <a> (przepisy)

    @property
    def text(self) -> str:
        """Zwraca tekst akapitów rozdzielony znakami nowej linii."""
        return "\n".join(self.paragraphs)

    @property
    def flat(self) -> str:
        """Zwraca tekst akapitów połączony w jeden wiersz."""
        return " ".join(self.paragraphs)

    @property
    def empty(self) -> bool:
        """Sprawdza, czy komórka zawiera tekst inny niż placeholder."""
        return not self.paragraphs


@dataclass
class Row:
    """Wiersz tabeli HTML zawierający sparsowane komórki."""

    cells: list[Cell]

    @property
    def content(self) -> list[Cell]:
        """Zwraca wyłącznie komórki zawierające tekst inny niż placeholder."""
        return [c for c in self.cells if not c.empty]

    @property
    def flat(self) -> str:
        """Zwraca tekst niepustych komórek połączony w jeden wiersz."""
        return " ".join(c.flat for c in self.content)


def _int_attr(tag: Tag, name: str) -> int:
    """Odczytuje dodatnią liczbę z atrybutu HTML span lub przyjmuje wartość 1."""
    try:
        return max(1, int(tag.get(name, 1)))
    except (TypeError, ValueError):
        return 1


def parse_cell(td: Tag, col: int) -> Cell:
    """Zamienia komórkę HTML na znormalizowane akapity i unikalne odnośniki."""
    ps = td.find_all("p")
    if ps:
        paragraphs = [norm(p.get_text()) for p in ps]
    else:  # np. <div><h2>UZASADNIENIE</h2></div>
        paragraphs = [norm(td.get_text())]
    links, seen = [], set()
    for a in td.find_all("a"):
        item = (norm(a.get_text()), a.get("title"), a.get("href"))
        if item not in seen:
            seen.add(item)
            links.append({"tekst": item[0], "tytul": item[1], "href": item[2]})
    return Cell(
        paragraphs=[p for p in paragraphs if p],
        col=col,
        colspan=_int_attr(td, "colspan"),
        rowspan=_int_attr(td, "rowspan"),
        links=links,
    )


def parse_table(table: Tag) -> list[Row]:
    """Parsuje wiersze tabeli, uwzględniając scalanie komórek w wierszach i kolumnach."""
    rows: list[Row] = []
    occupied_until: dict[int, int] = {}
    for row_index, tr in enumerate(table.find_all("tr")):
        cells, col = [], 0
        for td in tr.find_all(["td", "th"], recursive=False):
            colspan = _int_attr(td, "colspan")
            while any(
                occupied_until.get(position, 0) > row_index
                for position in range(col, col + colspan)
            ):
                col += 1
            cell = parse_cell(td, col)
            cells.append(cell)
            if cell.rowspan > 1:
                for position in range(col, col + cell.colspan):
                    occupied_until[position] = row_index + cell.rowspan
            col += cell.colspan
        if cells:
            rows.append(Row(cells))
    return rows


# --------------------------------------------------------------------------- #
# Podział na sekcje
# --------------------------------------------------------------------------- #

def detect_heading(row: Row) -> str | None:
    """Rozpoznaje nagłówek sekcji w krótkim wierszu zawierającym jedną komórkę."""
    content = row.content
    if len(content) != 1:
        return None
    text = content[0].flat
    if len(text) > 250:
        return None
    text = re.sub(r"^[\d.\s]+", "", text)      # usuń numerację "0.11.3.2. "
    for name, rx in SECTION_PATTERNS:
        if rx.match(text):
            return name
    return None


def split_sections(
    rows: list[Row], current: str | None = None
) -> tuple[dict[str | None, list[Row]], str | None]:
    """Grupuje wiersze pod rozpoznanymi nagłówkami i zwraca ostatnią sekcję."""
    sections: dict[str | None, list[Row]] = {}
    for row in rows:
        name = detect_heading(row)
        if name:
            current = name
            sections.setdefault(name, [])
        else:
            sections.setdefault(current, []).append(row)
    return sections, current


# --------------------------------------------------------------------------- #
# Narzędzia pomocnicze
# --------------------------------------------------------------------------- #

def pl_date_to_iso(text: str) -> str | None:
    """Zamienia polską datę słowną na format ISO, jeśli rozpoznano nazwę miesiąca."""
    m = re.search(r"(\d{1,2})\s+([a-ząćęłńóśźż]+)\s+(\d{4})", text, re.I)
    if not m or m.group(2).lower() not in MONTHS:
        return None
    return f"{int(m.group(3)):04d}-{MONTHS[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"


def extract_checkboxes(rows: list[Row]) -> list[dict]:
    """Odczytuje stany pól wyboru i łączy etykiety zapisane w sąsiednich komórkach."""
    out = []
    for row in rows:
        for cell_index, cell in enumerate(row.cells):
            for paragraph_index, paragraph in enumerate(cell.paragraphs):
                m = CHECKBOX_RE.match(paragraph)
                if m:
                    description = [m.group(2).strip()]
                    for following_paragraph in cell.paragraphs[paragraph_index + 1:]:
                        if CHECKBOX_RE.match(following_paragraph):
                            break
                        description.append(following_paragraph)

                    for following_cell in row.cells[cell_index + 1:]:
                        if any(
                            CHECKBOX_RE.match(p)
                            for p in following_cell.paragraphs
                        ):
                            break
                        description.extend(following_cell.paragraphs)

                    out.append({
                        "opis": " ".join(part for part in description if part).strip(),
                        "zaznaczone": m.group(1) in CHECKED,
                    })
    return out


def checked(boxes: list[dict]) -> list[str]:
    """Zwraca etykiety zaznaczonych pól wyboru."""
    return [b["opis"] for b in boxes if b["zaznaczone"]]


def collect_links(cells: list[Cell]) -> list[dict]:
    """Zbiera unikalne odnośniki do przepisów z grupy komórek."""
    out, seen = [], set()
    for c in cells:
        for link in c.links:
            key = (link["tekst"], link["tytul"])
            if key not in seen:
                seen.add(key)
                out.append(link)
    return out


def table_records(
    rows: list[Row],
    keys: list[str],
    list_keys: set[str] = frozenset(),
    links_key: str | None = None,
) -> list[dict]:
    """
    Zamienia tabelę (pierwszy wiersz = nagłówek) na listę rekordów.
    Komórki danych są przypisywane do kolumn nagłówka wg zakresu colspan,
    dzięki czemu działa też, gdy wiersz danych ma inaczej podzielone komórki.
    """
    if not rows:
        return []
    header, body = rows[0], rows[1:]
    ranges = [(c.col, c.col + c.colspan - 1) for c in header.cells]
    names = [keys[i] if i < len(keys) else f"kolumna_{i}" for i in range(len(ranges))]

    records: list[dict] = []
    for row in body:
        if not row.content:
            continue
        bucket: dict[str, list[str]] = {n: [] for n in names}
        links: dict[str, list[Cell]] = {n: [] for n in names}
        for cell in row.cells:
            for (start, end), name in zip(ranges, names):
                if start <= cell.col <= end:
                    bucket[name].extend(cell.paragraphs)
                    links[name].append(cell)
                    break
        rec: dict[str, Any] = {}
        for name in names:
            paras = bucket[name]
            if name in list_keys:
                rec[name] = paras
            else:
                rec[name] = "\n".join(paras) or None
        if links_key and links_key in links:
            rec["przepisy"] = collect_links(links[links_key])
        records.append(rec)

    if "lp" in names:
        for i, rec in enumerate(records, 1):
            rec["lp"] = rec.get("lp") or i
    return records


# --------------------------------------------------------------------------- #
# Parsery poszczególnych sekcji
# --------------------------------------------------------------------------- #

def parse_naglowek(rows: list[Row]) -> dict:
    """Odczytuje typ formularza, sygnaturę apelacji i liczbę załączników."""
    out: dict[str, Any] = {"typ": None, "sygnatura_akt": None, "liczba_zalacznikow": None}
    for row in rows:
        flat = row.flat
        m = re.search(r"Formularz\s+(UK\s*\d+)", flat, re.I)
        if m:
            out["typ"] = re.sub(r"\s+", " ", m.group(1).upper())
        cells = row.content
        for i, c in enumerate(cells[:-1]):
            if re.fullmatch(r"Sygnatura akt", c.flat, re.I):
                out["sygnatura_akt"] = cells[i + 1].flat
        if re.search(r"liczbę załączników", flat, re.I) and len(cells) >= 2:
            m = re.search(r"\d+", cells[-1].flat)
            out["liczba_zalacznikow"] = int(m.group()) if m else None
    return out


def parse_oznaczenie_wyroku(rows: list[Row]) -> dict:
    """Odczytuje opis wyroku I instancji oraz rozpoznawalne z niego pola."""
    text = " ".join(r.flat for r in rows if r.flat)
    out: dict[str, Any] = {"opis": text or None}
    m = re.match(
        r"^(?P<rodzaj>\w+)\s+(?P<sad>.+?)\s+z dnia\s+(?P<data>\d{1,2}\s+\w+\s+\d{4})\s*r?\.?"
        r"\s+w sprawie o sygn\. akt\s+(?P<sygn>.+?)\.?$",
        text,
        re.I,
    )
    if m:
        out.update(
            rodzaj=m["rodzaj"],
            sad=m["sad"],
            data=pl_date_to_iso(m["data"]),
            sygnatura=m["sygn"],
        )
    return out


def parse_podmiot(rows: list[Row]) -> dict:
    """Parsuje informację o wnoszącym apelację wraz ze wszystkimi polami wyboru."""
    boxes = extract_checkboxes(rows)
    return {"wybrane": checked(boxes), "opcje": boxes}


def parse_kierunek(rows: list[Row]) -> dict:
    """Parsuje kierunek apelacji i określa, jakiej części orzeczenia dotyczy."""
    boxes = extract_checkboxes(rows)
    state = {b["opis"].lower(): b["zaznaczone"] for b in boxes}
    kierunek = next((k for k in ("na korzyść", "na niekorzyść") if state.get(k)), None)
    zakres = next((k for k in ("w całości", "w części") if state.get(k)), None)
    czesci = [k for k, v in state.items() if k.startswith("co do") and v]
    return {"kierunek": kierunek, "zakres": zakres, "zakres_czesciowy": czesci}


def split_podstawa(opis: str) -> dict:
    """Rozdziela zarzut na tekst podstawy prawnej i opis uzasadniający."""
    m = re.match(r"^(art\.[^-–]*?k\.p\.k\.)\s*(?:[-–]\s*(.*))?$", opis, re.S)
    if m:
        return {"podstawa": m.group(1).strip(), "opis": (m.group(2) or "").strip() or None}
    return {"podstawa": None, "opis": opis}


def parse_zarzuty(rows: list[Row]) -> dict:
    """Zwraca wszystkie zarzuty apelacji oraz listę zaznaczonych pozycji."""
    opcje = [
        {**split_podstawa(b["opis"]), "zaznaczone": b["zaznaczone"]}
        for b in extract_checkboxes(rows)
    ]
    return {"podniesione": [o for o in opcje if o["zaznaczone"]], "opcje": opcje}


def parse_wnioski(rows: list[Row]) -> dict:
    """Parsuje wnioski apelacyjne wraz ze stanami pól wyboru."""
    boxes = extract_checkboxes(rows)
    return {"wybrane": [w.lower() for w in checked(boxes)], "opcje": boxes}


def parse_granice(sections: dict[str | None, list[Row]]) -> dict:
    """Łączy kierunek i zakres zaskarżenia, zarzuty oraz wnioski apelacyjne."""
    return {
        **parse_kierunek(sections.get("kierunek_zakres", [])),
        "zarzuty": parse_zarzuty(sections.get("zarzuty", [])),
        "wnioski": parse_wnioski(sections.get("wnioski", [])),
    }


def _pair_facts_with_evidence(records: list[dict]) -> None:
    """Gdy liczba faktów = liczbie dowodów, paruje je i wyciąga numery kart."""
    for rec in records:
        facts, evidence = rec.get("fakty", []), rec.get("dowody", [])
        if facts and len(facts) == len(evidence):
            pairs = []
            for f, d in zip(facts, evidence):
                m = re.search(r"\bk\.\s*([\d\s\-–,]+)", d)
                pairs.append({
                    "fakt": f,
                    "dowod": d,
                    "karta": m.group(1).strip().rstrip(",") if m else None,
                })
            rec["fakty_i_dowody"] = pairs


def parse_fakty(rows: list[Row]) -> list[dict]:
    """Parsuje tabelę faktów i łączy fakty z dowodami, jeśli ich liczby są równe."""
    recs = table_records(rows, ["lp", "oskarzony", "fakty", "dowody"], {"fakty", "dowody"})
    _pair_facts_with_evidence(recs)
    return recs


def parse_dowody(rows: list[Row]) -> list[dict]:
    """Parsuje tabelę dowodów na podstawie kolumn faktu, dowodu i uzasadnienia."""
    return table_records(rows, ["fakty", "dowody", "powody"], {"fakty", "dowody"})


def parse_stanowisko(rows: list[Row]) -> list[dict]:
    """
    Układ: [lp (rowspan)] [treść zarzutu] [☐ zasadny / ☐ częściowo / ☐ niezasadny]
           "Zwięźle o powodach uznania zarzutu..." -> uzasadnienie
           "Wniosek" -> [treść wniosku] [ocena] -> "Zwięźle o powodach uznania wniosku..." -> uzasadnienie
    Wiersze są klasyfikowane po treści, więc kilka zarzutów pod rząd też działa.
    """
    items: list[dict] = []
    current: dict | None = None
    mode = "zarzut"
    expecting: str | None = None

    for row in rows:
        content = row.content
        if not content:
            continue
        flat = row.flat
        if re.match(r"^Lp\.?\s*Zarzut", flat, re.I):
            continue

        box_cells = [
            c for c in row.cells
            if c.paragraphs and all(CHECKBOX_RE.match(p) for p in c.paragraphs)
        ]
        is_assessment = any(
            re.search(r"zasadn", p, re.I) for c in box_cells for p in c.paragraphs
        )

        if is_assessment:
            ocena = next(iter(checked(extract_checkboxes([Row(box_cells)]))), None)
            text_cells = [
                c for c in content
                if not any(c is b for b in box_cells)
                and not (c.rowspan > 1 and len(c.flat) <= 3)
            ]
            block = {
                "tresc": "\n".join(c.text for c in text_cells) or None,
                "ocena": ocena,
                "uzasadnienie": None,
                "przepisy": [],
            }
            if mode == "wniosek" and current is not None:
                current["wniosek"] = block
                mode = "zarzut"
            else:
                lp_cell = next((c for c in row.cells if c.rowspan > 1), None)
                current = {
                    "lp": (lp_cell.flat if lp_cell and lp_cell.flat else len(items) + 1),
                    "zarzut": block,
                    "wniosek": None,
                }
                items.append(current)
            continue

        if re.fullmatch(r"Wniosek", flat, re.I):
            mode = "wniosek"
            continue

        m = re.match(r"^Zwięźle o powodach uznania (zarzutu|wniosku)", flat, re.I)
        if m:
            expecting = "zarzut" if m.group(1).lower() == "zarzutu" else "wniosek"
            continue

        if expecting and current is not None and current.get(expecting):
            current[expecting]["uzasadnienie"] = "\n\n".join(
                p for c in content for p in c.paragraphs
            )
            current[expecting]["przepisy"] = collect_links(content)
            expecting = None

    return items


def parse_z_urzedu(rows: list[Row]) -> dict:
    """Oddziela okoliczności uwzględnione z urzędu od ich opisu."""
    okolicznosci: list[str] = []
    uzasadnienie: list[str] = []
    in_reason = False
    for row in rows:
        if not row.content:
            continue
        flat = row.flat
        if flat.startswith("Wskazać wszystkie"):
            continue
        if flat.startswith("Zwięźle o powodach"):
            in_reason = True
            continue
        paras = [
            p for c in row.content
            if not (c.colspan <= 3 and NUM_RE.match(c.flat))
            for p in c.paragraphs
        ]
        (uzasadnienie if in_reason else okolicznosci).extend(paras)
    return {
        "okolicznosci": okolicznosci,
        "uzasadnienie": "\n\n".join(uzasadnienie) or None,
    }


def parse_labeled(
    rows: list[Row], labels: list[tuple[str, str]], first_key: str
) -> list[dict]:
    """Rekordy typu: etykieta (kursywa) -> wartość, powtarzane dla kolejnych pozycji."""
    compiled = [(re.compile(rx, re.I), key) for rx, key in labels]
    records: list[dict[str, list[str]]] = []
    cur: dict[str, list[str]] = {}
    key: str | None = None
    for row in rows:
        content = [c for c in row.content if c.rowspan <= 1]   # pomijamy numerację "1.3.1"
        if not content:
            continue
        flat = " ".join(c.flat for c in content)
        matched = next((k for rx, k in compiled if rx.match(flat)), None)
        if matched:
            if matched == first_key and first_key in cur:
                records.append(cur)
                cur = {}
            cur.setdefault(matched, [])
            key = matched
        elif key:
            cur[key].extend(p for c in content for p in c.paragraphs)
    records.append(cur)

    out = []
    for r in records:
        rec = {k: "\n\n".join(v) or None for k, v in r.items()}
        if any(rec.values()):
            out.append(rec)
    return out


def parse_utrzymanie(rows: list[Row]) -> list[dict]:
    """Parsuje przedmiot i uzasadnienie wyroku utrzymanego przez sąd odwoławczy."""
    return parse_labeled(
        rows,
        [(r"^Przedmiot utrzymania", "przedmiot"), (r"^Zwięźle o powodach", "uzasadnienie")],
        "przedmiot",
    )


def parse_zmiana(rows: list[Row]) -> list[dict]:
    """Parsuje przedmiot i uzasadnienie zmian wyroku sądu I instancji."""
    return parse_labeled(
        rows,
        [(r"^Przedmiot i zakres zmiany", "przedmiot_i_zakres"),
         (r"^Zwięźle o powodach", "uzasadnienie")],
        "przedmiot_i_zakres",
    )


def parse_uchylenie(przyczyny_rows: list[Row], zapatrywania_rows: list[Row]) -> dict:
    """Parsuje przyczyny uchylenia, ich podstawy prawne i wskazania prawne."""
    entries: list[dict] = []
    expecting = False
    for row in przyczyny_rows:
        if not row.content:
            continue
        box_cell = next(
            (c for c in row.cells if c.paragraphs and CHECKBOX_RE.match(c.paragraphs[0])), None
        )
        if box_cell:
            m = CHECKBOX_RE.match(box_cell.paragraphs[0])
            other = [
                c.flat for c in row.content
                if c is not box_cell and not NUM_RE.match(c.flat)
            ]
            entries.append({
                "przyczyna": " ".join(other) or None,
                "podstawa_prawna": m.group(2).strip(),
                "zaznaczone": m.group(1) in CHECKED,
                "uzasadnienie": None,
            })
            expecting = False
        elif row.flat.startswith("Zwięźle o powodach"):
            expecting = True
        elif expecting and entries:
            entries[-1]["uzasadnienie"] = "\n\n".join(p for c in row.content for p in c.paragraphs)
            expecting = False

    zapatrywania = "\n\n".join(p for r in zapatrywania_rows for c in r.content for p in c.paragraphs)
    return {
        "przyczyny": entries,
        "wybrane": [e for e in entries if e["zaznaczone"]],
        "zapatrywania_prawne": zapatrywania or None,
    }


def parse_podpis(rows: list[Row]) -> dict:
    """Odczytuje tekst podpisu i rozdziela go na wpisy z nazwiskami sędziów."""
    text = " ".join(r.flat for r in rows if r.flat)
    sedziowie = [s.strip() for s in re.split(r"\s+(?=(?:SS[OAR]|S[OAR])\s)", text) if s.strip()]
    return {"tekst": text or None, "sklad": sedziowie}


def parse_zalacznik(rows: list[Row]) -> dict:
    """Załącznik 'Granice zaskarżenia' (osobna tabela na końcu formularza)."""
    sections, _ = split_sections(rows)
    out: dict[str, Any] = {}
    label_map = {
        "Podmiot wnoszący apelację": "podmiot_wnoszacy",
        "Rozstrzygnięcie, brak rozstrzygnięcia": "rozstrzygniecie_ktorego_dotyczy_apelacja",
    }
    for row in sections.get("granice_zaskarzenia", []):
        content = row.content
        if len(content) == 1:
            m = re.search(r"numer załącznika\s+(\d+)", content[0].flat, re.I)
            if m:
                out["numer"] = int(m.group(1))
        elif len(content) == 2:
            label = content[0].flat
            key = next((v for k, v in label_map.items() if label.startswith(k)), label)
            out[key] = content[1].flat
    out.update(parse_granice(sections))
    return out


# --------------------------------------------------------------------------- #
# Całość formularza
# --------------------------------------------------------------------------- #

def parse_uk2_html(html: str, parser: str = "html.parser") -> dict | None:
    """Parsuje sekcje formularza UK 2 i załączniki z HTML albo zwraca None, jeśli ich brak."""
    soup = BeautifulSoup(html, parser)
    for br in soup.find_all("br"):
        br.replace_with(" ")

    main_rows: list[Row] = []
    attachments: list[list[Row]] = []
    form_started = False
    for table in soup.find_all("table"):
        text = table.get_text(" ")
        if not form_started:
            if not re.search(r"Formularz\s+UK\s*2", text, re.I):
                continue
            form_started = True
        rows = parse_table(table)
        if re.search(r"kolejny\s+numer\s+załącznika", text, re.I):
            attachments.append(rows)
        else:
            main_rows.extend(rows)
    if not form_started:
        return None

    s, _ = split_sections(main_rows)
    g = lambda name: s.get(name, [])       # noqa: E731

    return {
        **parse_naglowek(g(None)),
        "czesc_wstepna": {
            "wyrok_sadu_pierwszej_instancji": parse_oznaczenie_wyroku(g("oznaczenie_wyroku")),
            "podmiot_wnoszacy_apelacje": parse_podmiot(g("podmiot_wnoszacy")),
            "granice_zaskarzenia": parse_granice(s),
        },
        "ustalenie_faktow": {
            "fakty_udowodnione": parse_fakty(g("fakty_udowodnione")),
            "fakty_nieudowodnione": parse_fakty(g("fakty_nieudowodnione")),
        },
        "ocena_dowodow": {
            "dowody_bedace_podstawa_ustalenia_faktow": parse_dowody(g("dowody_podstawa")),
            "dowody_nieuwzglednione": parse_dowody(g("dowody_pominiete")),
        },
        "stanowisko_sadu_odwolawczego": parse_stanowisko(g("stanowisko")),
        "okolicznosci_z_urzedu": parse_z_urzedu(g("z_urzedu")),
        "rozstrzygniecie": {
            "utrzymanie_w_mocy": parse_utrzymanie(g("utrzymanie")),
            "zmiana": parse_zmiana(g("zmiana")),
            "uchylenie": parse_uchylenie(g("uchylenie_przyczyna"), g("uchylenie_zapatrywania")),
            "inne_rozstrzygniecia": table_records(
                g("inne_rozstrzygniecia"), ["lp", "punkt", "okolicznosci"]
            ),
        },
        "koszty_procesu": table_records(
            g("koszty"), ["oskarzony", "punkt", "okolicznosci"], links_key="okolicznosci"
        ),
        "podpis": parse_podpis(g("podpis")),
        "zalaczniki": [parse_zalacznik(rows) for rows in attachments],
    }


def parse_judgment(obj: dict, parser: str | None = None) -> dict:
    """Parsuje jedno orzeczenie SAOS i łączy jego metadane z formularzem UK 2."""
    parser = parser or _pick_parser()
    data = obj.get("data", obj)
    meta = {
        "id": data.get("id"),
        "sygnatura": (data.get("courtCases") or [{}])[0].get("caseNumber"),
        "data_orzeczenia": data.get("judgmentDate"),
        "rodzaj_orzeczenia": data.get("judgmentType"),
        "sad": ((data.get("division") or {}).get("court") or {}).get("name"),
        "wydzial": (data.get("division") or {}).get("name"),
        "url": data.get("href"),
    }
    html = data.get("textContent") or ""
    form = parse_uk2_html(html, parser) if html else None
    result: dict[str, Any] = {"metadane": meta, "formularz_uk2": form}
    if form is None:
        result["blad"] = "Nie znaleziono formularza UK 2 w polu data.textContent"
    return result


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _pick_parser() -> str:
    """Wybiera lxml, jeśli jest dostępny, a w przeciwnym razie parser wbudowany w Pythona."""
    try:
        import lxml  # noqa: F401
        return "lxml"
    except ImportError:
        return "html.parser"


def main() -> int:
    """Odczytuje HTML lub JSON SAOS, parsuje dane i zapisuje JSON do pliku albo stdout."""
    ap = argparse.ArgumentParser(description="Wyciąga dane z formularza UK 2 do JSON.")
    ap.add_argument("input", help="plik .json (SAOS) / .html albo '-' dla stdin")
    ap.add_argument("-o", "--output", help="plik wyjściowy (domyślnie stdout)")
    ap.add_argument("--indent", type=int, default=2)
    args = ap.parse_args()

    raw = sys.stdin.read() if args.input == "-" else open(args.input, encoding="utf-8").read()
    parser = _pick_parser()

    if raw.lstrip().startswith(("{", "[")):
        obj = json.loads(raw)
        if isinstance(obj, list):
            result: Any = [parse_judgment(o, parser) for o in obj]
        elif "items" in obj:
            result = [parse_judgment(o, parser) for o in obj["items"]]
        else:
            result = parse_judgment(obj, parser)
    else:
        form = parse_uk2_html(raw, parser)
        result = {"formularz_uk2": form} if form else {"blad": "Nie znaleziono formularza UK 2"}

    out = json.dumps(result, ensure_ascii=False, indent=args.indent)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(out)
    else:
        print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())