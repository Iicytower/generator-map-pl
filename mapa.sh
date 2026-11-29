#!/bin/sh
# Generator map turystycznych – wersja bez okna (pyta w terminalu albo działa z pliku zadania / flag).
D=$(dirname "$(readlink -f "$0")")
exec "$D/generator/qgis-python.sh" --offscreen "$D/generator/mapa.py" "$@"
