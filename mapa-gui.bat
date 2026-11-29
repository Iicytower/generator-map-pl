@echo off
rem Generator map turystycznych – wersja z oknem.
chcp 65001 >nul
setlocal
call "%~dp0generator\qgis-env.bat"
if errorlevel 1 goto blad
rem pythonw nie pokazuje błędów – najpierw sprawdzamy w konsoli, czy QGIS daje się wczytać
python -c "import osgeo.gdal, qgis.core, qgis.PyQt.QtWidgets"
if errorlevel 1 goto blad
start "" pythonw "%~dp0generator\gui.py"
exit /b

:blad
pause
exit /b 1
