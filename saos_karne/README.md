# Eksploracja apelacji karnych SAOS

Narzędzie pobiera z API SAOS orzeczenia sądów apelacyjnych, rozpoznaje
sygnatury repertorium `AKa` i może analizować wzmianki o wyrokach sądów
I instancji. Pozostałe repertoria, np. `ACa`, `AKz`, `AKo` i `AKzw`, nie są
traktowane jako apelacje karne.

## Wymagania

- Python 3.10 lub nowszy
- Pakiet `requests`
- Dostęp do Internetu i API SAOS

Instalacja brakującej zależności:

```powershell
python -m pip install requests
```

Uruchamiaj polecenia z katalogu projektu, w którym znajduje się
[`eksploracja_sa_karne.py`](../eksploracja_sa_karne.py). Dostępne opcje:

```powershell
python .\eksploracja_sa_karne.py --help
```

## Tryby pracy

### Próbka

Domyślny tryb losuje maksymalnie 100 orzeczeń AKa. Bierze najwyżej 5 AKa z
każdej odwiedzonej strony wyników; strony są odwiedzane w losowej kolejności.

```powershell
python .\eksploracja_sa_karne.py --mode sample --sample-size 100 --seed 1
```

`--seed` pozwala powtórzyć losowanie, o ile zawartość SAOS się nie zmieniła.
`--max-per-page 0` wyłącza limit liczby AKa z jednej strony;
`--sample-size` nadal ogranicza rozmiar próbki.

### Zliczanie

Przegląda strony wyników i podaje liczbę znalezionych sygnatur AKa oraz
pozostałych repertoriów. Nie odpytuje osobno endpointu szczegółów każdego
orzeczenia.

```powershell
python .\eksploracja_sa_karne.py --mode count
```

To pełny skan stron, więc może potrwać. Do testu ograniczonego przebiegu:

```powershell
python .\eksploracja_sa_karne.py --mode count --max-pages 2
```

W trybach `count` i `all` strony są przetwarzane w kolejności. Użycie
`--max-pages` ogranicza wynik do początku tego porządku.

W trybach `all` i `count` strony oraz szczegóły orzeczeń pobierane są
współbieżnie (domyślnie maksymalnie 4 zapytania naraz). Zmień `--workers`,
jeśli API zacznie zwracać błędy limitu zapytań; odpowiedzi 429 są ponawiane
z rosnącą przerwą. Konsola pokazuje liczbę zakończonych stron i analiz
w trakcie pracy, a co 15 sekund informuje, jeśli nadal czeka na API.

### Wszystkie znalezione AKa

```powershell
python .\eksploracja_sa_karne.py --mode all
```

Domyślnie dla każdego orzeczenia skrypt pobiera szczegóły i dodatkowo sprawdza,
czy odnaleziona sygnatura sądu I instancji występuje w SAOS. Aby pominąć te
dodatkowe wyszukiwania:

```powershell
python .\eksploracja_sa_karne.py --mode all --skip-lower-court-check
```

Ta opcja nadal pobiera i analizuje tekst orzeczenia apelacyjnego; pomija tylko
oddzielne zapytanie sprawdzające orzeczenie I instancji.

### Filtrowanie po roku i sądzie

Jednorazowe filtrowanie po roku:

```powershell
python .\eksploracja_sa_karne.py --mode all --year 2024 --skip-lower-court-check
```

Wiele lat można przekazać przez powtórzenie opcji:

```powershell
python .\eksploracja_sa_karne.py --mode all --year 2023 --year 2024
```

Filtrowanie po nazwie sądu apelacyjnego jest dopasowywane jako fragment nazwy.
Opcję można powtórzyć dla wielu sądów:

```powershell
python .\eksploracja_sa_karne.py --mode all --court "Sąd Apelacyjny w Warszawie"
python .\eksploracja_sa_karne.py --mode all --court Warszawa --court Kraków
```

