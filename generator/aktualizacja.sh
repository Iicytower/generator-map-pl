#!/bin/sh
# Instaluje aktualizację pobraną przez program (generator/aktualizacje.py), już po jego zamknięciu:
# QGIS z Flatpaka uruchamia program w piaskownicy, z której instalator nie mógłby podmienić plików.
# Instalator podmienia cały folder programu, a ten skrypt i launcher czytają dalej swoje stare kopie.
P="$HOME/.cache/generator-map-pl/aktualizacja/oczekuje"
[ -f "$P" ] || exit 0
{ read -r RUN; read -r TRYB; read -r PO; } < "$P"
rm -f "$P"
D=$(dirname "$(dirname "$(readlink -f "$0")")")
if [ "$PO" = okno ]; then
  sh "$RUN" --aktualizacja --tryb "$TRYB" || exit 1
  exec "$D/mapa-gui.sh"
fi
sh "$RUN" --aktualizacja --tryb "$TRYB" || exit 1
echo "Zaktualizowano program. Uruchom go ponownie."
