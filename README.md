# UWAGA! projekt vibekodowany z Claude Code

# Generator map turystycznych (Polska)

Program przygotowuje gotowe do druku mapy turystyczne wybranego fragmentu Polski. Wystarczy podać nazwę obszaru i współrzędne dwóch rogów prostokąta, wybrać formaty kartek i warstwy. Resztę program robi sam: pobiera dane, dobiera skalę i zapisuje mapy w plikach PDF. Mapę całego obszaru można też zapisać jako obraz PNG albo GeoTIFF w wybranej skali (patrz *Obrazy*).

Program działa na Windowsie i Linuksie i ma trzy wersje:

- **z oknem** – `mapa-gui.bat` (Windows) albo `mapa-gui.sh` (Linux),
- **w terminalu z pytaniami** – `mapa.bat` albo `mapa.sh` bez argumentów,
- **bez pytań** – `mapa.bat` albo `mapa.sh` z plikiem zadania lub z argumentami, np. do automatyzacji.

Na mapach mogą się znaleźć:

- podkład do wyboru: mapa topograficzna GUGiK (dobrana do skali albo 1:10 000), ortofotomapa, BDOT10k, OpenTopoMap, CyclOSM albo bez podkładu – każdy wybrany to osobny komplet PDF (patrz *Podkłady*),
- szlaki turystyczne (piesze, rowerowe, konne, narciarskie) i ścieżki dydaktyczne,
- obszary programu „Zanocuj w lesie” i baza noclegowa Lasów Państwowych,
- rzeki, kanały, strumienie, rowy, jeziora i stawy – każdą z tych części można wyłączyć osobno,
- źródła i punkty z wodą pitną,
- parki narodowe, parki krajobrazowe, rezerwaty, Natura 2000, obszary chronionego krajobrazu i pomniki przyrody,
- miejsca biwakowe, schroniska górskie, punkty widokowe, stacje kolejowe, sklepy,
- drogi publiczne z numerami dróg, linie kolejowe, drogi leśne i ścieżki, nazwy ulic (drobnym pismem, opcjonalnie),
- nazwy miejscowości, tereny zabudowane, nazwy terenowe (uroczyska, doliny, grzbiety) i granice państw, województw i gmin,
- kościoły, kapliczki i krzyże, cmentarze, zamki, ruiny i grodziska, linie energetyczne, maszty i wiatraki,
- mosty, wały przeciwpowodziowe, groble, zapory i jazy,
- szczyty i przełęcze z nazwami i wysokościami, skały, urwiska, piargi i jaskinie,
- poziomice (co 5, 10 albo 20 m zależnie od skali), lasy, pola, łąki i sady (półprzezroczyste wypełnienie), obrysy bagien i piasków oraz budynki,
- panujący gatunek drzew w lasach państwowych (sosna, dąb, buk…), jako półprzezroczysty kolor,
- siatka kilometrowa, siatka kartograficzna (południki i równoleżniki) i cieniowanie rzeźby terenu,
- legenda ze skalą – nałożona na mapę albo na osobnej kartce A4 w tym samym pliku PDF,
- wydruki czarno-białe (cała mapa w skali szarości).

Przy każdej warstwie i każdym podkładzie program pokazuje zasięg danych: **[Polska]** – źródło obejmuje tylko Polskę (GUGiK, GDOŚ, Lasy Państwowe), **[świat]** – źródło ogólnoświatowe (OpenStreetMap, modele terenu, OpenTopoMap, CyclOSM). Mapy są zawsze rysowane w układzie PL-1992, więc daleko poza Polską będą coraz bardziej zniekształcone.

## Wymagania

1. **Zainstalowany QGIS w wersji 3.x** (zalecany 3.44 LTR). Program korzysta z QGIS-a do rysowania map, ale okno QGIS nie musi być otwarte. QGIS 4 nie jest jeszcze obsługiwany. Instalator programu sprawdza, czy QGIS jest, i za zgodą użytkownika może go pobrać i zainstalować (patrz *Instalacja*). Ręcznie:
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

## Instalacja

