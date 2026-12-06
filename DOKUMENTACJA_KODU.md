# Przewodnik po kodzie

Ten dokument opisuje, jak działają dwa narzędzia projektu:

1. pobieranie i analiza karnych orzeczeń apelacyjnych SAOS o sygnaturach `AKa`,
2. odczytywanie sekcji z formularza uzasadnienia UK 2 i zapisywanie ich jako JSON.

Instrukcje uruchamiania i pełna lista argumentów CLI znajdują się w
[głównym README](./README.md) i [README analizatora SAOS](./saos_karne/README.md).

## Mapa plików

| Plik | Rola |
|---|---|
| `eksploracja_sa_karne.py` | Punkt wejściowy analizatora SAOS. Przekazuje sterowanie do `saos_karne.cli.main()`. |
| `saos_karne/cli.py` | Odczytuje argumenty, uruchamia skan, analizę i zapis plików. Obsługuje też parsowanie istniejącego cache. |
| `saos_karne/api.py` | Wysyła żądania do SAOS, ponawia błędne żądania i buforuje odpowiedzi w plikach JSON. |
| `saos_karne/analysis.py` | Wyszukuje apelacje `AKa`, filtruje je, pobiera szczegóły i szuka odwołań do wyroków I instancji. |
| `saos_karne/text.py` | Czyści tekst i rozpoznaje sygnatury, nazwy sądów oraz wzmianki o wyrokach I instancji. |
| `saos_karne/reports.py` | Zapisuje raporty CSV i TXT dla trybów `sample`, `all` i `count`. |
| `uk2_parser.py` | Parsuje formularz UK 2 z HTML lub odpowiedzi JSON SAOS. |
| `tests/` | Testy regresyjne parsera, filtrowania, cache i zapisu wyników. |

## Indeks funkcji

Docstringi są widoczne w VS Code po najechaniu kursorem na nazwę funkcji.
Najważniejsze funkcje są pogrupowane według odpowiedzialności:

### CLI: `saos_karne/cli.py`

| Funkcja | Co robi |
|---|---|
| `build_parser()` | Definiuje tryby pracy i argumenty terminala. |
| `_validate_args()` | Sprawdza zakresy wartości oraz niezgodne opcje. |
| `run()` | Kieruje wykonaniem wybranego trybu i zapisuje wyniki. |
| `parse_cached_appeals()` | Parsuje z cache pełne orzeczenia `AKa`, bez API. |
| `parse_results_file()` | Bierze listę ID z CSV, a pełne dane orzeczeń z cache. |
| `explore_uk2_json()` | Łączy JSON-y UK 2 w tabelę CSV i podsumowanie częstości. |
| `organize_uk2_json()` | Kopiuje albo przenosi JSON-y UK 2 do podfolderów według roku. |
| `match_lower_court_in_saos()` | Dopasowuje unikatowe wyroki I instancji z UK 2 do API SAOS. |
| `write_uk2_json()` | Zapisuje wynik parsera UK 2 dla jednego orzeczenia. |
| `main()` | Łączy parsowanie argumentów, walidację i uruchomienie. |

### API i analiza: `saos_karne/api.py`, `analysis.py`

| Funkcja | Co robi |
|---|---|
| `SaosClient.get_json()` | Odczytuje cache albo pobiera, ponawia i zapisuje odpowiedź API. |
| `SaosClient.get_cached_json()` | Odczytuje wskazaną odpowiedź cache bez możliwości wywołania API. |
| `SaosClient.search()` / `judgment()` | Wywołują odpowiednio wyszukiwarkę i szczegóły orzeczenia. |
| `_judgment_matches_filters()` | Sprawdza datę i nazwę sądu na rekordzie SAOS. |
| `scan_appeals()` | Skanuje strony i wybiera lub zlicza repertorium `AKa`. |
| `analyze_judgment()` | Buduje wiersz raportu z pełnych szczegółów orzeczenia. |
| `find_judgment_in_saos()` | Sprawdza, czy odczytany wyrok I instancji jest w SAOS. |

### Rozpoznawanie tekstu: `saos_karne/text.py`

| Funkcja | Co robi |
|---|---|
| `clean_text()` | Usuwa znaczniki HTML i porządkuje odstępy. |
| `repertory()` | Odczytuje skrót repertorium z sygnatury. |
| `normalize_court_name()` | Ujednolica zapis nazwy sądu do porównań. |
| `find_lower_court_reference()` | Próbuje znaleźć sąd, datę i sygnaturę wyroku I instancji. |

