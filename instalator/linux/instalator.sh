#!/bin/sh
# Instalator generatora map turystycznych (Linux). Z tego pliku workflow buduje dwa instalatory:
# offline – z dołączoną paczką programu (po wierszu __PACZKA__), online – pobierający najnowszą paczkę z GitHub Releases.
# Zainstalowany program dostaje kopię tego skryptu (odinstaluj.sh) do odinstalowania.
#
# Użycie: generator-map-pl-instalator-linux.run [opcje]
#   --tryb user|system  instalacja dla bieżącego użytkownika albo dla wszystkich (bez pytania o tryb)
#   --cicho             bez pytań: tryb user (albo podany), bez instalowania QGIS i bez skrótu na pulpicie
#   --aktualizacja      aktualizacja z programu: bez pytań i komunikatów, skróty zostają jak były
#   --odinstaluj        odinstalowanie (tak uruchamia go odinstaluj.sh)
set -u
WARIANT=offline
NAZWA="Generator map turystycznych"
ID=generator-map-pl
PACZKA_URL=https://github.com/Iicytower/generator-map-pl/releases/latest/download/generator-map-pl-linux.tar.gz
SKRYPT=$(readlink -f "$0")
# kopia w folderze programu służy do odinstalowania
[ "$(basename "$SKRYPT")" = odinstaluj.sh ] && ODINSTALUJ=1 || ODINSTALUJ=
# sudo generator-map-pl-odinstaluj: dane użytkownika są w jego folderze domowym, nie roota
if [ "$(id -u)" = 0 ] && [ -n "${SUDO_USER:-}" ]; then HOME=$(getent passwd "$SUDO_USER" | cut -d: -f6); fi

TRYB= CICHO= AKTUALIZACJA= KROK= ZRODLO= PULPIT=
while [ $# -gt 0 ]; do
  case "$1" in
    --tryb) TRYB=$2; shift ;;
    --cicho) CICHO=1 ;;
    --aktualizacja) AKTUALIZACJA=1 CICHO=1 ;;
    --odinstaluj) ODINSTALUJ=1 ;;
    # wewnętrzne: część wykonywana jako root przy instalacji dla wszystkich
    --krok) KROK=$2; shift ;;
    --zrodlo) ZRODLO=$2; shift ;;
    *) echo "Nieznana opcja: $1" >&2; exit 2 ;;
  esac
  shift
done

# --- rozmowa z użytkownikiem: terminal, zenity albo kdialog ----------------------------------------

# --cicho (skrypty, CI): komunikaty tylko w terminalu; --aktualizacja z okna programu: błędy w oknie
if { [ -t 0 ] && [ -t 1 ]; } || { [ -n "$CICHO" ] && [ -z "$AKTUALIZACJA" ]; }; then
  UI=terminal
elif command -v zenity >/dev/null 2>&1; then
  UI=zenity
elif command -v kdialog >/dev/null 2>&1; then
  UI=kdialog
elif [ -z "$CICHO" ] && [ -z "$KROK" ] && [ -z "${INSTALATOR_W_TERMINALU:-}" ]; then
  # uruchomiony dwuklikiem bez zenity i kdialog: otwieramy terminal
  export INSTALATOR_W_TERMINALU=1
  for t in x-terminal-emulator gnome-terminal konsole xfce4-terminal mate-terminal xterm; do
    command -v "$t" >/dev/null 2>&1 || continue
    case "$t" in
      gnome-terminal) exec "$t" -- sh "$SKRYPT" ;;
      *) exec "$t" -e sh "$SKRYPT" ;;
    esac
  done
  UI=terminal
else
  UI=terminal
fi

info() {
  [ -n "$AKTUALIZACJA" ] && return 0
  case $UI in
    zenity) zenity --info --title="$NAZWA" --width=480 --text="$1" 2>/dev/null ;;
    kdialog) kdialog --title "$NAZWA" --msgbox "$1" ;;
    *) printf '\n%s\n' "$1" ;;
  esac
}

blad() {
  case $UI in
    zenity) zenity --error --title="$NAZWA" --width=480 --text="$1" 2>/dev/null ;;
    kdialog) kdialog --title "$NAZWA" --error "$1" ;;
    *) printf '\nBłąd: %s\n' "$1" >&2 ;;
  esac
  [ -n "${INSTALATOR_W_TERMINALU:-}" ] && [ $UI = terminal ] && { printf 'Naciśnij Enter, aby zamknąć.'; read -r _; }
  exit 1
}

