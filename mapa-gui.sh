#!/bin/sh
# Generator map turystycznych – wersja z oknem.
D=$(dirname "$(readlink -f "$0")")
"$D/generator/qgis-python.sh" "$D/generator/gui.py" "$@"
KOD=$?
"$D/generator/aktualizacja.sh"
exit $KOD