### Parser UK 2: `uk2_parser.py`

| Etap | Główne funkcje |
|---|---|
| HTML → model tabeli | `parse_cell()`, `parse_table()`, `detect_heading()`, `split_sections()` |
| Wspólne elementy formularza | `extract_checkboxes()`, `table_records()`, `collect_links()` |
| Sekcje formularza | `parse_granice()`, `parse_fakty()`, `parse_dowody()`, `parse_stanowisko()`, `parse_uchylenie()` i pozostałe `parse_*()` |
| Wynik z jednego wejścia | `parse_uk2_html()` parsuje HTML, a `parse_judgment()` dodaje metadane SAOS. |
| Uruchomienie z terminala | `main()` odczytuje plik i zapisuje wynikowy JSON. |

## Przepływ analizatora SAOS

```text
eksploracja_sa_karne.py
  -> cli.main() / cli.run()
     -> SaosClient
        -> search/judgments (strony wyników)
     -> scan_appeals()
        -> wybór sygnatur AKa i filtrów
     -> analyze_judgment() dla każdego wybranego orzeczenia
        -> judgments/{id} (pełne szczegóły)
        -> find_lower_court_reference() z text.py
        -> opcjonalne wyszukanie wyroku sądu I instancji
     -> reports.py: CSV i podsumowanie TXT
     -> opcjonalnie uk2_parser.py: osobny JSON dla każdego formularza UK 2
```