# pytanie tak/nie; $2 – odpowiedź domyślna (t albo n)
pytanie() {
  case $UI in
    zenity)
      if [ "$2" = t ]; then zenity --question --title="$NAZWA" --width=480 --text="$1" 2>/dev/null
      else zenity --question --title="$NAZWA" --width=480 --text="$1" --default-cancel 2>/dev/null; fi ;;
    kdialog) kdialog --title "$NAZWA" --yesno "$1" ;;
    *)
      if [ "$2" = t ]; then printf '\n%s [T/n] ' "$1"; else printf '\n%s [t/N] ' "$1"; fi
      read -r odp || odp=
      case "$odp" in
        [tTyY]*) return 0 ;;
        [nN]*) return 1 ;;
        *) [ "$2" = t ] ;;
      esac ;;
  esac
}

# wybór jednej z opcji; wypisuje numer wybranej (1…, pusto po anulowaniu), pierwsza jest domyślna; $1 – pytanie
wybierz() {
  pyt=$1; shift
  case $UI in
    zenity)
      i=0; args=
      for o in "$@"; do
        i=$((i + 1))
        args="$args$( [ $i = 1 ] && echo TRUE || echo FALSE)\n$i\n$o\n"
      done
      printf "$args" | zenity --list --radiolist --title="$NAZWA" --text="$pyt" --width=620 --height=300 \
        --column="" --column="nr" --column="Opcja" --hide-column=2 --print-column=2 2>/dev/null ;;
    kdialog)
      i=0
      for o in "$@"; do
        i=$((i + 1))
        set -- "$@" "$i" "$o" "$( [ $i = 1 ] && echo on || echo off)"
      done
      shift $i
      kdialog --title "$NAZWA" --radiolist "$pyt" "$@" ;;
    *)
      printf '\n%s\n' "$pyt" >&2
      i=0
      for o in "$@"; do i=$((i + 1)); printf '  %s) %s\n' "$i" "$o" >&2; done
      while :; do
        printf 'Wybór [1]: ' >&2
        read -r odp || odp=
        [ -z "$odp" ] && odp=1
        if [ "$odp" -ge 1 ] 2>/dev/null && [ "$odp" -le $i ]; then echo "$odp"; return 0; fi
      done ;;
  esac
}

# długie polecenie z paskiem postępu w trybie graficznym; zwraca kod polecenia
wykonaj_z_postepem() {
  opis=$1; shift
  case $UI in
    zenity)
      kod_plik=$(mktemp)
      { "$@" >/dev/null 2>&1; echo $? > "$kod_plik"; } | zenity --progress --pulsate --auto-close --no-cancel \
        --title="$NAZWA" --width=480 --text="$opis" 2>/dev/null
      kod=$(cat "$kod_plik"); rm -f "$kod_plik"
      return "$kod" ;;
    *)
      [ -z "$AKTUALIZACJA" ] && printf '\n%s\n' "$opis"
      "$@" ;;
  esac
}

# polecenie jako root: w terminalu sudo, bez terminala (np. aktualizacja z okna programu) pkexec
jako_root() {
  if [ "$(id -u)" = 0 ]; then "$@"
  elif [ -t 0 ]; then sudo "$@"
  else pkexec "$@"
  fi
}

# --- ścieżki -----------------------------------------------------------------------------------------

ustaw_sciezki() {
  if [ "$1" = system ]; then
    CEL=/opt/$ID
    BIN=/usr/local/bin
    MENU=/usr/share/applications
  else
    CEL=$HOME/.local/share/$ID
    BIN=$HOME/.local/bin
    MENU=${XDG_DATA_HOME:-$HOME/.local/share}/applications
  fi
}

pulpit_dir() {
  d=$(xdg-user-dir DESKTOP 2>/dev/null)
  [ -n "$d" ] && [ "$d" != "$HOME" ] || d=$HOME/Desktop
  echo "$d"
}

# folder danych użytkownika – ten sam co zadanie.domyslny_magazyn()
DANE=$HOME/.cache/$ID

# --- QGIS: to samo sprawdzenie co generator/qgis-python.sh ------------------------------------------

