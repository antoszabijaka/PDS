# Narzędzia do analizy orzeczeń SAOS

Projekt zawiera dwa niezależne narzędzia do pracy z publicznie dostępnymi
orzeczeniami zgromadzonymi w SAOS:

1. skrypt do wyszukiwania i analizy orzeczeń karnych sądów apelacyjnych o
   sygnaturach `AKa`,
2. parser formularza uzasadnienia UK 2, który odczytuje dane z pliku HTML lub
   odpowiedzi JSON z SAOS i zapisuje je w uporządkowanym pliku JSON.

## Wymagania i instalacja

- Python 3.10 lub nowszy
- Dostęp do Internetu jest potrzebny podczas pobierania danych z SAOS. Parser
  UK 2 działa lokalnie na zapisanych plikach HTML lub JSON.

W katalogu projektu uruchom polecenie instalujące wymagane pakiety:

```powershell
python -m pip install -r requirements.txt
```

Opcjonalnie do parsera można doinstalować `lxml`, który bywa szybszy:

```powershell
python -m pip install lxml
```

## Wyszukiwanie i analiza apelacji karnych

Aby wyświetlić dostępne opcje, uruchom:

```powershell
python .\eksploracja_sa_karne.py --help
```

### Tryb próbki

Domyślnie skrypt wybiera losowo do 100 orzeczeń AKa, nie więcej niż 5 z jednej
strony wyników:

```powershell
python .\eksploracja_sa_karne.py --mode sample --sample-size 100 --seed 1
```

### Zliczanie sygnatur

Skrypt przegląda wszystkie strony wyników i zlicza sygnatury AKa oraz innych
repertoriów. Nie pobiera przy tym szczegółów poszczególnych orzeczeń:

```powershell
python .\eksploracja_sa_karne.py --mode count
```

Aby przetestować działanie na dwóch stronach:

```powershell
python .\eksploracja_sa_karne.py --mode count --max-pages 2
```

### Pobranie wszystkich AKa

Pełne pobranie może potrwać. Aby ograniczyć liczbę zapytań, można pominąć
dodatkowe wyszukiwanie wyroku sądu I instancji:

```powershell
python .\eksploracja_sa_karne.py --mode all --skip-lower-court-check
```

Przykłady filtrowania po roku i sądzie apelacyjnym:

```powershell
python .\eksploracja_sa_karne.py --mode all --year 2024 --skip-lower-court-check
python .\eksploracja_sa_karne.py --mode all --year 2023 --year 2024 --court Warszawa
```

Domyślnie skrypt wysyła równolegle do 4 zapytań. Jeśli API ogranicza liczbę
żądań, zmniejsz ten limit, np. ustawiając `--workers 2`.

Aby zapisać osobny plik JSON z wynikiem parsowania formularza UK 2 dla każdego
pobranego orzeczenia, użyj:

```powershell
python .\eksploracja_sa_karne.py --mode all --year 2024 --skip-lower-court-check --uk2-output-dir .\results\uk2
```

