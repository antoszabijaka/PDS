# Wyszukiwanie i analiza apelacji karnych w SAOS

Skrypt pobiera z API SAOS orzeczenia sądów apelacyjnych, wybiera sygnatury
repertorium `AKa` i może wyszukiwać wzmianki o wyrokach sądów I instancji.
Pozostałe repertoria, np. `ACa`, `AKz`, `AKo` i `AKzw`, nie są uznawane za
apelacje karne.

## Wymagania

- Python 3.10 lub nowszy
- Pakiet `requests`
- Dostęp do Internetu i API SAOS

Instalacja brakującej zależności:

```powershell
python -m pip install requests
```

Polecenia uruchamiaj z katalogu projektu, w którym znajduje się
[`eksploracja_sa_karne.py`](../eksploracja_sa_karne.py). Dostępne opcje:

```powershell
python .\eksploracja_sa_karne.py --help
```

## Tryby pracy

### Próbka

Domyślnie skrypt wybiera losowo do 100 orzeczeń AKa, nie więcej niż 5 z jednej
strony wyników. Strony również odwiedza w losowej kolejności.

```powershell
python .\eksploracja_sa_karne.py --mode sample --sample-size 100 --seed 1
```

Opcja `--seed` pozwala powtórzyć losowanie, jeśli zawartość SAOS się nie
zmieniła. `--max-per-page 0` znosi limit liczby orzeczeń z jednej strony;
rozmiar próbki nadal ogranicza `--sample-size`.

### Zliczanie

Przegląda strony wyników i zlicza sygnatury AKa oraz pozostałych repertoriów.
Nie pobiera osobno szczegółów każdego orzeczenia.

```powershell
python .\eksploracja_sa_karne.py --mode count
```

Pełne przeglądanie stron może potrwać. Do sprawdzenia krótkiego przebiegu:

```powershell
python .\eksploracja_sa_karne.py --mode count --max-pages 2
```

W trybach `all` i `count` strony wyników pobierane są równolegle; w trybie
`all` równolegle pobierane są także szczegóły orzeczeń. Domyślny limit to
4 zapytania naraz. Jeśli API zacznie ograniczać ruch, zmniejsz wartość
`--workers`. Odpowiedzi HTTP 429 i błędy serwera są ponawiane z coraz dłuższą
przerwą. Podczas pracy skrypt pokazuje postęp, a po 15 sekundach oczekiwania
informuje, że nadal czeka na odpowiedź API. Opcja `--max-pages` ogranicza
przeglądanie do pierwszych stron wyników, zgodnie z kolejnością paginacji.

### Wszystkie znalezione AKa

```powershell
python .\eksploracja_sa_karne.py --mode all
```

Domyślnie skrypt pobiera szczegóły każdego orzeczenia i sprawdza, czy
rozpoznana sygnatura wyroku I instancji występuje w SAOS. Aby pominąć te
dodatkowe zapytania:

```powershell
python .\eksploracja_sa_karne.py --mode all --skip-lower-court-check
```

Ta opcja nie wyłącza pobrania ani analizy treści orzeczenia apelacyjnego.
Pomija wyłącznie osobne wyszukiwanie wyroku I instancji.

### Filtrowanie po roku i sądzie

Jednorazowe filtrowanie po roku:

```powershell
python .\eksploracja_sa_karne.py --mode all --year 2024 --skip-lower-court-check
```

Wiele lat można przekazać przez powtórzenie opcji:

```powershell
python .\eksploracja_sa_karne.py --mode all --year 2023 --year 2024
```

Nazwa sądu apelacyjnego jest dopasowywana jako fragment tekstu. Opcję można
powtórzyć, aby uwzględnić kilka sądów:

```powershell
python .\eksploracja_sa_karne.py --mode all --court "Sąd Apelacyjny w Warszawie"
python .\eksploracja_sa_karne.py --mode all --court Warszawa --court Kraków
```