qgis_jest() {
  python3 -c "import sys; from qgis.core import Qgis; sys.exit(Qgis.QGIS_VERSION_INT >= 40000)" >/dev/null 2>&1 \
    && return 0
  command -v flatpak >/dev/null 2>&1 || return 1
  flatpak info org.qgis.qgis//lts >/dev/null 2>&1 && return 0
  flatpak list --app --columns=application 2>/dev/null | grep -qx org.qgis.qgis
}

zainstaluj_qgis_flatpak() {
  if ! command -v flatpak >/dev/null 2>&1; then
    info "Nie ma programu Flatpak. Zainstaluj go poleceniem dla swojej dystrybucji, np.:
  Debian, Ubuntu, Mint:  sudo apt install flatpak
  Fedora:  Flatpak jest zainstalowany domyślnie
  openSUSE:  sudo zypper install flatpak
  Arch:  sudo pacman -S flatpak
a potem uruchom instalator ponownie albo zainstaluj QGIS poleceniem:
  flatpak install flathub org.qgis.qgis//lts"
    return 1
  fi
  # przy instalacji dla wszystkich QGIS też dla wszystkich (Flatpak sam zapyta o hasło)
  gdzie=--user
  [ "$TRYB" = system ] && gdzie=--system
  flatpak remote-add $gdzie --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo &&
    wykonaj_z_postepem "Pobieranie i instalowanie QGIS LTS z Flathub (ok. 1 GB, może potrwać kilkanaście minut)…" \
      flatpak install $gdzie -y --noninteractive flathub org.qgis.qgis//lts
}

zainstaluj_qgis_pakiety() {
  if command -v apt-get >/dev/null 2>&1; then set -- apt-get install -y qgis python3-qgis
  elif command -v dnf >/dev/null 2>&1; then set -- dnf install -y qgis python3-qgis
  elif command -v zypper >/dev/null 2>&1; then set -- zypper --non-interactive install qgis
  elif command -v pacman >/dev/null 2>&1; then set -- pacman -S --noconfirm qgis
  else
    info "Nie rozpoznano menedżera pakietów. Zainstaluj QGIS 3.x z modułem Pythona samodzielnie."
    return 1
  fi
  wykonaj_z_postepem "Instalowanie QGIS z pakietów dystrybucji (może potrwać kilkanaście minut)…" jako_root "$@"
}

sprawdz_qgis() {
  qgis_jest && return 0
  if ! pytanie "Nie znaleziono QGIS 3.x, którego program potrzebuje do rysowania map.

Pobrać i zainstalować QGIS teraz?" t; then
    info "Program zostanie zainstalowany bez QGIS. Przed pierwszym uruchomieniem zainstaluj QGIS 3.x, np.:
  flatpak install flathub org.qgis.qgis//lts"
    return 0
  fi
  case $(wybierz "Jak zainstalować QGIS?" \
    "Flatpak – QGIS LTS z Flathub (zalecane)" \
    "Pakiety dystrybucji (apt, dnf, zypper, pacman; wymaga hasła; wersja zależy od dystrybucji)") in
    2) zainstaluj_qgis_pakiety ;;
    "") return 0 ;;
    *) zainstaluj_qgis_flatpak ;;
  esac
  qgis_jest && return 0
  info "QGIS 3.x nadal nie jest dostępny (instalacja się nie udała albo dystrybucja ma już QGIS 4, którego program
nie obsługuje). Zainstaluj QGIS 3.x, np.:
  flatpak install flathub org.qgis.qgis//lts"
}

# --- paczka programu ---------------------------------------------------------------------------------

# rozpakowuje paczkę do $1; powstaje $1/generator-map-pl
rozpakuj_paczke() {
  if [ $WARIANT = offline ]; then
    od=$(awk '/^__PACZKA__$/ { print NR + 1; exit }' "$SKRYPT")
    tail -n +"$od" "$SKRYPT" | tar -xz -C "$1"
    return
  fi
  if command -v curl >/dev/null 2>&1; then pobierz="curl -fsSL -o $1/paczka.tar.gz $PACZKA_URL"
  elif command -v wget >/dev/null 2>&1; then pobierz="wget -q -O $1/paczka.tar.gz $PACZKA_URL"
  else blad "Do pobrania programu potrzebny jest curl albo wget."
  fi
  # shellcheck disable=SC2086
  wykonaj_z_postepem "Pobieranie programu z GitHub…" $pobierz || blad "Nie udało się pobrać programu z $PACZKA_URL"
  tar -xzf "$1/paczka.tar.gz" -C "$1" && rm -f "$1/paczka.tar.gz"
}

