# Obraz CPU dla Linux amd64

Obraz działa na CPythonie 3.12.16. Zawiera biblioteki i dane tokenizatora. Compose montuje kod z lokalnego katalogu `scripts`. Do obsługi zapytań potrzebujesz własnych modeli, bazy i konfiguracji opisanych w [instrukcji](CONFIGURATION.md).

## Budowanie

Użyj Dockera z BuildKit, systemu Linux amd64 i czystej kopii repozytorium. Pierwsze budowanie pobiera obrazy bazowe, pakiety systemowe, pliki Pythona oraz dane `punkt_tab`. Budowanie nie wymaga konfiguracji API.

```bash
docker build --platform linux/amd64 -t lemko-api:cpu-test .
```

Źródła do sprawdzenia przy zmianie wersji

- `Dockerfile` wskazuje skróty obrazów Pythona, osobno dla kompilatora i dla serwera.
- `requirements-prod.txt` określa bezpośrednie zależności API.
- `runtime/linux-amd64.json` zawiera wersje, publiczne adresy i sumy SHA-256 wszystkich 176 pakietów Pythona z narzędziami instalacyjnymi włącznie.
- `runtime/build.py` sprawdza zgodność list i sumy pobranych plików. Weryfikuje też archiwum danych tokenizatora.

Oddzielny etap buduje `antlr4-python3-runtime`, `docopt`, `fasttext` i `wget` ze źródeł, bez sieci. fastText jest kompilowany dla standardowego x86-64. Skrypt wylicza sumy czterech lokalnych pakietów i zachowuje oryginalne sumy pozostałych. W końcowym etapie pip instaluje pliki wyłącznie z lokalnego zbioru i sprawdza zależności.

Pakiety systemowe pochodzą z aktywnych repozytoriów Debiana. Dwa obrazy zbudowane w różnych terminach mogą się różnić. Zachowaj dokładny obraz wdrożenia wraz z kodem, wersją konfiguracji i kopiami danych.

## Próba bez dostępu do sieci

Poniższe polecenia sprawdzają komplet wersji, importy, ładowanie aplikacji, odpowiedzi testowe, tokenizację, przeliczanie próbek i współpracę bibliotek numerycznych z fastText. Używają plików z bieżącego zatwierdzonego wydania. Własne niezapisane zmiany nie wchodzą do `git archive`, więc buduj i testuj ten sam stan drzewa.

```bash
docker run --rm --network none lemko-api:cpu-test python -m pip check
git archive --format=tar HEAD scripts tests requirements-prod.txt runtime |
  docker run --rm -i --network none --read-only --user 1600:1600 \
    --tmpfs /tmp:rw,mode=1777,nosuid,nodev,size=880m \
    --tmpfs /app:rw,mode=1777,nosuid,nodev,size=128m \
    -e HOME=/tmp -e NUMBA_CACHE_DIR=/tmp/numba -e MPLCONFIGDIR=/tmp/chart \
    -e XDG_CACHE_HOME=/tmp/cache -e OPENBLAS_NUM_THREADS=1 -e OMP_NUM_THREADS=1 \
    -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
    lemko-api:cpu-test sh -ec '
      tar --no-same-owner -xf - -C /app
      cd /app
      python -IB runtime/build.py check
      python -B -m unittest discover -s tests -v'
```

Test HTTP podstawia silnik rozpoznawania mowy. Przed przełączeniem wykonaj też osobną próbę na używanych modelach i kopii bazy. Sprawdź słownik w trzech językach, kierunki tłumaczenia, rozpoznanie krótkiego nagrania, głosy syntezy i odczyt gotowych zadań. Nie nadpisuj danych ani kolejki obsługującej użytkowników.

## Aktualizacja

1. Dobierz zgodne wydania. Przy zmianach bibliotek modeli sprawdź razem rozpoznawanie, syntezę i predykcję fastText na jednym przykładzie i na liście przykładów.
2. Uaktualnij wersje i adresy artefaktów w obu listach. Porównaj ich sumy z metadanymi wydawców. Dla źródeł sprawdź też flagi kompilacji i listę narzędzi w `runtime/build.py`.
3. Zbuduj czysty obraz. Sprawdź `pip check`, zestaw testów i działanie modeli. Wyniki porównaj z poprzednim wydaniem. Stare pomiary zależności są opisane w [historycznej notatce](DEPENDENCY_AUDIT.md).
4. Przed wymianą aktywnego obrazu zachowaj działające wydanie i sprawdź, czy dotychczasowe zadania zakończyły się i można odebrać wyniki. W razie rozbieżności pozostaw poprzednią wersję.