Filtry roku i sądu działają łącznie w trybach pobierających wyniki i są
zapisywane w raporcie. Filtr roku jest przekazywany do SAOS, co może ograniczyć
liczbę pobieranych stron. Gdy wybierzesz kilka niekolejnych lat, skrypt
pobierze zakres od najwcześniejszego do najpóźniejszego z nich, a następnie
pozostawi tylko wskazane lata.

Aby dodatkowo zapisać osobny plik JSON z wynikiem parsowania UK 2 dla każdego
pobranego orzeczenia, wskaż katalog:

```powershell
python .\eksploracja_sa_karne.py --mode all --year 2024 --skip-lower-court-check --uk2-output-dir .\results\uk2
```

Nazwa każdego pliku odpowiada identyfikatorowi orzeczenia w SAOS. Jeśli
orzeczenie nie zawiera formularza UK 2, wynik zawiera pole `blad` z informacją
o przyczynie.

Jeśli pełne szczegóły orzeczeń znajdują się już w pamięci podręcznej, można
przetworzyć je ponownie bez wysyłania zapytań do API:

```powershell
python .\eksploracja_sa_karne.py --mode parse-cache --uk2-output-dir .\results\uk2
```

Tryb `parse-cache` wybiera z pamięci podręcznej wyłącznie pełne dane orzeczeń
AKa. Wyniki można ograniczyć opcjami `--year` i `--court`. Jeśli dane zapisano
w innym miejscu, wskaż ten katalog opcją `--cache-dir`.

Aby przetworzyć tylko orzeczenia wskazane w raporcie CSV, użyj:

```powershell
python .\eksploracja_sa_karne.py --mode parse-results --results-file .\results\sa_aka_all_seed1.csv
```

Raport CSV służy wyłącznie do wskazania identyfikatorów. Pełne dane są
odczytywane z pamięci podręcznej, bez zapytań do API. Powtórzone
identyfikatory są przetwarzane tylko raz.

### Zestawienie danych z plików UK 2

