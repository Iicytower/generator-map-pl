#!/bin/sh
# Uruchamia skrypt w Pythonie z QGIS 3.x: systemowym (python3 z modułem qgis) albo z Flatpaka org.qgis.qgis.
# Użycie: qgis-python.sh [--offscreen] skrypt.py [argumenty]
# --offscreen: bez okien (QT_QPA_PLATFORM=offscreen), dla wersji bez GUI.
OFFSCREEN=
if [ "$1" = "--offscreen" ]; then
  OFFSCREEN=1
  shift
fi

# systemowy QGIS tylko w wersji 3.x; przy QGIS 4 próbujemy Flatpaka
if python3 -c "import sys; from qgis.core import Qgis; sys.exit(Qgis.QGIS_VERSION_INT >= 40000)" >/dev/null 2>&1; then
  [ -n "$OFFSCREEN" ] && export QT_QPA_PLATFORM=offscreen
  export QGIS_PREFIX_PATH="${QGIS_PREFIX_PATH:-/usr}"
  exec python3 -u "$@"
fi

if command -v flatpak >/dev/null 2>&1; then
  # gałąź lts to QGIS 3.x; domyślna (stable) może już być QGIS 4
  if flatpak info org.qgis.qgis//lts >/dev/null 2>&1; then
    REF=org.qgis.qgis//lts
  elif flatpak list --app --columns=application | grep -qx org.qgis.qgis; then
    REF=org.qgis.qgis
  fi
  if [ -n "$REF" ]; then
    exec flatpak run --env=PYTHONPATH=/app/share/qgis/python --env=QGIS_PREFIX_PATH=/app \
      --env=LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libstdc++.so.6 ${OFFSCREEN:+--env=QT_QPA_PLATFORM=offscreen} \
      --command=python3 "$REF" -u "$@"
  fi
fi

echo "Nie znaleziono QGIS 3.x. Zainstaluj go z Flatpaka:" >&2
echo "  flatpak install flathub org.qgis.qgis//lts" >&2
echo "albo z pakietów dystrybucji (np. qgis i python3-qgis)." >&2
exit 1