wpis_menu() {   # $1 – plik, $2 – nazwa, $3 – polecenie, $4 – terminal true/false
  cat > "$1" <<EOF
[Desktop Entry]
Type=Application
Name=$2
Comment=Mapy turystyczne do druku z danych GUGiK, GDOŚ, Lasów Państwowych i OpenStreetMap
Exec=$3
Icon=applications-science
Terminal=$4
Categories=Education;Geography;
EOF
}

# właściwa instalacja: podmiana folderu programu, polecenia i menu (dla trybu system jako root)
krok_instaluj() {
  ustaw_sciezki "$TRYB"
  set -e   # wywoływany w podpowłoce albo jako osobny proces
  mkdir -p "$(dirname "$CEL")" "$BIN" "$MENU"
  nowy=$CEL.nowy.$$
  rm -rf "$nowy"
  cp -R "$ZRODLO/generator-map-pl" "$nowy"
  sed '/^__PACZKA__$/,$d' "$SKRYPT" > "$nowy/odinstaluj.sh"
  printf '{"tryb": "%s", "wariant": "%s"}\n' "$TRYB" "$WARIANT" > "$nowy/instalacja.json"
  chmod -R u+rwX,go+rX "$nowy"
  chmod +x "$nowy/odinstaluj.sh" "$nowy/mapa.sh" "$nowy/mapa-gui.sh" "$nowy"/generator/*.sh
  # podmiana całego folderu: uruchomione skrypty starej wersji czytają dalej swoje pliki
  if [ -d "$CEL" ]; then mv "$CEL" "$CEL.stary.$$"; fi
  mv "$nowy" "$CEL"
  rm -rf "$CEL.stary.$$"
  ln -sf "$CEL/mapa.sh" "$BIN/$ID"
  ln -sf "$CEL/mapa-gui.sh" "$BIN/$ID-gui"
  ln -sf "$CEL/odinstaluj.sh" "$BIN/$ID-odinstaluj"
  wpis_menu "$MENU/$ID.desktop" "$NAZWA" "$CEL/mapa-gui.sh" false
  wpis_menu "$MENU/$ID-terminal.desktop" "$NAZWA (terminal)" "$CEL/mapa.sh" true
  if command -v update-desktop-database >/dev/null 2>&1; then update-desktop-database "$MENU" >/dev/null 2>&1 || :; fi
}

krok_usun() {
  ustaw_sciezki "$TRYB"
  rm -f "$BIN/$ID" "$BIN/$ID-gui" "$BIN/$ID-odinstaluj" "$MENU/$ID.desktop" "$MENU/$ID-terminal.desktop"
  # tylko pliki programu – na wypadek gdyby ktoś trzymał coś własnego w tym folderze
  rm -rf "$CEL/generator"
  rm -f "$CEL/mapa.sh" "$CEL/mapa-gui.sh" "$CEL/README.md" "$CEL/WERSJA.txt" "$CEL/instalacja.json" "$CEL/odinstaluj.sh"
  rmdir "$CEL" 2>/dev/null
  command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$MENU" >/dev/null 2>&1
  return 0
}

# kroki jako root wywołane przez jako_root
if [ "$KROK" = instaluj ]; then krok_instaluj; exit $?; fi
if [ "$KROK" = usun ]; then krok_usun; exit $?; fi

wykonaj_krok() {   # $1 – instaluj/usun; dla trybu system jako root
  if [ "$TRYB" = system ]; then
    jako_root /bin/sh "$SKRYPT" --krok "$1" --tryb system --zrodlo "$ZRODLO"
  else
    ( "krok_$1" )
  fi
}

# --- magazyn danych: te same pliki co magazyn.Magazyn.pliki() --------------------------------------

usun_magazyn() {
  [ -d "$1" ] || return 0
  for f in pokrycie.json pokrycie.json.tmp polska.gpkg polska.gpkg-wal polska.gpkg-shm polska.gpkg-journal; do
    rm -f "$1/$f"
  done
  for k in topo_10k ortofotomapa_gugik; do
    rm -f "$1/$k.vrt" "$1/$k.vrt.aux.xml"
    rm -f "$1/$k"/[0-9]*_[0-9]*.tif "$1/$k"/[0-9]*_[0-9]*.tif.tmp.tif
    rmdir "$1/$k" 2>/dev/null
  done
  return 0
}

# folder magazynu wskazany w ustawieniach (zapis json.dump z wcięciem: jeden klucz w wierszu)
magazyn_z_ustawien() {
  [ -f "$DANE/ustawienia.json" ] || return 0
  sed -n 's/^ *"magazyn": *"\(.*\)",\{0,1\} *$/\1/p' "$DANE/ustawienia.json" | sed 's/\\"/"/g; s/\\\\/\\/g'
}

odinstaluj() {
  [ -n "$TRYB" ] || TRYB=$(sed -n 's/.*"tryb": *"\([a-z]*\)".*/\1/p' "$(dirname "$SKRYPT")/instalacja.json" 2>/dev/null)
  [ -n "$TRYB" ] || TRYB=user
  if [ -z "$CICHO" ] && ! pytanie "Odinstalować $NAZWA?

Zostanie usunięty program i magazyn pobranych danych. Wygenerowane mapy zostają." n; then
    exit 0
  fi
  ZRODLO=-
  wykonaj_krok usun || blad "Nie udało się usunąć programu."
  rm -f "$(pulpit_dir)/$ID.desktop"
  usun_magazyn "$DANE"
  inny=$(magazyn_z_ustawien)
  [ -n "$inny" ] && [ "$inny" != "$DANE" ] && usun_magazyn "$inny"
  rm -rf "$DANE/aktualizacja"
  if [ -z "$CICHO" ] && { [ -f "$DANE/ustawienia.json" ] || [ -f "$DANE/profile.json" ]; } &&
     pytanie "Usunąć też ustawienia programu i zapisane profile wydruków?" n; then
    rm -f "$DANE/ustawienia.json" "$DANE/profile.json"
  fi
  rmdir "$DANE" 2>/dev/null
  info "Odinstalowano $NAZWA."
  exit 0
}

