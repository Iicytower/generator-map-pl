# Generator map turystycznych (Polska)

Program przygotowuje gotowe do druku mapy turystyczne wybranego fragmentu Polski. Wystarczy podać nazwę obszaru i współrzędne dwóch rogów prostokąta, wybrać formaty kartek i warstwy. Resztę program robi sam: pobiera dane, dobiera skalę i zapisuje mapy w plikach PDF.

Program działa na Windowsie i Linuksie i ma trzy wersje:

- **z oknem** – `mapa-gui.bat` (Windows) albo `mapa-gui.sh` (Linux),
- **w terminalu z pytaniami** – `mapa.bat` albo `mapa.sh` bez argumentów,
- **bez pytań** – `mapa.bat` albo `mapa.sh` z plikiem zadania lub z argumentami, np. do automatyzacji.

Na mapach mogą się znaleźć:

- podkład do wyboru: mapa topograficzna GUGiK (dobrana do skali albo 1:10 000), ortofotomapa, BDOT10k, OpenTopoMap, CyclOSM albo bez podkładu – każdy wybrany to osobny komplet PDF (patrz *Podkłady*),
- szlaki turystyczne (piesze, rowerowe, konne, narciarskie) i ścieżki dydaktyczne,
- obszary programu „Zanocuj w lesie” i baza noclegowa Lasów Państwowych,
- rzeki, strumienie, rowy, jeziora i stawy,
- źródła i punkty z wodą pitną,
- parki narodowe, parki krajobrazowe, rezerwaty, Natura 2000 i obszary chronionego krajobrazu,
- miejsca biwakowe, punkty widokowe, stacje kolejowe, sklepy,
- drogi publiczne z numerami dróg, drogi leśne i ścieżki, nazwy ulic (drobnym pismem, opcjonalnie),
- poziomice (co 5, 10 albo 20 m zależnie od skali), lasy i pola (półprzezroczyste wypełnienie), obrysy bagien i piasków oraz budynki,
- panujący gatunek drzew w lasach państwowych (sosna, dąb, buk…), jako półprzezroczysty kolor,
- siatka kilometrowa, siatka kartograficzna (południki i równoleżniki) i cieniowanie rzeźby terenu,
- legenda ze skalą – nałożona na mapę albo na osobnej kartce A4 w tym samym pliku PDF,
- wydruki czarno-białe (cała mapa w skali szarości).

Przy każdej warstwie i każdym podkładzie program pokazuje zasięg danych: **[Polska]** – źródło obejmuje tylko Polskę (GUGiK, GDOŚ, Lasy Państwowe), **[świat]** – źródło ogólnoświatowe (OpenStreetMap, modele terenu, OpenTopoMap, CyclOSM). Mapy są zawsze rysowane w układzie PL-1992, więc daleko poza Polską będą coraz bardziej zniekształcone.

## Wymagania

