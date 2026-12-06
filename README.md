# Narzędzia do analizy orzeczeń SAOS

Projekt zawiera dwa niezależne narzędzia do pracy z publicznymi orzeczeniami
SAOS:

1. analizator orzeczeń karnych sądów apelacyjnych o sygnaturach `AKa`,
2. parser formularzy uzasadnienia UK 2, który zamienia HTML lub odpowiedź
   JSON z SAOS na JSON z wyodrębnionymi sekcjami formularza.

## Wymagania i instalacja

- Python 3.10 lub nowszy
- Dostęp do Internetu jest potrzebny analizatorowi SAOS; parser UK 2 może
  działać lokalnie na zapisanym HTML/JSON.

Z katalogu projektu zainstaluj wymagane pakiety:

```powershell
python -m pip install -r requirements.txt
```

Opcjonalnie do parsera można doinstalować `lxml`, który bywa szybszy:

```powershell
python -m pip install lxml
```

## Analizator apelacji karnych

Pokaż dostępne opcje:

```powershell
python .\eksploracja_sa_karne.py --help
```

### Tryb próbki

Domyślnie losuje do 100 orzeczeń AKa, maksymalnie 5 z jednej strony wyników:

```powershell
python .\eksploracja_sa_karne.py --mode sample --sample-size 100 --seed 1
```

### Zliczenie repertoriów

Przegląda wszystkie strony wyników, zlicza AKa i pozostałe repertoria, ale nie
pobiera szczegółów każdego orzeczenia:

```powershell
python .\eksploracja_sa_karne.py --mode count
```

Ograniczony skan do testów:

```powershell
python .\eksploracja_sa_karne.py --mode count --max-pages 2
```

### Pobranie wszystkich AKa

Pełny przebieg może być długi. Można pominąć dodatkowe wyszukiwanie wyroku
sądu I instancji, aby ograniczyć liczbę zapytań:

```powershell
python .\eksploracja_sa_karne.py --mode all --skip-lower-court-check
```

Przykłady filtrowania po roku i sądzie apelacyjnym:

```powershell
python .\eksploracja_sa_karne.py --mode all --year 2024 --skip-lower-court-check
python .\eksploracja_sa_karne.py --mode all --year 2023 --year 2024 --court Warszawa
```

Domyślnie do 4 zapytań API działa równolegle. Możesz zmienić limit, np.
`--workers 2`, jeśli API ogranicza liczbę zapytań.

Żeby zapisać osobny JSON po parserze UK 2 dla każdego pobranego orzeczenia:

```powershell
python .\eksploracja_sa_karne.py --mode all --year 2024 --skip-lower-court-check --uk2-output-dir .\results\uk2
```