[ -n "$ODINSTALUJ" ] && odinstaluj

# --- instalacja --------------------------------------------------------------------------------------

if [ -z "$TRYB" ]; then
  if [ -n "$CICHO" ]; then
    TRYB=user
  else
    case $(wybierz "Instalacja programu „$NAZWA”. Dla kogo zainstalować?" \
      "Tylko dla mnie – w $HOME/.local/share/$ID (bez hasła administratora)" \
      "Dla wszystkich użytkowników – w /opt/$ID (wymaga hasła administratora)") in
      1) TRYB=user ;;
      2) TRYB=system ;;
      *) exit 0 ;;
    esac
  fi
fi
case "$TRYB" in user|system) ;; *) blad "Nieznany tryb instalacji: $TRYB (user albo system)" ;; esac

if [ -z "$CICHO" ]; then
  sprawdz_qgis
  pytanie "Utworzyć skrót na pulpicie?" n && PULPIT=1
fi

TMPD=$(mktemp -d)
trap 'rm -rf "$TMPD"' EXIT
chmod 755 "$TMPD"
rozpakuj_paczke "$TMPD" || blad "Nie udało się rozpakować programu."
ZRODLO=$TMPD
wykonaj_krok instaluj || blad "Nie udało się zainstalować programu."
ustaw_sciezki "$TRYB"

if [ -n "$PULPIT" ]; then
  d=$(pulpit_dir)
  mkdir -p "$d"
  wpis_menu "$d/$ID.desktop" "$NAZWA" "$CEL/mapa-gui.sh" false
  chmod +x "$d/$ID.desktop"
  command -v gio >/dev/null 2>&1 && gio set "$d/$ID.desktop" metadata::trusted true 2>/dev/null
fi

sciezka=
case ":$PATH:" in *":$BIN:"*) ;; *) sciezka="
Folder $BIN nie jest w zmiennej PATH – polecenia działają po podaniu pełnej ścieżki." ;; esac
info "Zainstalowano $NAZWA w $CEL.

Uruchom program z menu aplikacji albo poleceniem $ID-gui (wersja z oknem) lub $ID (w terminalu).
Odinstalowanie: $ID-odinstaluj.$sciezka"
exit 0