1. **Zainstalowany QGIS w wersji 3.x** (zalecany 3.44 LTR). Program korzysta z QGIS-a do rysowania map, ale okno QGIS nie musi być otwarte. QGIS 4 nie jest jeszcze obsługiwany.
   - **Windows:** pobierz instalator *Long Term Release* ze strony [qgis.org/download](https://qgis.org/download/) i zainstaluj z domyślnymi ustawieniami. Program sam znajdzie QGIS-a w `C:\Program Files\QGIS 3.…` albo w `C:\OSGeo4W`.
   - **Linux (Flatpak):** otwórz Terminal i wpisz:

     ```
     flatpak install flathub org.qgis.qgis//lts
     ```

   - **Linux (pakiety dystrybucji):** zainstaluj QGIS 3.x razem z modułem Pythona, np. w Debianie i Ubuntu pakiety `qgis` i `python3-qgis`. Jeśli są dostępne obie instalacje, program użyje tej z pakietów.
2. **Połączenie z internetem.** Dane i podkłady mapowe są pobierane w trakcie pracy.
3. **Wolne miejsce na dysku:** zwykle kilkadziesiąt do kilkuset MB w magazynie danych (patrz *Magazyn pobranych danych*). Przy podkładzie 1:10 000 albo ortofotomapie i dużym obszarze może to być ponad 1 GB. Z warstw najwięcej zajmują budynki (w miastach kilka MB na kwadrat magazynu ok. 11 × 11 km) oraz drogi leśne i ścieżki. Program pokazuje szacowany rozmiar, zanim cokolwiek pobierze.
4. **Czas:** przygotowanie kompletu map trwa od kilku minut do ponad godziny. Zależy to od wielkości obszaru, liczby kartek i wybranej rozdzielczości.

Nie trzeba nic programować.

## Pobranie programu

Gotowe paczki są na stronie [Releases](https://github.com/Iicytower/generator-map-pl/releases/latest):

- **Windows:** [generator-map-pl-windows.zip](https://github.com/Iicytower/generator-map-pl/releases/latest/download/generator-map-pl-windows.zip)
- **Linux:** [generator-map-pl-linux.tar.gz](https://github.com/Iicytower/generator-map-pl/releases/latest/download/generator-map-pl-linux.tar.gz)

Rozpakuj paczkę do dowolnego folderu, na przykład do `Dokumenty`. Powstanie folder `generator-map-pl`. Program nie wymaga instalacji: cały mieści się w tym folderze, więc można go też skopiować na pendrive'a albo na inny komputer z QGIS-em. Wersja paczki jest zapisana w pliku `WERSJA.txt`.

Nowa paczka powstaje automatycznie po każdej zmianie w gałęzi `main`. Przed publikacją GitHub Actions sprawdza, czy program uruchamia się z QGIS 3.44 na Linuksie i na Windowsie.

Na Linuksie z QGIS-em z Flatpaka nie rozpakowuj programu do `/tmp`, bo QGIS z Flatpaka nie widzi tego folderu. Mapy też zapisuj poza `/tmp`.

## Wersja z oknem

- **Windows:** kliknij dwukrotnie `mapa-gui.bat`.
- **Linux:** uruchom `mapa-gui.sh`. Możesz kliknąć go dwukrotnie w menedżerze plików i wybrać „Uruchom”, jeśli menedżer na to pozwala, albo wpisać w Terminalu:

  ```
  cd ~/Dokumenty/generator-map-pl
  ./mapa-gui.sh
  ```

W oknie:

1. **Obszar:** podaj nazwę i dwa przeciwległe rogi prostokąta. Rozwijana lista nazw pokazuje obszary wygenerowane wcześniej w folderze zapisu. Wybranie obszaru z listy wczytuje jego prostokąt i warstwy.
2. **Pojedyncze arkusze i zestawy kartek:** zaznacz formaty arkuszy albo dodaj zestawy do sklejenia (skala i format kartek, potem **Dodaj**). Pod spodem od razu widać dobraną skalę albo liczbę kartek.
3. **Warstwy, podkłady i opcje:** zaznacz warstwy i podkłady (każdy zaznaczony podkład to osobny komplet PDF), wybierz rozdzielczość i legendę (w którym rogu arkusza ma się znaleźć albo czy ma być na osobnej kartce A4).
4. **Magazyn danych:** folder, w którym program trzyma pobrane dane, zajmowane miejsce oraz przyciski **Wyczyść dane tego obszaru…** i **Wyczyść cały magazyn…**.
5. **Podsumowanie** pokazuje zasięg danych, liczbę plików PDF, szacowany czas eksportu oraz to, ile danych trzeba dobrać do magazynu.
6. Kliknij **Generuj mapy…**. Program zapyta, gdzie zapisać mapy, i zacznie pracę. Przebieg widać w panelu po prawej. Przycisk **Przerwij** zatrzymuje pracę.

**Zapisz zadanie…** zapisuje wszystkie ustawienia w pliku JSON, a **Wczytaj zadanie…** je przywraca. Takiego pliku można też użyć w wersji bez pytań.

## Wersja w terminalu z pytaniami

- **Windows:** kliknij dwukrotnie `mapa.bat`.
- **Linux:** w Terminalu przejdź do folderu programu i uruchom `./mapa.sh`.

Odpowiadaj na pytania i każdą odpowiedź zatwierdzaj klawiszem Enter.

- Sam Enter wybiera odpowiedź domyślną, podaną w nawiasie. Przy `[T/n]` oznacza to „tak”, a przy `[t/N]` „nie”.
- Program w każdej chwili możesz przerwać skrótem **Ctrl+C**.

### O co pyta program

- **Folder na wyniki.** Program utworzy w nim podfolder z nazwą obszaru. Domyślnie proponuje folder użyty ostatnio.
- **Nazwa obszaru**, na przykład `Puszcza Kozienicka`. Od niej pochodzi nazwa podfolderu z wynikami.
- **Dwa przeciwległe rogi prostokąta.** Najprościej skopiować je z Google Maps: kliknij prawym przyciskiem myszy na mapie i kliknij współrzędne, które pojawią się na górze menu. Na przykład `51.70, 21.20`. Można też wpisać stopnie, minuty i sekundy, na przykład `51°42'00"N 21°12'00"E`.
- **Pojedyncze arkusze:** formaty A4, A3, A2, A1, A0 w dowolnym połączeniu. Każdy arkusz pokazuje cały obszar, a skalę program dobiera sam.
- **Zestawy do sklejenia:** podajesz skalę (na przykład `1:25 000`) i format kartek A4 lub A3. Program sam wylicza, ile kartek potrzeba. Kartki mają zakładkę 1 cm, oznaczoną kreskami na marginesie.
- **Warstwy:** lista z numerami. Wpisanie numeru włącza albo wyłącza warstwę.
- **Podkłady:** lista z numerami, jak przy warstwach; każdy zaznaczony podkład to osobny komplet map (patrz *Podkłady*). Przy podkładach zapisywanych w magazynie program podaje, ile danych trzeba będzie pobrać.
- **Rozdzielczość: 300 albo 600 dpi.** 600 dpi daje ostrzejszy podkład, ale pliki są 3–4 razy większe, a eksport trwa dłużej.
- **Wydruki czarno-białe:** cała mapa w skali szarości (patrz *Wydruki czarno-białe*).
- **Legenda:** czy ją dodać i gdzie: w rogu arkusza (`lg` – lewy górny, `pg` – prawy górny, `ld` – lewy dolny, `pd` – prawy dolny) albo `kartka` – na osobnej kartce A4 w tym samym pliku PDF.
- **Potwierdzenia:** jeśli obszar był już generowany, czy nadpisać jego projekt QGIS (ręczne zmiany w nim przepadną); jeśli trzeba coś pobrać – ile miejsca na dysku potrzeba (szacunek z zapasem) i ile jest wolnego. Odpowiedź „nie” przerywa pracę. Te same pytania zadaje okno programu po kliknięciu **Generuj mapy…**.

### Legenda

Legenda pokazuje tylko to, co rzeczywiście widać na danym arkuszu, a pod nią jest skala liczbowa i liniowa. Można ją umieścić na dwa sposoby:

- **W rogu mapy** – na półprzezroczystym tle, w wybranym rogu. Na arkuszach A4 jest mniejsza, żeby nie zasłaniać mapy. Zestawy kartek do sklejenia dostają zamiast tego kartkę z legendą całego zestawu jako ostatnią stronę swojego PDF, a na kartkach mapy zostaje sama skala.
- **Na osobnej kartce A4** (`kartka`) – mapa zostaje niezasłonięta, a legenda trafia na kartkę A4 na końcu tego samego pliku PDF. Przy zestawach kartka z legendą jest ostatnią stroną PDF zestawu.

### Wydruki czarno-białe

Podkład, cieniowanie, symbole, etykiety i legenda są w skali szarości – do drukowania na drukarce czarno-białej albo bez zużywania kolorowego tuszu. Pliki dostają dopisek `_cz-b`, więc nie nadpisują kolorowych wydruków tego samego obszaru. Siatka kartograficzna jest wtedy szara i przerywana, żeby odróżniała się od kilometrowej.

Szlaki różnych kolorów mają w szarościach podobne odcienie (np. czerwony i niebieski) – ich kolor najlepiej rozpoznać po nazwie lub oznakowaniu w terenie. Podobnie gatunki drzew i formy ochrony przyrody rozróżnia się gorzej niż w kolorze.

### Siatki

- **Siatka kilometrowa** – linie układu PL-1992 co 0,5–50 km, opisane w kilometrach (szare).
- **Siatka kartograficzna** – południki i równoleżniki co pełne minuty, opisane w stopniach i minutach (niebieskie). Odstęp linii zależy od skali. Obie siatki można włączyć jednocześnie.

### Poziomice

Poziomice program wylicza sam z modelu terenu i zapisuje w magazynie. Cięcie zależy od skali wydruku: do 1:25 000 co 5 m, do 1:50 000 co 10 m, w mniejszych skalach co 20 m. Co piąta poziomica jest pogrubiona i opisana wysokością.

Model terenu pochodzi z Mapzen Terrain Tiles (w Europie to EU-DEM, ok. 25 m). Gdy ta usługa nie odpowiada, program bierze Copernicus DEM 30 m. Oba modele są dużo mniej dokładne niż lidarowy NMT GUGiK, którego usługa jest jednak zbyt wolna do pobierania większych obszarów. Dlatego:

- w górach i na pagórkach poziomice dobrze oddają rzeźbę,
- na płaskich terenach poziomice co 5 m są przybliżone, a wokół niektórych kęp lasu pojawiają się małe pętle (model widzi korony drzew jako wzniesienie). Bardzo małe zamknięte pętle program pomija.

### Drogi i obrysy terenu

- **Drogi publiczne** (OSM): od autostrad po drogi lokalne, w kolorach według klasy, z numerami dróg krajowych i wojewódzkich. Ulice osiedlowe pojawiają się od skali 1:55 000. Przydają się zwłaszcza z ortofotomapą, OpenTopoMap albo bez podkładu – mapa topograficzna GUGiK ma już drogi.
- **Lasy, pola, bagna i piaski** (OSM): lasy z zieloną granicą i jasnozielonym wypełnieniem, pola uprawne z jasnożółtym wypełnieniem, bagna i mokradła z kreskami, piaski, wydmy, plaże oraz piaskownie i żwirownie z kropkami. Wypełnienia są półprzezroczyste, więc podkład pozostaje widoczny. Na wydrukach czarno-białych las jest jasnoszary, a pola zostają białe, żeby oba dało się odróżnić.
- **Budynki** (OSM): ciemnoszare obrysy budynków, widoczne od skali 1:55 000 – w mniejszych skalach byłyby mniejsze niż kropka druku. W miastach to najwięcej danych do pobrania (kilka MB na kwadrat magazynu).

## Wersja bez pytań

Gdy podasz plik zadania albo argumenty, program nie zadaje pytań. Wyjątki: folder na wyniki – jeśli nie ma go w pliku zadania ani w argumencie `--wyniki`, program o niego zapyta – oraz potwierdzenia nadpisania projektu QGIS i miejsca na dysku (patrz *O co pyta program*). Argument `--tak` odpowiada na te potwierdzenia „tak”, np. w skryptach.

Z pliku zadania zapisanego w oknie programu:

```
./mapa.sh --zadanie ~/Mapy/kozienice.json
```

Z argumentami (na Windowsie `mapa.bat` zamiast `./mapa.sh`):

```
./mapa.sh --wyniki ~/Mapy --nazwa "Puszcza Kozienicka" --rog1 "51.70, 21.20" --rog2 "51.50, 21.60" \
  --arkusz A1 --zestaw 1:25000 A3 --warstwy parki_narodowe,rezerwaty,szlaki,wody,drzewostany --legenda pg
```

| Argument | Znaczenie |
|---|---|
| `--zadanie PLIK` | plik zadania JSON; pozostałe argumenty nadpisują jego wartości |
| `--wyniki FOLDER` | folder na wyniki; obszar trafi do jego podfolderu |
| `--nazwa NAZWA` | nazwa obszaru |
| `--rog1 "SZER, DŁ"`, `--rog2 "SZER, DŁ"` | rogi prostokąta; można je pominąć, jeśli obszar był już generowany w tym folderze |
| `--arkusz A3` | pojedynczy arkusz z całym obszarem (A4, A3, A2, A1, A0); można podać kilka razy |
| `--zestaw SKALA [FORMAT]` | zestaw do sklejenia, np. `--zestaw 1:25000 A3`; format A4 albo A3, domyślnie A3; można podać kilka razy |
| `--warstwy KLUCZE` | warstwy oddzielone przecinkami; domyślnie takie jak przy ostatnim generowaniu obszaru albo domyślne |
| `--lista-warstw` | wypisuje klucze warstw i kończy pracę |
| `--podklad KLUCZE` | podkłady wydruków oddzielone przecinkami, np. `--podklad skala,orto`: `skala`, `10k`, `orto`, `bdot`, `otm`, `cyclosm`, `brak` (patrz *Podkłady*); domyślnie `skala` |
| `--dpi 300` albo `--dpi 600` | rozdzielczość wydruków, domyślnie 300 |
| `--czarno-biale` | wydruki czarno-białe: cała mapa w skali szarości, pliki z dopiskiem `_cz-b` |
| `--legenda [POŁOŻENIE]` | legenda ze skalą: w rogu mapy `lg`, `pg`, `ld`, `pd` (domyślnie `lg`) albo `kartka` – na osobnej kartce A4 w tym samym PDF (patrz *Legenda*) |
| `--pobierz-od-nowa` | pobiera dane zasięgu od nowa, zamiast brać je z magazynu |
| `--magazyn FOLDER` | folder magazynu pobranych danych; program go zapamiętuje |
| `--tak` | odpowiada „tak” na pytania o nadpisanie istniejącego projektu QGIS i o miejsce na dysku |
| `--wyczysc-dane [NAZWA]` | usuwa z magazynu dane obszaru o podanej nazwie (z folderu `--wyniki` albo ostatnio używanego); bez nazwy usuwa cały magazyn; przed usunięciem pyta o potwierdzenie |

Przykładowy plik zadania:

```json
{
 "folder": "/home/jan/Mapy",
 "nazwa": "Puszcza Kozienicka",
 "rog1": [51.70, 21.20],
 "rog2": [51.50, 21.60],
 "arkusze": ["A1"],
 "zestawy": [{"skala": "1:25000", "format": "A3"}],
 "warstwy": ["parki_narodowe", "rezerwaty", "szlaki", "wody", "drzewostany", "siatka_geo"],
 "podklady": ["skala", "orto"],
 "dpi": 300,
 "uzyj_pobranych": true,
 "legenda": "pg",
 "czarno_biale": false
}
```

`"podklady"` to lista kluczy jak w `--podklad`. Pliki zadań ze starszej wersji z polem `"podklad"` (`skala`, `10k` albo `oba`) nadal działają. `"legenda"` przyjmuje te same wartości co `--legenda`; `null` albo brak tego pola oznacza mapy bez legendy. `"czarno_biale": true` daje wydruki w skali szarości.

## Podkłady

Każdy zaznaczony podkład daje osobny komplet map we własnym folderze (patrz *Gdzie są gotowe mapy*). Warstwy z danymi, siatki, legenda i cieniowanie są takie same we wszystkich kompletach.

| Klucz | Podkład | Skąd |
|---|---|---|
| `skala` | Mapa topograficzna GUGiK dobrana do skali wydruku – im mniejsza skala, tym mniej szczegółów | online, przy eksporcie |
| `10k` | Mapa topograficzna GUGiK 1:10 000 (wygląd jak przy dużym przybliżeniu), 2,6 m na piksel | magazyn, ok. 0,07 MB/km² |
| `orto` | Ortofotomapa GUGiK (zdjęcia lotnicze), 1,3 m na piksel | magazyn, ok. 0,14 MB/km², w miastach więcej |
| `bdot` | Mapa z bazy obiektów topograficznych BDOT10k (GUGiK), rysowana przez serwer dla skali wydruku | online, przy eksporcie |
| `otm` | OpenTopoMap – styl topograficzny z poziomicami, dane OpenStreetMap | online, przy eksporcie |
| `cyclosm` | CyclOSM – styl rowerowy, dane OpenStreetMap | online, przy eksporcie |
| `brak` | Bez podkładu – tylko wybrane warstwy z danymi i cieniowanie; oszczędza tusz | – |

Ograniczenia:

- **BDOT10k** serwer GUGiK rysuje tylko w skalach do 1:47 000. Arkusze i zestawy w mniejszej skali (np. A4 z dużym obszarem) nie dostają tego wariantu – podsumowanie przed startem pokazuje, które zostaną pominięte.
- **OpenTopoMap i CyclOSM** to darmowe serwery społeczności OpenStreetMap: zasady CyclOSM (takie jak serwerów OpenStreetMap) nie pozwalają pobierać kafli na zapas, a OpenTopoMap działa na małym serwerze. Dlatego nie trafiają do magazynu, a program pobiera tylko kafle potrzebne do wydruku. Kafle są przygotowane do oglądania na ekranie, więc na wydruku program bierze je w niższej rozdzielczości – napisy są czytelne, ale obraz bywa lekko rozmyty. Licencja CC-BY-SA wymaga podania źródła; program dopisuje je na marginesie.
- Podkłady z magazynu (`10k`, `orto`) pobierają się raz dla każdego kwadratu i potem działają bez dodatkowego pobierania. Jeśli pobieranie się nie uda, program pomija ten wariant i przy następnym uruchomieniu dobiera brakujące kwadraty.

## Gdzie są gotowe mapy

Wszystko trafia do podfolderu `<nazwa-obszaru>/` w folderze wybranym przed generowaniem. Domyślnie przy pierwszym uruchomieniu jest to folder `obszary/` wewnątrz folderu programu. Program zapamiętuje ostatnio wybrany folder w pliku `ustawienia.json` w folderze programu.

| Folder lub plik | Zawartość |
|---|---|
| `wydruki/podklad_wg_skali/`, `wydruki/podklad_10k/`, `wydruki/podklad_orto/`, `wydruki/podklad_bdot10k/`, `wydruki/podklad_opentopomap/`, `wydruki/podklad_cyclosm/`, `wydruki/bez_podkladu/` | **Mapy do druku (PDF)**, osobny folder dla każdego wybranego podkładu |
| `<nazwa-obszaru>.qgz` | Projekt do otwarcia w QGIS (Projekt → Otwórz), żeby przeglądać mapę na ekranie; korzysta z danych w magazynie |
| `meta.json` | Prostokąt, warstwy i data danych obszaru – z niego korzysta lista obszarów w oknie |
| `zadanie.json` | Ustawienia ostatniego generowania; można je wczytać przyciskiem **Wczytaj zadanie…** w oknie albo `--zadanie` |

Wcześniejsze wydruki zostają, a nadpisywane są tylko pliki o tej samej nazwie. Obszary wygenerowane starszą wersją programu mają jeszcze foldery `dane/` i `podglad/`. Ich projekt `.qgz` korzysta z `dane/` do czasu ponownego wygenerowania obszaru – potem oba foldery można usunąć.

## Magazyn pobranych danych

Pobrane dane nie trafiają do folderu obszaru, tylko do wspólnego magazynu: na Linuksie `~/.cache/generator-map-pl`, na Windowsie `%LOCALAPPDATA%\generator-map-pl`. Folder można zmienić w oknie (sekcja **Magazyn danych**) albo argumentem `--magazyn`; program zapamiętuje wybór w `ustawienia.json`.

Magazyn to jedna mapa całej Polski podzielona na kwadraty ok. 11 × 11 km. Program pamięta dla każdej warstwy, które kwadraty już pobrał i kiedy, więc przy kolejnym obszarze – sąsiednim albo nachodzącym na wcześniejszy – pobiera tylko brakujące kwadraty. Podkład 1:10 000 i ortofotomapa są zapisywane w kaflach po jednym na kwadrat.

Czyszczenie:

- **Wyczyść dane tego obszaru…** (albo `--wyczysc-dane NAZWA`) usuwa kwadraty pod obszarem i obiekty leżące w całości w nich; obiekty wychodzące poza te kwadraty (np. duże obszary Natura 2000) zostają. Dotyczy to też innych obszarów w tym miejscu – przy następnym generowaniu program pobierze te kwadraty ponownie.
- **Wyczyść cały magazyn…** (albo `--wyczysc-dane` bez nazwy) usuwa wszystkie pobrane dane. Usuwane są tylko pliki utworzone przez program, inne pliki w folderze magazynu zostają.

Wydruki PDF zostają. Projekty `.qgz` otworzą się bez usuniętych danych, dopóki obszar nie zostanie wygenerowany ponownie.

## Drukowanie

Drukuj w **rzeczywistym rozmiarze (100%)** i wyłącz opcję „dopasuj do strony”. Tylko wtedy skala na wydruku się zgadza, a kartki z zestawu pasują do siebie po sklejeniu. Każdy zestaw to jeden wielostronicowy PDF (np. `…_zestaw1_6xA3_1-25000.pdf`): strony to kartki w kolejności rzędami od lewej górnej, a jeśli wybrano legendę – na końcu kartka z legendą.

## Gdy coś nie działa

- **„Nie znaleziono QGIS 3.x”** – zainstaluj QGIS według sekcji *Wymagania*. Na Windowsie QGIS zainstalowany w nietypowym miejscu wskaż zmienną `QGIS_ROOT`, np. w wierszu poleceń: `set QGIS_ROOT=D:\QGIS 3.44.15`, a potem uruchom `mapa.bat` albo `mapa-gui.bat` z tego samego okna.
- **„Permission denied” na Linuksie** (zdarza się przy pobraniu kodu jako ZIP zamiast paczki z Releases) – nadaj plikom prawo wykonania: `chmod +x mapa.sh mapa-gui.sh generator/qgis-python.sh`.
- **Brakuje niektórych warstw na mapie** – któreś ze źródeł danych mogło być chwilowo niedostępne. Program wypisuje to na końcu pracy. Uruchom go ponownie później – dobierze tylko brakujące kwadraty.

## Źródła danych

- Mapa topograficzna, ortofotomapa, BDOT10k, cieniowanie terenu: © GUGiK (geoportal.gov.pl)
- Poziomice: Mapzen Terrain Tiles (EU-DEM – produced using Copernicus data and information funded by the European Union), zapasowo Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA. Instytucje odpowiedzialne za program Copernicus nie ponoszą odpowiedzialności za jakiekolwiek wykorzystanie tych danych.
- Formy ochrony przyrody: © Generalna Dyrekcja Ochrony Środowiska
- Szlaki, „Zanocuj w lesie”, baza noclegowa, gatunki drzew: © Bank Danych o Lasach (Lasy Państwowe). Gatunki drzew są dostępne tylko dla lasów zarządzanych przez Lasy Państwowe; lasy prywatne, gminne i w parkach narodowych zostają bez koloru.
- Szlaki, wody, źródła, drogi, budynki, lasy, pola, bagna i piaski, punkty: © współtwórcy OpenStreetMap (licencja ODbL)

Informacja o źródłach jest wydrukowana na każdej mapie.
