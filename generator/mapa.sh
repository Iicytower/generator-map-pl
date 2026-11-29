#!/bin/sh
# Generator map turystycznych – uruchamia mapa.py w Pythonie QGIS z flatpaka (bez okna QGIS).
D=$(dirname "$(readlink -f "$0")")
exec flatpak run --env=PYTHONPATH=/app/share/qgis/python --env=QT_QPA_PLATFORM=offscreen \
  --env=LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libstdc++.so.6 --command=python3 org.qgis.qgis \
  -u "$D/mapa.py" "$@"