Wszystko jest na stronie [Releases](https://github.com/Iicytower/generator-map-pl/releases/latest). Każdy instalator jest w dwóch wariantach: z całym programem w środku albo mały (`-online`), który pobiera najnowszą wersję programu w trakcie instalacji.

| | Z całym programem | Pobierający program |
|---|---|---|
| **Windows** | [generator-map-pl-instalator-windows.exe](https://github.com/Iicytower/generator-map-pl/releases/latest/download/generator-map-pl-instalator-windows.exe) | [generator-map-pl-instalator-windows-online.exe](https://github.com/Iicytower/generator-map-pl/releases/latest/download/generator-map-pl-instalator-windows-online.exe) |
| **Linux** | [generator-map-pl-instalator-linux.run](https://github.com/Iicytower/generator-map-pl/releases/latest/download/generator-map-pl-instalator-linux.run) | [generator-map-pl-instalator-linux-online.run](https://github.com/Iicytower/generator-map-pl/releases/latest/download/generator-map-pl-instalator-linux-online.run) |

Instalator pyta:

- **dla kogo zainstalować program:** tylko dla siebie (bez uprawnień administratora; Windows: `%LOCALAPPDATA%\Programs\generator-map-pl`, Linux: `~/.local/share/generator-map-pl`) albo dla wszystkich użytkowników (wymaga uprawnień administratora; Windows: `C:\Program Files\generator-map-pl`, Linux: `/opt/generator-map-pl`),
- **o QGIS**, jeśli nie znalazł QGIS 3.x: czy pobrać i zainstalować go teraz. Na Windowsie instaluje QGIS 3.44 LTR ze strony qgis.org (ok. 1,5 GB, z uprawnieniami administratora). Na Linuksie do wyboru jest Flatpak z Flathub (zalecany) albo pakiety dystrybucji (apt, dnf, zypper, pacman),
- **czy utworzyć skrót na pulpicie.** Skrót w menu Start (Windows) albo w menu aplikacji (Linux) powstaje zawsze, osobno dla wersji z oknem i w terminalu.

**Windows:** instalator nie jest podpisany cyfrowo, więc Windows może pokazać okno „System Windows ochronił ten komputer”. Kliknij **Więcej informacji**, a potem **Uruchom mimo to**.

**Linux:** uruchom instalator w Terminalu (pytania pokażą się w terminalu):

```
sh ~/Pobrane/generator-map-pl-instalator-linux.run
```

Można go też kliknąć dwukrotnie w menedżerze plików (pytania pokażą się wtedy w oknach), ale plik pobrany przeglądarką nie ma prawa wykonania – najpierw zaznacz we właściwościach pliku „Zezwól na uruchamianie jako program” albo wpisz `chmod +x generator-map-pl-instalator-linux.run`.

Na Linuksie program dostaje też polecenia `generator-map-pl-gui` (wersja z oknem), `generator-map-pl` (w terminalu) i `generator-map-pl-odinstaluj`. Działają bez podawania ścieżki, jeśli folder `~/.local/bin` (instalacja dla siebie) albo `/usr/local/bin` jest w zmiennej `PATH`. Instalator można też uruchomić bez pytań: `--cicho --tryb user` albo `--cicho --tryb system` (bez instalowania QGIS i bez skrótu na pulpicie).

**Odinstalowanie:** Windows – *Ustawienia → Aplikacje* albo skrót *Odinstaluj* w menu Start; Linux – `generator-map-pl-odinstaluj`. Program i magazyn pobranych danych są usuwane zawsze, a o ustawienia i profile deinstalator pyta. Wygenerowane mapy zostają.

### Wersja bez instalacji

Te same pliki są w paczkach do rozpakowania: [generator-map-pl-windows.zip](https://github.com/Iicytower/generator-map-pl/releases/latest/download/generator-map-pl-windows.zip) i [generator-map-pl-linux.tar.gz](https://github.com/Iicytower/generator-map-pl/releases/latest/download/generator-map-pl-linux.tar.gz). Rozpakuj paczkę do dowolnego folderu, na przykład do folderu domowego (nie do `Dokumenty`, bo tam jest domyślny folder na mapy o tej samej nazwie). Powstanie folder `generator-map-pl`, który można też skopiować na pendrive'a albo na inny komputer z QGIS-em. QGIS trzeba wtedy zainstalować samodzielnie (patrz *Wymagania*). Ta wersja informuje o nowych wersjach programu, ale nie aktualizuje się sama.

Na Linuksie z QGIS-em z Flatpaka nie rozpakowuj programu do `/tmp`, bo QGIS z Flatpaka nie widzi tego folderu. Mapy też zapisuj poza `/tmp`.

### Aktualizacje

Program przy uruchomieniu sprawdza (najwyżej raz dziennie), czy na GitHub Releases jest nowsza wersja:

- **w oknie** pojawia się pasek z numerem nowej wersji oraz przyciskami **Co nowego…** i **Aktualizuj…**. Program pobiera wtedy instalator, zamyka się na czas instalacji i uruchamia ponownie. W sekcji **Program** jest przycisk **Sprawdź aktualizacje** i opcja wyłączenia sprawdzania przy uruchomieniu,
- **w terminalu z pytaniami** program pyta, czy zaktualizować,
- **w wersji bez pytań** program tylko wypisuje informację o nowej wersji i niczego nie zmienia.

`--aktualizuj` sprawdza od razu i instaluje nową wersję, a `--sprawdzaj-aktualizacje nie` (albo `tak`) wyłącza (włącza) sprawdzanie przy uruchomieniu. Program zainstalowany dla wszystkich użytkowników poprosi przy aktualizacji o uprawnienia administratora. Wersja bez instalacji podaje tylko adres strony z nową wersją.

Wersja programu jest w pliku `WERSJA.txt` oraz w sekcji **Program** w oknie. Nowe wydanie powstaje, gdy w repozytorium pojawi się tag wersji (`vX.Y.Z`). Przed publikacją GitHub Actions sprawdza, czy program uruchamia się z QGIS 3.44 na Linuksie i na Windowsie oraz czy instalatory instalują, aktualizują i odinstalowują program.

## Wersja z oknem

Program zainstalowany instalatorem uruchamia się z menu Start (Windows) albo menu aplikacji (Linux). W wersji bez instalacji:

- **Windows:** kliknij dwukrotnie `mapa-gui.bat`.
- **Linux:** uruchom `mapa-gui.sh`. Możesz kliknąć go dwukrotnie w menedżerze plików i wybrać „Uruchom”, jeśli menedżer na to pozwala, albo wpisać w Terminalu:

  ```
  cd ~/generator-map-pl
  ./mapa-gui.sh
  ```

W oknie:

1. **Profil** (opcjonalnie): wybierz zapisany profil i kliknij **Wczytaj** – ustawi wydruki, warstwy, podkłady i opcje (patrz *Profile*). Wybranie potem zapisanego obszaru z listy nazw wczytuje warstwy tego obszaru – obowiązuje to, co wczytano ostatnio.
2. **Obszar:** podaj nazwę i dwa przeciwległe rogi prostokąta. Rozwijana lista nazw pokazuje obszary wygenerowane wcześniej w folderze zapisu. Wybranie obszaru z listy wczytuje jego prostokąt i warstwy.
3. **Pojedyncze arkusze i zestawy kartek:** zaznacz formaty arkuszy albo dodaj zestawy do sklejenia (skala i format kartek, potem **Dodaj**). Pod spodem od razu widać dobraną skalę albo liczbę kartek. **Obrazy:** dodaj skale obrazów (PNG / GeoTIFF) – lista pokazuje wymiary w pikselach i szacowany rozmiar plików (patrz *Obrazy*).
4. **Warstwy, podkłady i opcje:** zaznacz warstwy i podkłady (każdy zaznaczony podkład to osobny komplet PDF), wybierz rozdzielczość i legendę (w którym rogu arkusza ma się znaleźć albo czy ma być na osobnej kartce A4).
5. **Magazyn danych:** folder, w którym program trzyma pobrane dane, zajmowane miejsce oraz przyciski **Wyczyść dane tego obszaru…** i **Wyczyść cały magazyn…**.
6. **Podsumowanie** pokazuje zasięg danych, liczbę plików PDF, szacowany czas eksportu oraz to, ile danych trzeba dobrać do magazynu.
7. Kliknij **Generuj mapy…**. Program zapyta, gdzie zapisać mapy, i zacznie pracę. Przebieg widać w panelu po prawej. Przycisk **Przerwij** zatrzymuje pracę.

**Zapisz jako nowy…**, **Nadpisz**, **Zmień nazwę…** i **Usuń…** w sekcji **Profil** zarządzają profilami (patrz *Profile*).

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
- **Profil:** numer zapisanego profilu albo Enter, aby ustawić wszystko samemu. Wybrany profil ustawia wydruki, warstwy, podkłady, legendę, wydruki czarno-białe i rozdzielczość – o nie program już nie pyta (patrz *Profile*).
- **Pojedyncze arkusze:** formaty A4, A3, A2, A1, A0 w dowolnym połączeniu. Każdy arkusz pokazuje cały obszar, a skalę program dobiera sam.
- **Zestawy do sklejenia:** podajesz skalę (na przykład `1:25 000`) i format kartek A4 lub A3. Program sam wylicza, ile kartek potrzeba. Kartki mają zakładkę 1 cm, oznaczoną kreskami na marginesie.
- **Obrazy:** skale obrazów z całym obszarem, format (`png`, `tif` albo oba), rozdzielczość 150, 300 albo 600 dpi oraz – przy dużych obrazach – czy podzielić je na części (patrz *Obrazy*).
- **Warstwy:** lista z numerami. Wpisanie numeru włącza albo wyłącza warstwę.
- **Podkłady:** lista z numerami, jak przy warstwach; każdy zaznaczony podkład to osobny komplet map (patrz *Podkłady*). Przy podkładach zapisywanych w magazynie program podaje, ile danych trzeba będzie pobrać.
- **Rozdzielczość: 300 albo 600 dpi.** 600 dpi daje ostrzejszy podkład, ale pliki są 3–4 razy większe, a eksport trwa dłużej.
- **Wydruki czarno-białe:** cała mapa w skali szarości (patrz *Wydruki czarno-białe*).
- **Legenda:** czy ją dodać i gdzie: w rogu arkusza (`lg` – lewy górny, `pg` – prawy górny, `ld` – lewy dolny, `pd` – prawy dolny) albo `kartka` – na osobnej kartce A4 w tym samym pliku PDF.
- **Zapisanie profilu** (tylko bez wybranego profilu): czy zapisać wybrane ustawienia jako profil i pod jaką nazwą.
- **Potwierdzenia:** jeśli obszar był już generowany, czy nadpisać jego projekt QGIS (ręczne zmiany w nim przepadną); czy eksportować duży obraz bez dzielenia; jeśli trzeba coś pobrać – ile miejsca na dysku potrzeba (szacunek z zapasem) i ile jest wolnego. Odpowiedź „nie” przerywa pracę. Te same pytania zadaje okno programu po kliknięciu **Generuj mapy…**.

### Legenda

Legenda pokazuje tylko to, co rzeczywiście widać na danym arkuszu, a pod nią jest skala liczbowa i liniowa. Można ją umieścić na dwa sposoby:

- **W rogu mapy** – na półprzezroczystym tle, w wybranym rogu. Na arkuszach A4 jest mniejsza, żeby nie zasłaniać mapy. Zestawy kartek do sklejenia dostają zamiast tego kartkę z legendą całego zestawu jako ostatnią stronę swojego PDF, a na kartkach mapy zostaje sama skala.
- **Na osobnej kartce A4** (`kartka`) – mapa zostaje niezasłonięta, a legenda trafia na kartkę A4 na końcu tego samego pliku PDF. Przy zestawach kartka z legendą jest ostatnią stroną PDF zestawu.

### Obrazy

Oprócz PDF program może zapisać mapę całego obszaru jako obraz w skali podanej przez użytkownika, bez strat jakości:

- **PNG** – otworzy go każdy program do zdjęć; położenie na mapie zapisane obok w plikach `.pgw` i `.png.aux.xml`, więc w QGIS-ie i innych programach GIS trafia we właściwe miejsce.
- **GeoTIFF** (`.tif`) – z położeniem i układem PL-1992 w samym pliku, do QGIS-a i aplikacji z mapami offline (np. OruxMaps, Locus). Kompresja bezstratna.

Można wybrać jeden format albo oba. Rozmiar obrazu wynika ze skali i rozdzielczości: 1 cm mapy w podanej skali to przy 300 dpi ok. 118 pikseli. Obraz pokazuje dokładnie zaznaczony prostokąt, bez marginesów, z tymi samymi warstwami, siatkami i podkładami co wydruki. Skala i opis źródeł danych są na półprzezroczystym tle w dolnej części obrazu. Legenda jak na arkuszach – w wybranym rogu albo (`kartka`) w osobnym pliku `…_legenda.png`.

**Duże obrazy.** Duży obszar w dużej skali daje ogromny obraz, np. 30 × 30 km w 1:10 000 przy 600 dpi to ok. 70 000 × 70 000 pikseli. Przy obrazach ponad 10 000 × 10 000 px podsumowanie i pytanie przed startem pokazują szacowaną pamięć RAM (ok. 0,5 GB + 10 MB na milion pikseli), dostępną pamięć i czas eksportu. Można wtedy zaznaczyć **dzielenie na części** (`--dziel-obrazy`): obraz zostanie zapisany w częściach do 10 000 × 10 000 px (pliki `…_r1k2` – rząd 1, kolumna 2), każda z własnym położeniem, więc w QGIS-ie układają się w całość. Legenda w rogu trafia na część w tym rogu, skala – na prawą dolną część (albo razem z legendą), a opis źródeł – na lewą dolną, więc na łączeniach części nic nie zasłania mapy. Obraz większy niż ok. 536 milionów pikseli jest dzielony zawsze – tyle wynosi limit jednego obrazu w QGIS 3.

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

### Warstwy z częściami

**Wody** i **pokrycie terenu** to warstwy z częściami do osobnego wyboru. Wody to rzeki, kanały, strumienie i potoki, rowy melioracyjne oraz jeziora, stawy i zbiorniki. Części pokrycia są opisane niżej. Zaznaczenie warstwy zaznacza wszystkie jej części, a niepotrzebne można odznaczyć. Pobierana jest zawsze cała warstwa, więc odznaczoną część można później włączyć bez pobierania. W `--warstwy` i w pliku zadania klucz warstwy (`wody`, `pokrycie`) oznacza wszystkie części, a np. `wody_rzeki,wody_zbiorniki` tylko wymienione (klucze części podaje `--lista-warstw`). W wersji terminalowej numer warstwy przełącza wszystkie jej części naraz.

### Drogi i obrysy terenu

- **Drogi publiczne** (OSM): od autostrad po drogi lokalne, w kolorach według klasy, z numerami dróg krajowych i wojewódzkich. Ulice osiedlowe pojawiają się od skali 1:55 000. Przydają się zwłaszcza z ortofotomapą, OpenTopoMap albo bez podkładu – mapa topograficzna GUGiK ma już drogi.
- **Pokrycie terenu** (OSM) – jedna warstwa z częściami do osobnego wyboru: lasy, pola uprawne, łąki i pastwiska, sady i winnice, wrzosowiska, bagna i mokradła, piaski. (patrz *Warstwy z częściami*). Wygląd: lasy z zieloną granicą i jasnozielonym wypełnieniem, pola uprawne z jasnożółtym wypełnieniem, łąki i pastwiska z jasnozielonym, sady i winnice z kółkami, wrzosowiska z fioletowym, bagna i mokradła z kreskami, piaski, wydmy, plaże oraz piaskownie i żwirownie z kropkami. Wypełnienia są półprzezroczyste, więc podkład pozostaje widoczny. Na wydrukach czarno-białych las jest jasnoszary, a pola zostają białe, żeby oba dało się odróżnić.
- **Budynki** (OSM): ciemnoszare obrysy budynków, widoczne od skali 1:55 000 – w mniejszych skalach byłyby mniejsze niż kropka druku. W miastach to najwięcej danych do pobrania (kilka MB na kwadrat magazynu).
- **Mosty, wały i zapory** (OSM): mosty jako obramowanie drogi albo toru (szersze przy drogach powiatowych i ważniejszych), wały przeciwpowodziowe i groble z kreskami po obu stronach, zapory i jazy.
- **Linie kolejowe** (OSM): linie normalnotorowe (czarno-białe), wąskotorowe i zabytkowe (cieńsze), tunele (przerywane). Bocznice i tory stacyjne są widoczne od skali 1:55 000.

### Miejscowości i ukształtowanie terenu

Te warstwy przydają się zwłaszcza **bez podkładu** albo z ortofotomapą. Razem z drogami, koleją, wodami, lasami, budynkami i poziomicami dają pełną mapę topograficzną. Mapa topograficzna GUGiK ma już nazwy miejscowości i zabudowę, więc z nią te warstwy są zbędne.

- **Nazwy miejscowości** (OSM): miasta, wsie, przysiółki i osady, wielkość pisma według rangi. Nazwy przysiółków i osad są widoczne od skali 1:55 000. Przy kolizji napisów pierwszeństwo mają większe miejscowości.
- **Tereny zabudowane** (OSM): półprzezroczyste wypełnienie zabudowy mieszkaniowej i zagrodowej (różowe) oraz przemysłowej i usługowej (szarofioletowe). W małych skalach, gdzie budynków już nie widać, pokazują zasięg miejscowości.
- **Szczyty i przełęcze** (OSM): szczyty i wzniesienia (▲) oraz przełęcze (`)(`) z nazwą i wysokością – jeśli są w OpenStreetMap. Przy kolizji napisów pierwszeństwo mają wyższe szczyty.
- **Skały, urwiska, piargi i jaskinie** (OSM): urwiska z kreskami po stronie spadku, skały (szare wypełnienie), piargi i rumowiska (trójkąciki), pojedyncze skały i otwory jaskiń. Nazwy skał i jaskiń są widoczne od skali 1:25 000 – w Tatrach jaskiń są setki. W Tatrach skały zajmują ok. 1,3 MB na kwadrat magazynu, poza górami prawie nic.
- **Schroniska górskie** (OSM): czerwony domek z nazwą.
- **Nazwy terenowe** (OSM): uroczyska i inne nienazwane miejscowościami miejsca, doliny i grzbiety – kursywą, bez znaku; ustępują innym napisom.
- **Granice** (OSM): państw, województw i gmin; odcinek wspólny kilku granic jest rysowany jako najważniejsza z nich.

### Obiekty orientacyjne

- **Kościoły, kaplice, kapliczki i krzyże** (OSM); nazwy kościołów i kaplic od skali 1:25 000.
- **Cmentarze** (OSM): wypełnienie z krzyżykami, cmentarze wojenne z ukośnymi krzyżykami i brązowym obrysem.
- **Zamki, ruiny, forty i grodziska** (OSM).
- **Linie energetyczne, maszty, kominy i elektrownie wiatrowe** (OSM): linie wysokiego napięcia z kreskami, linie średniego napięcia od skali 1:55 000.
- **Pomniki przyrody** – dwie osobne warstwy: z rejestru GDOŚ (urzędowy, tylko Polska; pomniki powierzchniowe jako punkt) i z OpenStreetMap (niekompletne, ale działa wszędzie; symbole puste w środku). Drzewa, skały i głazy, źródła i wodospady mają osobne znaki; nazwy od skali 1:25 000.

Wszystkie napisy na mapie (nazwy, numery dróg, opisy poziomic) są o ok. 30% mniejsze niż w poprzednich wersjach programu. Legenda, tytuł, skala i opisy siatek mają dawną wielkość.

## Wersja bez pytań

Gdy podasz plik zadania albo argumenty, program nie zadaje pytań. Wyjątki: folder na wyniki – jeśli nie ma go w pliku zadania ani w argumencie `--wyniki`, program o niego zapyta – oraz potwierdzenia nadpisania projektu QGIS i miejsca na dysku (patrz *O co pyta program*). Argument `--tak` odpowiada na te potwierdzenia „tak”, np. w skryptach.

Z pliku zadania zapisanego w oknie programu:

```
./mapa.sh --zadanie ~/Mapy/kozienice.json
```

Z profilem (patrz *Profile*):

```
./mapa.sh --profil "Góry (OpenTopoMap)" --wyniki ~/Mapy --nazwa "Tatry Zachodnie" --rog1 "49.30, 19.75" --rog2 "49.20, 19.95"
```

Z argumentami (na Windowsie `mapa.bat` zamiast `./mapa.sh`):

```
./mapa.sh --wyniki ~/Mapy --nazwa "Puszcza Kozienicka" --rog1 "51.70, 21.20" --rog2 "51.50, 21.60" \
  --arkusz A1 --zestaw 1:25000 A3 --warstwy parki_narodowe,rezerwaty,szlaki,wody,drzewostany --legenda pg
```

| Argument | Znaczenie |
|---|---|
| `--zadanie PLIK` | plik zadania JSON; pozostałe argumenty nadpisują jego wartości |
| `--profil NAZWA` | ustawienia wydruków, warstw i podkładów z profilu; łączy się tylko z `--wyniki`, `--nazwa`, `--rog1`, `--rog2`, `--pobierz-od-nowa`, `--magazyn` i `--tak` – z `--zadanie` i argumentami ustawień wydruków program kończy się błędem |
| `--lista-profili` | wypisuje zapisane profile i kończy pracę |
| `--zapisz-profil NAZWA` | zapisuje ustawienia wydruków z podanych argumentów (albo z `--zadanie`) jako profil, bez generowania map; profil o tej nazwie zostaje nadpisany |
| `--usun-profil NAZWA` | usuwa profil i kończy pracę |
| `--wyniki FOLDER` | folder na wyniki; obszar trafi do jego podfolderu |
| `--nazwa NAZWA` | nazwa obszaru |
| `--rog1 "SZER, DŁ"`, `--rog2 "SZER, DŁ"` | rogi prostokąta; można je pominąć, jeśli obszar był już generowany w tym folderze |
| `--arkusz A3` | pojedynczy arkusz z całym obszarem (A4, A3, A2, A1, A0); można podać kilka razy |
| `--zestaw SKALA [FORMAT]` | zestaw do sklejenia, np. `--zestaw 1:25000 A3`; format A4 albo A3, domyślnie A3; można podać kilka razy |
| `--obraz SKALA` | obraz PNG/GeoTIFF z całym obszarem w podanej skali, np. `--obraz 1:25000`; można podać kilka razy (patrz *Obrazy*) |
| `--format-obrazu FORMATY` | formaty obrazów: `png`, `tif` albo `png,tif`; domyślnie `png` |
| `--dpi-obrazu 150`, `300` albo `600` | rozdzielczość obrazów, domyślnie 300 |
| `--dziel-obrazy` | duże obrazy w częściach do 10 000 × 10 000 px |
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

## Profile

Profil to zapisany zestaw ustawień: pojedyncze arkusze, zestawy kartek, obrazy (skale, formaty, rozdzielczość, dzielenie), warstwy, podkłady, rozdzielczość wydruków, legenda i wydruki czarno-białe. Profil nie zawiera folderu na wyniki, nazwy ani rogów obszaru, więc ten sam profil pasuje do każdego obszaru. Nie zawiera też wyboru „użyj danych z magazynu”.

Przy pierwszym uruchomieniu program tworzy trzy przykładowe profile:

- **Góry (OpenTopoMap)** – podkład OpenTopoMap, szlaki, schroniska, szczyty, skały, punkty widokowe, źródła, wody, parki narodowe i rezerwaty, siatka kartograficzna; zestaw 1:25 000 na kartkach A3, legenda na osobnej kartce.
- **Las i biwak (mapa 1:10 000)** – podkład GUGiK 1:10 000, „Zanocuj w lesie”, baza noclegowa LP, gatunki drzew, drogi leśne, szlaki, biwaki, źródła, sklepy, formy ochrony przyrody, siatka kilometrowa; zestaw 1:25 000 na kartkach A4, legenda na osobnej kartce.
- **Turystyczna bez podkładu** – pełna mapa z danych OSM: drogi, kolej, miejscowości, zabudowa, budynki, wody, pokrycie terenu, poziomice, szczyty, obiekty orientacyjne i turystyka; arkusz A3 i zestaw 1:25 000 na kartkach A4, legenda w prawym dolnym rogu.

Profile można tworzyć, zmieniać i usuwać – także przykładowe. Usunięty przykładowy profil nie wraca.

- **W oknie** – sekcja **Profil** na górze formularza: **Wczytaj** ustawia formularz według profilu (folder, nazwa i rogi zostają), **Zapisz jako nowy…** zapisuje bieżące ustawienia pod nową nazwą, **Nadpisz** zapisuje je w wybranym profilu, **Zmień nazwę…** i **Usuń…**. Żeby zmienić profil: wczytaj go, zmień ustawienia i kliknij **Nadpisz**.
- **W terminalu z pytaniami** – po podaniu obszaru program pokazuje listę profili; bez profilu na końcu pyta, czy zapisać ustawienia jako profil.
- **Bez pytań** – `--profil`, `--lista-profili`, `--zapisz-profil`, `--usun-profil` (patrz tabela argumentów).

Profile są w pliku `profile.json` w domyślnym folderze magazynu: na Linuksie `~/.cache/generator-map-pl/profile.json`, na Windowsie `%LOCALAPPDATA%\generator-map-pl\profile.json` – także wtedy, gdy magazyn danych jest w innym folderze. Dzięki temu przetrwają podmianę folderu programu na nowszą wersję. Czyszczenie magazynu nie usuwa profili. Profile mają ten sam układ pól co plik zadania (bez `folder`, `nazwa`, `rog1`, `rog2` i `uzyj_pobranych`).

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

Wszystko trafia do podfolderu `<nazwa-obszaru>/` w folderze wybranym przed generowaniem. Domyślnie przy pierwszym uruchomieniu jest to folder `generator-map-pl` w Dokumentach użytkownika. Program zapamiętuje ostatnio wybrany folder w pliku `ustawienia.json` (patrz *Ustawienia programu*).

Starsze wersje programu trzymały ustawienia i mapy w folderze programu. Nowa wersja uruchomiona w tym samym folderze przenosi ustawienia, a stary folder `obszary/` zostaje na miejscu i jest dalej folderem wyników, dopóki nie wybierzesz innego.

| Folder lub plik | Zawartość |
|---|---|
| `wydruki/podklad_wg_skali/`, `wydruki/podklad_10k/`, `wydruki/podklad_orto/`, `wydruki/podklad_bdot10k/`, `wydruki/podklad_opentopomap/`, `wydruki/podklad_cyclosm/`, `wydruki/bez_podkladu/` | **Mapy do druku (PDF)** i **obrazy** (PNG, GeoTIFF), osobny folder dla każdego wybranego podkładu |
| `<nazwa-obszaru>.qgz` | Projekt do otwarcia w QGIS (Projekt → Otwórz), żeby przeglądać mapę na ekranie; korzysta z danych w magazynie |
| `meta.json` | Prostokąt, warstwy i data danych obszaru – z niego korzysta lista obszarów w oknie |
| `zadanie.json` | Ustawienia ostatniego generowania; można je wczytać przyciskiem **Wczytaj zadanie…** w oknie albo `--zadanie` |

Wcześniejsze wydruki zostają, a nadpisywane są tylko pliki o tej samej nazwie. Obszary wygenerowane starszą wersją programu mają jeszcze foldery `dane/` i `podglad/`. Ich projekt `.qgz` korzysta z `dane/` do czasu ponownego wygenerowania obszaru – potem oba foldery można usunąć.

## Ustawienia programu

Pliki programu i pliki użytkownika leżą osobno, więc instalacja i aktualizacja nie zmieniają ustawień. W folderze danych użytkownika – na Linuksie `~/.cache/generator-map-pl`, na Windowsie `%LOCALAPPDATA%\generator-map-pl` – są:

- `ustawienia.json` – ostatni folder wyników, folder magazynu i ustawienia aktualizacji,
- `profile.json` – profile (patrz *Profile*),
- domyślnie także magazyn pobranych danych (patrz niżej).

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
- Formy ochrony przyrody i pomniki przyrody: © Generalna Dyrekcja Ochrony Środowiska
- Szlaki, „Zanocuj w lesie”, baza noclegowa, gatunki drzew: © Bank Danych o Lasach (Lasy Państwowe). Gatunki drzew są dostępne tylko dla lasów zarządzanych przez Lasy Państwowe; lasy prywatne, gminne i w parkach narodowych zostają bez koloru.
- Szlaki, wody, źródła, drogi, koleje, mosty i wały, granice, budynki, zabudowa, miejscowości, nazwy terenowe, lasy, pola, łąki, bagna i piaski, szczyty, skały, cmentarze, obiekty orientacyjne, punkty: © współtwórcy OpenStreetMap (licencja ODbL)

Informacja o źródłach jest wydrukowana na każdej mapie.

## Licencja

Program jest wolnym oprogramowaniem na licencji [GNU GPL w wersji 3 lub późniejszej](LICENSE) (GPL-3.0-or-later). Licencja dotyczy kodu programu; dane na mapach mają licencje swoich źródeł (patrz wyżej).
