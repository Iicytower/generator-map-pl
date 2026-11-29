# Generator map turystycznych (Polska)

Program przygotowuje gotowe do druku mapy turystyczne wybranego fragmentu Polski. Wystarczy podać nazwę obszaru i współrzędne dwóch rogów prostokąta, wybrać formaty kartek i warstwy. Resztę program robi sam: pobiera dane, dobiera skalę i zapisuje mapy w plikach PDF.

Na mapach mogą się znaleźć:

- mapa topograficzna GUGiK jako podkład,
- szlaki turystyczne (piesze, rowerowe, konne, narciarskie) i ścieżki dydaktyczne,
- obszary programu „Zanocuj w lesie” i baza noclegowa Lasów Państwowych,
- rzeki, strumienie, rowy, jeziora i stawy,
- źródła i punkty z wodą pitną,
- parki narodowe, parki krajobrazowe, rezerwaty, Natura 2000 i obszary chronionego krajobrazu,
- miejsca biwakowe, punkty widokowe, stacje kolejowe, sklepy,
- drogi leśne i ścieżki,
- siatka kilometrowa i cieniowanie rzeźby terenu.

## Wymagania

1. **Komputer z Linuksem** z obsługą Flatpaka, na przykład Ubuntu, Debian, Fedora albo Linux Mint.
2. **Program QGIS zainstalowany przez Flatpak.** Jeśli go nie masz, otwórz Terminal i wpisz:

   ```
   flatpak install flathub org.qgis.qgis//lts
   ```

   Program był sprawdzany z QGIS 3.28 LTS.
3. **Połączenie z internetem.** Dane i podkłady mapowe są pobierane w trakcie pracy.
4. **Wolne miejsce na dysku:** zwykle kilkadziesiąt do kilkuset MB. Przy podkładzie 1:10 000 i dużym obszarze może to być ponad 1 GB. Program pokazuje szacowany rozmiar, zanim cokolwiek pobierze.
5. **Czas:** przygotowanie kompletu map trwa od kilku minut do ponad godziny. Zależy to od wielkości obszaru, liczby kartek i wybranej rozdzielczości.

Okno QGIS nie musi być otwarte. Nie trzeba też nic programować.

## Pobranie programu

Na stronie repozytorium kliknij zielony przycisk **Code**, a potem **Download ZIP**. Rozpakuj archiwum do dowolnego folderu w swoim katalogu domowym, na przykład do `Dokumenty`.

Nie rozpakowuj go do `/tmp`. QGIS z Flatpaka nie widzi tego folderu.

## Uruchomienie

1. Otwórz Terminal.
2. Przejdź do rozpakowanego folderu (po pobraniu ZIP nazywa się `generator-map-pl-main`), na przykład:

   ```
   cd ~/Dokumenty/generator-map-pl-main
   ```

3. Uruchom program:

   ```
   generator/mapa.sh
   ```

4. Odpowiadaj na pytania i każdą odpowiedź zatwierdzaj klawiszem Enter.
   - Sam Enter wybiera odpowiedź domyślną. Przy `[T/n]` oznacza to „tak”, a przy `[t/N]` „nie”.
   - Program w każdej chwili możesz przerwać skrótem **Ctrl+C**.

### O co pyta program

- **Nazwa obszaru**, na przykład `Puszcza Kozienicka`. Od niej pochodzi nazwa folderu z wynikami.
- **Dwa przeciwległe rogi prostokąta.** Najprościej skopiować je z Google Maps: kliknij prawym przyciskiem myszy na mapie i kliknij współrzędne, które pojawią się na górze menu. Na przykład `51.70, 21.20`. Można też wpisać stopnie, minuty i sekundy, na przykład `51°42'00"N 21°12'00"E`.
- **Pojedyncze arkusze:** formaty A3, A2, A1, A0 w dowolnym połączeniu. Każdy arkusz pokazuje cały obszar, a skalę program dobiera sam.
- **Zestawy do sklejenia:** podajesz skalę (na przykład `1:25 000`) i format kartek A4 lub A3. Program sam wylicza, ile kartek potrzeba. Kartki mają zakładkę 1 cm, oznaczoną kreskami na marginesie.
- **Warstwy:** lista z numerami. Wpisanie numeru włącza albo wyłącza warstwę.
- **Podkład 1:10 000:** opcjonalny drugi komplet map z bardzo szczegółowym podkładem, takim jak przy dużym przybliżeniu. Program podaje, ile danych trzeba będzie pobrać.
- **Rozdzielczość: 300 albo 600 dpi.** 600 dpi daje ostrzejszy podkład, ale pliki są 3–4 razy większe, a eksport trwa dłużej.

## Gdzie są gotowe mapy

Wszystko trafia do folderu `obszary/<nazwa-obszaru>/` wewnątrz folderu programu:

| Folder lub plik | Zawartość |
|---|---|
| `wydruki/podklad_wg_skali/` | **Mapy do druku (PDF)** z podkładem GUGiK dobranym do skali |
| `wydruki/podklad_10k/` | **Mapy do druku (PDF)** z podkładem 1:10 000, jeśli go wybrano |
| `podglad/` | Małe podglądy map (PNG) do szybkiego obejrzenia |
| `<nazwa-obszaru>.qgz` | Projekt do otwarcia w QGIS (Projekt → Otwórz), żeby przeglądać mapę na ekranie |
| `dane/` | Pobrane dane, wykorzystywane przy ponownym uruchomieniu |

Gdy ponownie uruchomisz program z tą samą nazwą obszaru, może on użyć już pobranych danych. Wcześniejsze wydruki zostają, a nadpisywane są tylko pliki o tej samej nazwie.

## Drukowanie

Drukuj w **rzeczywistym rozmiarze (100%)** i wyłącz opcję „dopasuj do strony”. Tylko wtedy skala na wydruku się zgadza, a kartki z zestawu pasują do siebie po sklejeniu.

## Źródła danych

- Mapa topograficzna, cieniowanie terenu: © GUGiK (geoportal.gov.pl)
- Formy ochrony przyrody: © Generalna Dyrekcja Ochrony Środowiska
- Szlaki, „Zanocuj w lesie”, baza noclegowa: © Bank Danych o Lasach (Lasy Państwowe)
- Szlaki, wody, źródła, drogi, punkty: © współtwórcy OpenStreetMap (licencja ODbL)

Informacja o źródłach jest wydrukowana na każdej mapie.