Filtry działają łącznie we wszystkich trybach i są też zapisane w raporcie.
Filtr roku jest przekazywany do SAOS, co ogranicza liczbę stron pobieranych
z API. Przy kilku rozłącznych latach pobierany jest zakres od najwcześniejszego
do najpóźniejszego roku, a potem zachowywane są tylko wybrane lata.

Opcjonalnie można zapisać osobny JSON po parserze UK 2 dla każdego pobranego
orzeczenia:

```powershell
python .\eksploracja_sa_karne.py --mode all --year 2024 --skip-lower-court-check --uk2-output-dir .\results\uk2
```

Pliki są nazwane identyfikatorem SAOS. Gdy orzeczenie nie zawiera formularza
UK 2, wynik parsera zapisuje informację w polu `blad`.

Jeżeli pełne szczegóły orzeczeń są już w cache, można sparsować je ponownie
bez wykonywania zapytań do API:

```powershell
python .\eksploracja_sa_karne.py --mode parse-cache --uk2-output-dir .\results\uk2
```

Tryb `parse-cache` wybiera z cache tylko pełne szczegóły orzeczeń AKa. Można go
dodatkowo ograniczyć filtrami `--year` i `--court`; `--cache-dir` wskazuje
katalog cache, jeśli użyto innego niż domyślny.

Jeśli chcesz sparsować tylko orzeczenia z konkretnego raportu CSV, użyj:

```powershell
python .\eksploracja_sa_karne.py --mode parse-results --results-file .\results\sa_aka_all_seed1.csv
```

Raport CSV służy tu jako lista identyfikatorów; pełne teksty formularzy są
odczytywane z właściwych plików cache. Nie są wykonywane żądania do API.
Powtórzone identyfikatory w CSV dadzą tylko jeden wynik JSON na orzeczenie.

### Eksploracja JSON-ów UK 2

