# Przewodnik po kodzie

Ten dokument wyjaśnia działanie dwóch narzędzi projektu:

1. pobieranie i analizę orzeczeń karnych sądów apelacyjnych z sygnaturami `AKa`,
2. odczytywanie formularzy uzasadnienia UK 2 i zapisywanie ich w plikach JSON.

Instrukcje uruchamiania i pełną listę argumentów wiersza poleceń opisują
[główny README](./README.md) oraz
[instrukcja skryptu SAOS](./saos_karne/README.md).

## Mapa plików

| Plik | Rola |
|---|---|
| `eksploracja_sa_karne.py` | Punkt wejścia programu; uruchamia `saos_karne.cli.main()`. |
| `saos_karne/cli.py` | Odczytuje argumenty, uruchamia wybrany tryb i zapisuje wyniki. |
| `saos_karne/api.py` | Komunikuje się z SAOS, ponawia nieudane zapytania i zapisuje odpowiedzi w pamięci podręcznej. |
| `saos_karne/analysis.py` | Wyszukuje apelacje `AKa`, stosuje filtry, pobiera szczegóły i rozpoznaje wzmianki o wyrokach I instancji. |
| `saos_karne/text.py` | Czyści tekst i rozpoznaje sygnatury, nazwy sądów oraz wzmianki o wyrokach I instancji. |
| `saos_karne/reports.py` | Zapisuje raporty CSV i podsumowania tekstowe. |
| `uk2_parser.py` | Odczytuje formularz UK 2 z pliku HTML lub odpowiedzi JSON z SAOS. |
| `notebooks/` | Notatniki Jupyter do przeglądania raportów i dopasowań. |
| `tests/` | Testy parsera, filtrowania, pamięci podręcznej i zapisywania wyników. |

## Indeks funkcji

Opisy funkcji (docstringi) są widoczne w VS Code po najechaniu kursorem na
nazwę funkcji. Poniżej zebrano najważniejsze funkcje według ich zadań:

### CLI: `saos_karne/cli.py`

| Funkcja | Co robi |
|---|---|
| `build_parser()` | Definiuje tryby pracy i argumenty terminala. |
| `_validate_args()` | Sprawdza zakresy wartości oraz niezgodne opcje. |
| `run()` | Uruchamia wybrany tryb i zapisuje jego wyniki. |
| `parse_cached_appeals()` | Przetwarza z pamięci podręcznej pełne dane orzeczeń `AKa`, bez łączenia się z API. |
| `parse_results_file()` | Odczytuje identyfikatory z CSV, a pełne dane wskazanych orzeczeń — z pamięci podręcznej. |
| `explore_uk2_json()` | Tworzy tabelę CSV i podsumowanie na podstawie plików formularzy UK 2. |
| `organize_uk2_json()` | Kopiuje lub przenosi pliki UK 2 do podkatalogów nazwanych rokiem orzeczenia. |
| `match_lower_court_in_saos()` | Wyszukuje w SAOS unikatowe sygnatury wyroków I instancji odczytane z UK 2 lub raportu AKa. |
| `write_uk2_json()` | Zapisuje wynik odczytu formularza UK 2 dla jednego orzeczenia. |
| `main()` | Odczytuje i sprawdza argumenty, a następnie uruchamia program. |

### API i analiza: `saos_karne/api.py`, `analysis.py`

| Funkcja | Co robi |
|---|---|
| `SaosClient.get_json()` | Odczytuje odpowiedź z pamięci podręcznej albo pobiera ją z API, ponawia nieudane żądania i zapisuje wynik. |
| `SaosClient.get_cached_json()` | Odczytuje odpowiedź z pamięci podręcznej; nie łączy się z API. |
| `SaosClient.search()` / `judgment()` | Wyszukują orzeczenia lub pobierają szczegóły wskazanego orzeczenia. |
| `_judgment_matches_filters()` | Sprawdza, czy rekord SAOS pasuje do filtrów daty i sądu. |
| `scan_appeals()` | Przegląda strony wyników i wybiera lub zlicza sygnatury `AKa`. |
| `analyze_judgment()` | Tworzy wiersz raportu na podstawie pełnych danych orzeczenia. |
| `find_judgment_in_saos()` | Wyszukuje sygnaturę wyroku I instancji w SAOS i porównuje nazwę sądu. |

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

## Przebieg wyszukiwania w SAOS