W trybie `count` program kończy pracę po skanowaniu stron i nie pobiera
szczegółów poszczególnych orzeczeń. W trybie `parse-cache` czyta istniejące pełne odpowiedzi z katalogu `cache\`; nie
wykonuje żądań do API. `parse-results` ogranicza wybór do ID z raportu CSV i odczytuje odpowiadające
im pliki szczegółów z cache. Sam raport zawiera tylko streszczenia i wyciągnięte
pola, a cache jest dostępny bez ponownego łączenia się z API.

## Klient API i cache

`SaosClient.get_json(url, params)` jest wspólną funkcją pobierającą dane:

1. Tworzy klucz cache z adresu URL i parametrów zapytania. Klucz jest skrótem
   MD5, dlatego pliki cache mają nazwy typu `a1b2...json`.
2. Jeśli plik istnieje, odczytuje JSON lokalnie i nie łączy się z API.
3. W przeciwnym razie wysyła żądanie HTTP. Współbieżne wątki mają oddzielne
   sesje `requests.Session`, które mogą ponownie wykorzystywać połączenia.
4. Odpowiedź zapisuje najpierw do pliku tymczasowego, a potem atomowo zmienia
   jego nazwę na docelową. Dzięki temu inny wątek nie powinien odczytać
   częściowo zapisanego JSON-a.
5. Błędy żądań są ponawiane z rosnącą przerwą; po wyczerpaniu prób zgłaszany
   jest wyjątek.

`search()` korzysta z endpointu wyszukiwania. `judgment(id)` pobiera pełne
szczegóły jednego orzeczenia. Cache zawiera zarówno strony wyszukiwania, jak
i szczegóły. Tryb `parse-cache` rozpoznaje szczegóły po polu `data` i wybiera
z nich wyłącznie sygnatury `AKa`.

## Skanowanie, filtry i analiza

`scan_appeals()` pobiera strony wyników dla sądów apelacyjnych. Z każdej
pozycji bierze pierwszą sygnaturę z `courtCases`, a funkcja `repertory()`
zwraca jej repertorium, np. `AKa` z `II AKa 137/24`. Inne repertoria nie są
liczone jako karne apelacje.

- `sample` losuje strony i wybiera próbkę, z ograniczeniem liczby AKa z jednej
  strony.
- `all` skanuje wszystkie wybrane strony i zbiera wszystkie znalezione AKa.
- `count` skanuje strony, ale nie pobiera osobnych szczegółów orzeczeń.
- `parse-cache` parsuje pełne szczegóły, które są już zapisane lokalnie.
- `parse-results` parsuje tylko orzeczenia wskazane przez CSV, korzystając z cache.

Filtr `--year` jest wysyłany do SAOS jako zakres dat od najwcześniejszego do
najpóźniejszego wybranego roku. Po otrzymaniu wyników skrypt sprawdza jeszcze
dokładną listę lat, więc przy wyborze np. 2022 i 2024 odrzuci wyniki z 2023.
Filtr `--court` porównuje znormalizowany fragment nazwy sądu; podanie
`Warszawa` pasuje do nazwy sądu zawierającej to miasto. Filtry roku i sądu
działają łącznie.

Żądania stron oraz analiza wielu orzeczeń mogą działać w kilku wątkach.
`--workers` ogranicza liczbę równoległych zadań. Nie jest to multiprocessing:
zadania głównie czekają na odpowiedź sieci, więc wątki wystarczają i nie
powielają procesu Pythona.

`analyze_judgment()` pobiera pełny tekst, tworzy wiersz raportu i szuka w nim
sygnatury wyroku I instancji. Dodatkowe wyszukanie tej sygnatury w SAOS można
wyłączyć przez `--skip-lower-court-check`. Status w raporcie mówi, co udało się
odczytać lub sprawdzić; nie jest oceną merytoryczną orzeczenia.

## Jak czytać regexy w `saos_karne/text.py`

Regex to wzorzec opisujący tekst. W Pythonie zapis `r"..."` oznacza surowy
łańcuch: ukośniki odwrotne, np. `\s`, trafiają do regexu bez dodatkowego
escapowania przez Pythona. Najważniejsze elementy użyte w tym module:

| Zapis | Znaczenie |
|---|---|
| `\s` / `\s+` | biały znak / co najmniej jeden biały znak |
| `[...]` | jeden znak wybrany z podanego zbioru |
| `+` | co najmniej jedno powtórzenie poprzedniego elementu |
| `*` | zero lub więcej powtórzeń |
| `{0,4}` | od zera do czterech powtórzeń |
| `?` po elemencie | element opcjonalny |
| `*?` lub `+?` | dopasowanie „leniwe”: możliwie krótki fragment |
| `(?:...)` | grupa logiczna, której treść nie jest osobno zapamiętywana |
| `(?P<nazwa>...)` | grupa nazwana; wynik można odczytać po tej nazwie |
| `\b` | granica słowa |
| `.` | dowolny znak oprócz końca wiersza |

### Sygnatura sprawy

`CASE_NUMBER_PATTERN` rozpoznaje wzorzec podobny do `II K 123/24`:

```text
[IVXLC]+       numer wydziału zapisany cyframi rzymskimi
\s+            odstęp
[A-ZŁŚŻ]       pierwsza litera repertorium
[A-Za-złśż]{0,4} dalsze maksymalnie cztery litery repertorium
\s+\d+         odstęp i numer sprawy
/\s*\d{2,4}    ukośnik i dwu-, trzy- albo czterocyfrowy rok
```

To celowo ograniczony wzorzec dla typowych sygnatur. Nie jest pełnym
walidatorem wszystkich możliwych sygnatur sądowych.

### Początek wzmianki o wyroku I instancji

`LOWER_COURT_REFERENCE_START` szuka ogólnego początku, np. „od wyroku Sądu
Okręgowego” albo „instancji wyroku Sądu Rejonowego”. Elementy `(?:od|instancji)`
i `(?:wyroku|wyroków|wyrok|orzeczenia)` oznaczają alternatywne warianty
słowa. `(?:łącznego\s+)?` pozwala, ale nie wymaga, słowa „łącznego”.

Ten wzorzec służy jako szeroki sygnał: tekst wspomina o wyroku sądu I
instancji, nawet jeżeli nie uda się odczytać pełnej sygnatury.

### Pełna wzmianka

`LOWER_COURT_REFERENCE_PATTERN` próbuje odczytać sąd, datę i sygnaturę w
jednym fragmencie. Grupy nazwane:

- `court` — „Sądu Okręgowego/Rejonowego” wraz z możliwą lokalizacją,
- `date` — tekst pomiędzy „z” / opcjonalnym „dnia” a sygnaturą,
- `case_number` — sygnatura dopasowana przez `CASE_NUMBER_PATTERN`.

Ograniczenia typu `{0,120}`, `{3,40}` i `{0,40}` ograniczają długość
fragmentów pomiędzy tymi elementami. `re.IGNORECASE` pozwala dopasować tekst
bez względu na wielkość liter. Wcześniejsze `clean_text()` usuwa HTML i
zamienia wielokrotne białe znaki na pojedyncze odstępy, dlatego wzorzec nie
musi przechodzić przez nowe linie.

Gdy pełny wzorzec nie znajdzie wszystkich danych, `find_lower_court_reference()`
używa `LOWER_COURT_REFERENCE_START` i zwraca krótki fragment tekstu do
sprawdzenia. To ekstrakcja heurystyczna: nietypowe sformułowanie albo
anonimizacja mogą uniemożliwić odczyt daty lub sygnatury.

### Normalizacja nazw sądów

`normalize_court_name()` zamienia nazwę na małe litery, upraszcza spacje,
kropki i myślniki, a następnie rozwija skróty z `COURT_ABBREVIATIONS`, np.
`wlkp.` do `wielkopolskim`. Dzięki temu porównanie nazw jest mniej wrażliwe
na zapis, ale nie jest to pełny słownik wszystkich nazw sądów.

## Parser UK 2

`uk2_parser.py` działa niezależnie od skanera; może czytać zapisany HTML,
pojedynczą odpowiedź JSON SAOS, listę odpowiedzi albo obiekt wyszukiwania z
kluczem `items`.

Przetwarzanie HTML przebiega etapami:

1. `BeautifulSoup` odczytuje tabele. Gdy zainstalowano `lxml`, parser wybiera
   go zamiast wbudowanego `html.parser`.
2. `parse_table()` zamienia wiersze `<tr>` i komórki `<td>/<th>` na obiekty
   `Row` i `Cell`. `colspan` oraz `rowspan` służą do wyznaczania kolumn.
3. `parse_cell()` zapisuje akapity komórki, linki do przepisów i pozycję
   kolumny. Tekst złożony wyłącznie z kilku kresek (np. `-----`) jest
   traktowany jako pusty placeholder; myślniki w normalnym tekście zostają.
4. `split_sections()` rozpoznaje nagłówki znane z `SECTION_PATTERNS`. Usuwa
   ich numerację, np. `0.11.3.2.`, i przypisuje kolejne wiersze do sekcji.
5. Funkcje `parse_*()` odczytują sekcje, np. zarzuty, fakty, dowody,
   stanowisko sądu, rozstrzygnięcie i koszty.
6. Tabele zawierające „kolejny numer załącznika” są parsowane osobno jako
   `zalaczniki`, a nie dopisywane do głównej części formularza.
7. `parse_judgment()` dodaje metadane orzeczenia i opakowuje wynik.

`extract_checkboxes()` rozpoznaje zaznaczone symbole (`☒`, `☑`, `✔`, `✓`)
i niezaznaczony symbol (`☐`). Jeżeli symbol znajduje się w osobnej komórce,
tekst z kolejnych komórek tego samego wiersza jest dołączany jako opis, aż do
następnego checkboxa.

Wynik JSON ma zasadniczo taką postać:

```json
{
  "metadane": {
    "id": 500482,
    "sygnatura": "II AKa 137/24",
    "data_orzeczenia": "2024-10-03"
  },
  "formularz_uk2": {
    "czesc_wstepna": {},
    "ustalenie_faktow": {},
    "ocena_dowodow": {},
    "stanowisko_sadu_odwolawczego": [],
    "okolicznosci_z_urzedu": {},
    "rozstrzygniecie": {},
    "koszty_procesu": [],
    "podpis": {},
    "zalaczniki": []
  }
}
```

Jeżeli tekst nie zawiera formularza UK 2, `formularz_uk2` ma wartość `null`,
a wynik zawiera pole `blad`. Parser odczytuje strukturę formularza, nie
streszcza ani nie interpretuje merytorycznie całego uzasadnienia.

## Testy i ograniczenia

Testy uruchamia się poleceniem:

```powershell
python -m unittest discover -s tests -v
```

Testy parsera korzystają z lokalnych, syntetycznych tabel; nie wymagają
połączenia z SAOS. Sprawdzają m.in. zachowanie `rowspan`/`colspan`, checkboxy,
załączniki oraz puste placeholdery. Regexy i rozpoznawanie nagłówków pokrywają
typowe warianty, ale formularze o nietypowym HTML lub innym układzie mogą
wymagać rozszerzenia reguł i testu z konkretnym przykładem.
