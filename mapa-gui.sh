#!/bin/sh
# Generator map turystycznych – wersja z oknem.
D=$(dirname "$(readlink -f "$0")")
exec "$D/generator/qgis-python.sh" "$D/generator/gui.py" "$@"