```text
eksploracja_sa_karne.py
  -> cli.main() / cli.run()
     -> SaosClient
        -> search/judgments (strony wyników)
     -> scan_appeals()
        -> wybór sygnatur AKa z uwzględnieniem filtrów
     -> analyze_judgment() dla każdego wybranego orzeczenia
        -> judgments/{id} (pełne szczegóły)
        -> find_lower_court_reference() z text.py
        -> opcjonalne wyszukanie sygnatury wyroku I instancji w SAOS
     -> reports.py: CSV i podsumowanie TXT
     -> opcjonalnie uk2_parser.py: osobny JSON dla każdego formularza UK 2
```

W trybie `count` program kończy pracę po przejrzeniu stron wyników; nie pobiera
szczegółów poszczególnych orzeczeń. Tryb `parse-cache` odczytuje pełne dane
zapisane w `cache\`, bez łączenia się z API. Tryb `parse-results` korzysta
z identyfikatorów w raporcie CSV i odczytuje odpowiadające im dane z pamięci
podręcznej. Raport CSV zawiera wybrane pola orzeczenia, a nie jego pełną treść.

Tryb `explore-uk2` tworzy raport z plików zawierających niepusty formularz UK 2.
Tryb `organize-uk2` kopiuje je do podkatalogów według roku, a z opcją
`--move-uk2` przenosi je zamiast kopiować. `match-lower-court` wyszukuje
sygnatury wyroków I instancji z formularzy UK 2; brakujące dane może uzupełnić
raportem `sa_aka_all_seed1.csv`. Wyniki wyszukiwania w SAOS są kandydatami na
powiązane orzeczenia, a nie potwierdzeniem związku między nimi.

## Klient API i pamięć podręczna

`SaosClient.get_json(url, params)` jest wspólną metodą pobierającą dane:

1. Tworzy klucz pamięci podręcznej z adresu URL i parametrów zapytania. Jest
   to skrót MD5, dlatego pliki mają nazwy w rodzaju `a1b2...json`.
2. Jeśli odpowiedni plik istnieje, odczytuje go lokalnie i nie łączy się z API.
3. W przeciwnym razie wysyła żądanie HTTP. Współbieżne wątki mają oddzielne
   sesje `requests.Session`, które mogą ponownie wykorzystywać połączenia.
4. Odpowiedź zapisuje najpierw do pliku tymczasowego, a potem atomowo zmienia
   jego nazwę na docelową. Dzięki temu inny wątek nie powinien odczytać
   niepełnego pliku JSON.
5. Po błędzie żądanie jest ponawiane z coraz dłuższą przerwą. Po wyczerpaniu
   prób metoda zgłasza wyjątek.

`search()` korzysta z punktu API do wyszukiwania, a `judgment(id)` pobiera
pełne dane jednego orzeczenia. Pamięć podręczna zawiera zarówno strony
wyników, jak i szczegóły orzeczeń. Tryb `parse-cache` rozpoznaje szczegóły po
polu `data` i wybiera z nich wyłącznie sygnatury `AKa`.

## Skanowanie, filtry i analiza

`scan_appeals()` pobiera strony wyników dla sądów apelacyjnych. Z każdego
rekordu odczytuje pierwszą sygnaturę z `courtCases`. Funkcja `repertory()`
zwraca repertorium, np. `AKa` dla `II AKa 137/24`. Inne repertoria nie są
uwzględniane jako apelacje karne.

- `sample` losuje kolejność stron i wybiera próbkę, ograniczając liczbę AKa
  pobieranych z jednej strony.
- `all` przegląda wszystkie wybrane strony i pobiera szczegóły znalezionych
  orzeczeń AKa.
- `count` przegląda strony i zlicza repertoria, ale nie pobiera szczegółów
  orzeczeń.
- `parse-cache` przetwarza pełne dane orzeczeń zapisane lokalnie.
- `parse-results` przetwarza tylko orzeczenia wskazane w CSV, korzystając
  z pamięci podręcznej.

Filtr `--year` jest przekazywany do SAOS jako zakres dat od najwcześniejszego
do najpóźniejszego wybranego roku. Następnie skrypt sprawdza dokładną listę
lat. Jeśli wybierzesz np. 2022 i 2024, wyniki z 2023 zostaną odrzucone.
Filtr `--court` dopasowuje znormalizowany fragment nazwy sądu; wartość
`Warszawa` pasuje do nazwy zawierającej to miasto. Oba filtry można łączyć.

Pobieranie stron i analiza wielu orzeczeń mogą działać równolegle.
`--workers` ogranicza liczbę jednoczesnych zadań. Program używa wątków, nie
oddzielnych procesów; większość zadań czeka na odpowiedź sieciową.

`analyze_judgment()` pobiera pełny tekst, tworzy wiersz raportu i próbuje
odczytać z niego sygnaturę wyroku I instancji. Wyszukiwanie tej sygnatury
w SAOS można pominąć opcją `--skip-lower-court-check`. Status w raporcie
informuje, co udało się odczytać lub znaleźć; nie ocenia treści orzeczenia
ani nie potwierdza związku między sprawami.

## Wyrażenia regularne w `saos_karne/text.py`

Wyrażenie regularne (regex) to wzorzec służący do wyszukiwania tekstu.
W Pythonie zapis `r"..."` oznacza surowy łańcuch: ukośniki odwrotne, np.
`\s`, są przekazywane do wzorca bez dodatkowego przetwarzania. Najważniejsze
elementy użyte w tym module:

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

Wzorzec obejmuje typowe sygnatury, ale nie sprawdza poprawności wszystkich
możliwych zapisów stosowanych przez sądy.

### Początek wzmianki o wyroku I instancji

`LOWER_COURT_REFERENCE_START` szuka ogólnego początku, np. „od wyroku Sądu
Okręgowego” albo „instancji wyroku Sądu Rejonowego”. Elementy
`(?:od|instancji)` i `(?:wyroku|wyroków|wyrok|orzeczenia)` oznaczają
alternatywne warianty słów. Element `(?:łącznego\s+)?` dopuszcza, ale nie
wymaga, słowa „łącznego”.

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
używa `LOWER_COURT_REFERENCE_START` i zwraca krótki fragment do sprawdzenia.
Ekstrakcja jest heurystyczna: nietypowe sformułowanie lub anonimizacja mogą
uniemożliwić odczyt daty albo sygnatury.

### Normalizacja nazw sądów

`normalize_court_name()` zamienia nazwę na małe litery, upraszcza spacje,
kropki i myślniki oraz rozwija skróty z `COURT_ABBREVIATIONS`, np. `wlkp.`
do `wielkopolskim`. Ułatwia to porównywanie nazw, ale nie obejmuje wszystkich
możliwych wariantów nazw sądów.

## Parser UK 2

`uk2_parser.py` działa niezależnie od programu pobierającego orzeczenia.
Odczytuje zapisany plik HTML, pojedynczą odpowiedź JSON z SAOS, listę
odpowiedzi albo obiekt wyników wyszukiwania z kluczem `items`.

Przetwarzanie HTML przebiega etapami:

1. `BeautifulSoup` odczytuje tabele. Gdy zainstalowano `lxml`, parser wybiera
   go zamiast wbudowanego `html.parser`.
2. `parse_table()` zamienia wiersze `<tr>` i komórki `<td>/<th>` na obiekty
   `Row` i `Cell`. `colspan` oraz `rowspan` służą do wyznaczania kolumn.
3. `parse_cell()` zapisuje akapity komórki, linki do przepisów i pozycję
   kolumny. Ciąg złożony wyłącznie z kilku kresek (np. `-----`) jest
   traktowany jako pusty wypełniacz; myślniki w zwykłym tekście pozostają.
4. `split_sections()` rozpoznaje nagłówki znane z `SECTION_PATTERNS`. Usuwa
   ich numerację, np. `0.11.3.2.`, i przypisuje kolejne wiersze do sekcji.
5. Funkcje `parse_*()` odczytują sekcje, np. zarzuty, fakty, dowody,
   stanowisko sądu, rozstrzygnięcie i koszty.
6. Tabele zawierające „kolejny numer załącznika” są odczytywane osobno jako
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

Testy parsera korzystają z przykładowych tabel zapisanych w testach; nie
wymagają połączenia z SAOS. Sprawdzają m.in. obsługę `rowspan` i `colspan`,
pól wyboru, załączników oraz pustych wypełniaczy. Wyrażenia regularne
i rozpoznawanie nagłówków obejmują typowe warianty. Formularze o nietypowym
HTML lub innym układzie mogą jednak wymagać rozszerzenia reguł i testu
z konkretnym przykładem.