Pliki trafiają do `results\uk2\` i są nazywane identyfikatorem SAOS. Jeśli
orzeczenie nie zawiera formularza UK 2, jego JSON będzie zawierał pole `blad`.

Jeśli szczegóły orzeczeń są już w cache, sparsuj je bez ponownego pobierania:

```powershell
python .\eksploracja_sa_karne.py --mode parse-cache --uk2-output-dir .\results\uk2
```

Możesz zawęzić przetwarzanie cache, np. `--year 2024 --court Warszawa`.

Jeżeli chcesz sparsować tylko orzeczenia z konkretnego raportu CSV, użyj go
jako listy identyfikatorów. Pełne teksty nadal są brane z cache:

```powershell
python .\eksploracja_sa_karne.py --mode parse-results --results-file .\results\sa_aka_all_seed1.csv
```

Po sparsowaniu JSON-ów formularza UK 2 możesz zebrać ich przegląd w jednej
tabeli i krótkim raporcie tekstowym:

```powershell
python .\eksploracja_sa_karne.py --mode explore-uk2
```

Domyślnie wczytywane są pliki z `results\uk2\`, a wyniki trafiają do
`results\uk2_exploration.csv` i `results\uk2_exploration_summary.txt`.
Opcje `--uk2-output-dir` i `--output-dir` pozwalają wskazać inne katalogi.
Eksploracja obejmuje wyłącznie pliki, które zawierają poprawny formularz
`formularz_uk2`; pliki bez formularza i niepoprawne JSON-y nie trafiają do CSV.
Jeśli istnieje [results/all_files](/Users/anton/Desktop/python różne/PDS/results/all_files),
a nie ma `results/uk2`, domyślna komenda używa tego katalogu automatycznie.

Jeśli chcesz rozdzielić wyłącznie pliki z znalezionym formularzem UK 2 według
lat, domyślnie kopiując, bez usuwania plików źródłowych:

```powershell
python .\eksploracja_sa_karne.py --mode organize-uk2
```

Pliki trafiają do `results\uk2_by_year\<rok>\`. Dla świadomego przeniesienia
(usuwa pliki z katalogu źródłowego) dodaj `--move-uk2`:

```powershell
python .\eksploracja_sa_karne.py --mode organize-uk2 --move-uk2
```

Aby wyszukać sądowe wyroki I instancji z formularzy UK 2 w API SAOS:

```powershell
python .\eksploracja_sa_karne.py --mode match-lower-court --workers 4
```

Domyślnie sygnatury są odfiltrowane do unikatowych przypadków. Wyniki trafiają
do `results\uk2_lower_court_saos.csv` i
`results\uk2_lower_court_saos_summary.txt`. Zapytania korzystają z cache API.
Nie znalezionych w SAOS wyroków nie może automatycznie zastąpić Portal
Orzeczeń, jeśli nie udostępnia publicznego API.

Pozostałe opcje sterujące obejmują `--page-size`, `--max-per-page`, `--pause`,
`--retries`, `--workers`, `--year`, `--court`, `--cache-dir` i `--output-dir`.
Opisy i wartości domyślne są
dostępne przez `--help`. Szczegółowa instrukcja:
[saos_karne/README.md](saos_karne/README.md).

Odpowiedzi API są buforowane w `cache\`, a raporty domyślnie trafiają do
`results\`. Pliki wynikowe zawierają dane odczytane z publicznych orzeczeń;
nie są częścią repozytorium.

## Parser formularza UK 2

Parser przyjmuje plik HTML albo JSON SAOS, w tym pojedyncze orzeczenie, listę
orzeczeń lub odpowiedź wyszukiwania z kluczem `items`.

Przetworzenie orzeczenia z API:

```powershell
python .\uk2_parser.py .\judgment.json --output .\parsed.json
```

Przetworzenie surowego HTML:

```powershell
python .\uk2_parser.py .\judgment.html --output .\parsed.json
```

Parser może również czytać standardowe wejście:

```powershell
Get-Content -Raw .\judgment.json | python .\uk2_parser.py -
```

Wyniki są zapisywane jako JSON UTF-8. Pola wynikowe zachowują polskie nazwy
sekcji i terminologię formularza. Parser uwzględnia pozycje kolumn w tabelach
z `rowspan` i `colspan`; testy regresyjne tego zachowania znajdują się w
`tests\`. Pola zawierające wyłącznie ciąg kresek, używany w formularzu jako
placeholder, są zapisywane jako puste; myślniki w normalnym tekście pozostają
bez zmian.

## Testy

Testy uruchom z katalogu projektu:

```powershell
python -m unittest discover -s tests -v
```

Testy parsera korzystają z lokalnych, syntetycznych tabel i nie wymagają
połączenia z API SAOS.

## Układ projektu

Szczegółowy opis modułów, przepływu danych i regexów znajduje się w
[przewodniku po kodzie](./DOKUMENTACJA_KODU.md).

```text
PDS/
├── eksploracja_sa_karne.py       # punkt wejścia analizatora SAOS
├── saos_karne/                   # klient API, analiza, parser tekstu i raporty
├── uk2_parser.py                 # parser formularzy UK 2
├── tests/                        # testy
├── requirements.txt              # wymagane biblioteki
├── knowledge/                    # lokalne materiały wiedzy, ignorowane przez Git
└── README.md
```

Folder `knowledge\` jest celowo wyłączony z repozytorium. Materiały w nim
pozostają lokalne; można to zmienić w `.gitignore`, jeśli w przyszłości mają
być wersjonowane lub udostępniane.