Po utworzeniu plików parsera możesz zebrać dane z `results\uk2\` do jednego
raportu CSV i podsumowania częstości:

```powershell
python .\eksploracja_sa_karne.py --mode explore-uk2
```

Wyniki zapisują się jako `results\uk2_exploration.csv` oraz
`results\uk2_exploration_summary.txt`. CSV zawiera metadane orzeczenia,
podmiot wnoszący apelację, kierunek i zakres zaskarzenia, liczbę zarzutów,
wybrane wnioski i informację o błędach parsera.
Tabelę tworzą wyłącznie pliki z niepustym obiektem `formularz_uk2`;
brakujące formularze i niepoprawne JSON-y są liczone jako wykluczone,
ale nie trafiają do CSV eksploracji.

### Rozdzielenie JSON-ów UK 2 według lat

Tryb organizujący domyślnie kopiuje tylko pliki zawierające formularz UK 2:

```powershell
python .\eksploracja_sa_karne.py --mode organize-uk2
```

Powstaje katalog `results\uk2_by_year\` z podfolderami lat. To bezpieczniejsza
wersja, ponieważ pliki źródłowe pozostają w `results\uk2\`.

Przeniesienie zamiast kopiowania jest opcjonalne i jawne:

```powershell
python .\eksploracja_sa_karne.py --mode organize-uk2 --move-uk2
```

### Dopasowanie wyroków I instancji w SAOS

Tryb korzysta z pól `wyrok_sadu_pierwszej_instancji` w formularzach UK 2 i
wyszukuje unikatowe sygnatury przez API SAOS:

```powershell
python .\eksploracja_sa_karne.py --mode match-lower-court --workers 4
```

Raporty zapisują się jako `results\uk2_lower_court_saos.csv` oraz
`results\uk2_lower_court_saos_summary.txt`. Wynik rozróżnia trafienie w tym
samym sądzie, wynik znaleziony w innym sądzie i brak trafienia.

## Opcje

| Opcja | Domyślnie | Znaczenie |
|---|---:|---|
| `--mode` | `sample` | `sample`, `count`, `all`, `parse-cache`, `parse-results`, `explore-uk2` albo `organize-uk2` |
| `--sample-size` | `100` | Liczba orzeczeń w próbce; dotyczy trybu `sample` |
| `--seed` | `1` | Ziarno losowania próbki |
| `--max-per-page` | `5` | Limit AKa z jednej strony w próbce; `0` oznacza brak limitu |
| `--page-size` | `100` | Liczba rekordów na stronie SAOS, od 1 do 100 |
| `--max-pages` | bez limitu | Ogranicza liczbę stron; może dać częściowy wynik |
| `--pause` | `0.4` | Pauza w sekundach po udanym zapytaniu API |
| `--retries` | `5` | Liczba prób pobrania odpowiedzi API |
| `--workers` | `4` | Maksymalna liczba równoległych zapytań API |
| `--skip-lower-court-check` | wyłączona | Pomija oddzielne wyszukiwanie wyroku I instancji |
| `--year` | bez limitu | Rok orzeczenia; opcję można powtarzać |
| `--court` | bez limitu | Fragment nazwy sądu apelacyjnego; opcję można powtarzać |
| `--uk2-output-dir` | wyłączone | Katalog osobnych wyników JSON parsera UK 2 |
| `--cache-dir` | `cache` obok punktu wejścia | Katalog odpowiedzi API |
| `--output-dir` | `results` obok punktu wejścia | Katalog plików wynikowych |
| `--results-file` | wymagany dla `parse-results` | CSV z kolumną `id`, wybierający orzeczenia do parsowania |

Przykład zmiany tempa i katalogu wyników:

```powershell
python .\eksploracja_sa_karne.py --mode sample --sample-size 200 --seed 15 --pause 0.6 --output-dir .\results_test
```

## Wyniki i cache

Domyślne katalogi znajdują się obok skryptu uruchomieniowego:

- `cache\` — odpowiedzi API zapisane jako pliki JSON; ponowne zapytania z tymi
  samymi parametrami mogą skorzystać z cache.
- `results\` — raporty i dane.

Tryb `sample` lub `all` zapisuje plik CSV oraz podsumowanie TXT.
Przykładowe nazwy:

- `sa_aka_sample_seed1.csv`
- `sa_aka_all_seed1.csv`
- `summary_sample_seed1.txt`

Tryb `count` zapisuje `sa_aka_count.txt`. Jeśli faktycznie zeskanowano
tylko część stron, pliki wynikowe otrzymują sufiks `_partial`.

CSV zawiera m.in. `appeal_case_number`, `appeal_court`, `judgment_type`,
`judgment_date`, długość tekstu, `lower_case_number`, `lower_court`,
`lower_court_status` oraz fragment tekstu w kolumnie `excerpt`.

## Jak działa ekstrakcja

Skrypt szuka w tekście wzmianki o wyroku Sądu Okręgowego lub Rejonowego i
rozpoznawalnej sygnatury. Jest to ekstrakcja oparta na wzorcach tekstowych,
więc niestandardowe sformułowania, brak tekstu lub anonimizacja mogą
uniemożliwić odczyt danych. Statusy w kolumnie `lower_court_status` opisują,
co udało się znaleźć lub sprawdzić; nie są oceną poprawności orzeczenia.

## Układ kodu

- `api.py` — komunikacja z API, retry i cache.
- `text.py` — czyszczenie tekstu oraz rozpoznawanie repertoriów, sygnatur i sądów.
- `analysis.py` — skanowanie stron, analiza orzeczeń i sprawdzanie sądów I instancji.
- `reports.py` — zapis CSV i podsumowań.
- `cli.py` — argumenty i przebieg programu.
- `../eksploracja_sa_karne.py` — punkt wejścia uruchamiany z terminala.

Informacje o parserze formularzy UK 2 i testach całego projektu znajdują się
w [głównym README](../README.md).