Pliki trafiają do `results\uk2\` i są nazywane identyfikatorem SAOS. Jeśli
orzeczenie nie zawiera formularza UK 2, jego plik JSON będzie zawierał pole
`blad`.

Jeśli szczegóły orzeczeń są już zapisane w pamięci podręcznej (`cache`),
można ponownie przetworzyć je bez zapytań do API:

```powershell
python .\eksploracja_sa_karne.py --mode parse-cache --uk2-output-dir .\results\uk2
```

Możesz zawęzić przetwarzanie cache, np. `--year 2024 --court Warszawa`.

Aby przetworzyć tylko orzeczenia wymienione w raporcie CSV, wskaż ten plik.
Identyfikatory z raportu służą do odczytania pełnych danych z pamięci podręcznej:

```powershell
python .\eksploracja_sa_karne.py --mode parse-results --results-file .\results\sa_aka_all_seed1.csv
```

Po przetworzeniu plików formularza UK 2 można zebrać ich dane w tabeli CSV i
podsumowaniu tekstowym:

```powershell
python .\eksploracja_sa_karne.py --mode explore-uk2
```

Domyślnie skrypt wczytuje pliki z `results\uk2\`, a wyniki zapisuje w
`results\uk2_exploration.csv` i `results\uk2_exploration_summary.txt`.
Opcje `--uk2-output-dir` i `--output-dir` pozwalają wskazać inne katalogi.
Raport obejmuje wyłącznie pliki z niepustym formularzem `formularz_uk2`.
Pliki bez formularza lub z niepoprawnym JSON-em są pomijane, a ich liczbę
podaje podsumowanie. Jeśli nie ma katalogu `results\uk2`, ale istnieje
`results\all_files`, skrypt użyje tego drugiego katalogu.

Aby skopiować pliki zawierające formularz UK 2 do podkatalogów nazwanych
rokiem orzeczenia, uruchom:

```powershell
python .\eksploracja_sa_karne.py --mode organize-uk2
```

Domyślnie pliki są kopiowane do `results\uk2_by_year\<rok>\`; oryginały
pozostają na miejscu. Aby zamiast tego przenieść pliki i usunąć je z katalogu
źródłowego, dodaj `--move-uk2`:

```powershell
python .\eksploracja_sa_karne.py --mode organize-uk2 --move-uk2
```

Aby wyszukać w SAOS wyroki sądów I instancji wskazane w formularzach UK 2:

```powershell
python .\eksploracja_sa_karne.py --mode match-lower-court --workers 4
```

Skrypt wyszukuje unikatowe sygnatury; korzysta z danych formularzy UK 2, a gdy
brakuje w nich sygnatury lub sądu, może uzupełnić je raportem
`sa_aka_all_seed1.csv`. Wyniki zapisuje w
`results\uk2_lower_court_saos.csv` i
`results\uk2_lower_court_saos_summary.txt`. Odpowiedzi API są zapisywane w
`cache\`, więc kolejne uruchomienie może skorzystać z pamięci podręcznej.

Wynik „znaleziono pod innym sądem” oznacza, że SAOS zwrócił tę samą sygnaturę
przy innym sądzie. Nie potwierdza to, że chodzi o to samo orzeczenie. Brak
wyniku w SAOS również nie przesądza, czy orzeczenie jest dostępne w Portalu
Orzeczeń.

Pozostałe opcje to m.in. `--page-size`, `--max-per-page`, `--pause`,
`--retries`, `--workers`, `--year`, `--court`, `--cache-dir` i `--output-dir`.
Pełną listę argumentów i ich wartości domyślne wyświetla polecenie `--help`.
Szczegóły opisano w [instrukcji skryptu SAOS](saos_karne/README.md).

Odpowiedzi API są przechowywane w `cache\`, a raporty domyślnie trafiają do
`results\`. Pliki z pobranymi danymi i raportami nie są częścią repozytorium.

## Parser formularza UK 2

Parser przyjmuje plik HTML albo JSON z SAOS. Może to być pojedyncze orzeczenie,
lista orzeczeń lub odpowiedź wyszukiwania zawierająca klucz `items`.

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

Wynik jest zapisywany jako plik JSON w kodowaniu UTF-8. Nazwy pól odpowiadają
polskiej terminologii formularza. Parser uwzględnia położenie komórek w
tabelach z atrybutami `rowspan` i `colspan`; sprawdzają to testy w katalogu
`tests\`. Pola zawierające wyłącznie ciąg kresek używany jako wypełniacz są
zapisywane jako puste. Myślniki w zwykłym tekście pozostają bez zmian.

## Testy

Testy uruchom z katalogu projektu:

```powershell
python -m unittest discover -s tests -v
```

Testy parsera korzystają z przykładowych tabel zapisanych w testach i nie
wymagają połączenia z API SAOS.

## Układ projektu

Szczegółowy opis modułów, przepływu danych i wyrażeń regularnych znajduje się
w [przewodniku po kodzie](./DOKUMENTACJA_KODU.md).

```text
PDS/
├── eksploracja_sa_karne.py       # punkt wejścia skryptu do pracy z SAOS
├── saos_karne/                   # klient API, analiza, parser tekstu i raporty
├── uk2_parser.py                 # parser formularzy UK 2
├── notebooks/                    # notatniki Jupyter do przeglądania danych
├── tests/                        # testy
├── requirements.txt              # wymagane biblioteki
├── knowledge/                    # lokalne materiały wiedzy, ignorowane przez Git
└── README.md
```

Folder `knowledge\` jest celowo wyłączony z repozytorium. Materiały w nim
pozostają lokalne; można to zmienić w `.gitignore`, jeśli w przyszłości mają
być wersjonowane lub udostępniane.