Po utworzeniu plików wynikowych parsera można zebrać dane z `results\uk2\`
w jednym raporcie CSV i podsumowaniu:

```powershell
python .\eksploracja_sa_karne.py --mode explore-uk2
```

Wyniki są zapisywane w `results\uk2_exploration.csv` i
`results\uk2_exploration_summary.txt`. Tabela zawiera m.in. metadane
orzeczenia, dane o apelacji i zarzutach oraz wybrane wnioski. Uwzględnia tylko
pliki z niepustym obiektem `formularz_uk2`; pozostałe pliki są pomijane, a ich
liczbę podaje podsumowanie. Skrypt odczytuje pliki bezpośrednio ze wskazanego
katalogu, nie z jego podkatalogów. Jeśli `results\uk2` nie istnieje, ale
istnieje `results\all_files`, skrypt wczyta pliki z tego drugiego katalogu.

### Rozdzielenie JSON-ów UK 2 według lat

Polecenie kopiuje pliki z formularzem UK 2 do podkatalogów nazwanych rokiem
orzeczenia:

```powershell
python .\eksploracja_sa_karne.py --mode organize-uk2
```

Powstaje katalog `results\uk2_by_year\` z podkatalogami lat. Domyślnie pliki
źródłowe pozostają bez zmian.

Jeśli zamiast kopiować chcesz przenieść pliki, użyj jawnie opcji
`--move-uk2`. Pliki zostaną wtedy usunięte z katalogu źródłowego:

```powershell
python .\eksploracja_sa_karne.py --mode organize-uk2 --move-uk2
```

### Dopasowanie wyroków I instancji w SAOS

Skrypt korzysta z pól `wyrok_sadu_pierwszej_instancji` w formularzach UK 2
i wyszukuje sygnatury w API SAOS. Gdy w formularzu brakuje sygnatury lub
nazwy sądu, może uzupełnić te dane na podstawie `results\sa_aka_all_seed1.csv`.
Powtarzające się sygnatury są wyszukiwane tylko raz.

```powershell
python .\eksploracja_sa_karne.py --mode match-lower-court --workers 4
```

Raporty są zapisywane w `results\uk2_lower_court_saos.csv` i
`results\uk2_lower_court_saos_summary.txt`. Wynik rozróżnia zgodność
sygnatury i sądu, znalezienie tej samej sygnatury pod innym sądem oraz brak
wyniku w SAOS. Trafienie pod innym sądem nie potwierdza, że chodzi o to samo
orzeczenie.

## Opcje

| Opcja | Domyślnie | Znaczenie |
|---|---:|---|
| `--mode` | `sample` | `sample`, `count`, `all`, `parse-cache`, `parse-results`, `explore-uk2`, `organize-uk2` albo `match-lower-court` |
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
| `--uk2-output-dir` | zależnie od trybu | Katalog źródłowy lub wynikowy plików JSON UK 2 |
| `--cache-dir` | `cache` obok punktu wejścia | Katalog odpowiedzi API |
| `--output-dir` | `results` obok punktu wejścia | Katalog plików wynikowych |
| `--results-file` | wymagany dla `parse-results` | CSV z kolumną `id`, wybierający orzeczenia do parsowania |
| `--move-uk2` | wyłączona | Przenosi pliki do podkatalogów lat zamiast je kopiować; tylko dla `organize-uk2` |

Przykład zmiany przerwy między zapytaniami i katalogu wynikowego:

```powershell
python .\eksploracja_sa_karne.py --mode sample --sample-size 200 --seed 15 --pause 0.6 --output-dir .\results_test
```

## Wyniki i pamięć podręczna

Domyślne katalogi znajdują się w katalogu projektu, obok skryptu:

- `cache\` — odpowiedzi API zapisane jako pliki JSON. Kolejne zapytania z tymi
  samymi parametrami korzystają z zapisanych odpowiedzi.
- `results\` — raporty i dane.

Tryby `sample` i `all` zapisują plik CSV oraz podsumowanie tekstowe.
Przykładowe nazwy plików:

- `sa_aka_sample_seed1.csv`
- `sa_aka_all_seed1.csv`
- `summary_sample_seed1.txt`

Tryb `count` zapisuje `sa_aka_count.txt`. Jeśli faktycznie zeskanowano
tylko część stron, pliki wynikowe otrzymują sufiks `_partial`.

Raport CSV zawiera m.in. sygnaturę i sąd apelacyjny, rodzaj i datę orzeczenia,
długość tekstu oraz — jeśli udało się je odczytać — sygnaturę, sąd i datę
orzeczenia I instancji. Kolumna `lower_court_status` opisuje wynik
wyszukiwania, a `excerpt` zawiera fragment tekstu źródłowego.

## Jak działa ekstrakcja

Skrypt szuka w tekście wzmianki o wyroku sądu okręgowego lub rejonowego
i rozpoznawalnej sygnatury. Robi to na podstawie wzorców tekstowych, dlatego
niestandardowe sformułowania, brak tekstu lub anonimizacja mogą uniemożliwić
odczyt danych. Wartości w kolumnie `lower_court_status` informują, co udało
się odczytać lub znaleźć w SAOS; nie oceniają poprawności ani związku
orzeczeń.

## Układ kodu

- `api.py` — komunikacja z API, ponawianie nieudanych zapytań i pamięć podręczna.
- `text.py` — czyszczenie tekstu oraz rozpoznawanie repertoriów, sygnatur i sądów.
- `analysis.py` — skanowanie stron, analiza orzeczeń i sprawdzanie sądów I instancji.
- `reports.py` — zapisywanie raportów CSV i podsumowań tekstowych.
- `cli.py` — argumenty i przebieg programu.
- `../eksploracja_sa_karne.py` — punkt wejścia uruchamiany z terminala.

Informacje o parserze UK 2 i testach projektu znajdują się
w [głównym README](../README.md).
