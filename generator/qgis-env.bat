@echo off
rem Ustawia środowisko Pythona z zainstalowanego QGIS 3.x (instalator z qgis.org albo OSGeo4W).
rem Na podstawie python-qgis-ltr.bat z pakietu QGIS w OSGeo4W.
rem Inny folder QGIS można wskazać zmienną QGIS_ROOT, np.: set QGIS_ROOT=D:\QGIS 3.44.15
if defined QGIS_ROOT goto pakiet
for /d %%D in ("%ProgramFiles%\QGIS 3.*") do set "QGIS_ROOT=%%~fD"
if defined QGIS_ROOT goto pakiet
if exist "C:\OSGeo4W\bin\o4w_env.bat" set "QGIS_ROOT=C:\OSGeo4W"
if defined QGIS_ROOT goto pakiet
echo Nie znaleziono QGIS 3.x w "%ProgramFiles%" ani w C:\OSGeo4W.
echo Zainstaluj QGIS 3.44 LTR ze strony https://qgis.org/download/
echo albo wskaż folder QGIS zmienną QGIS_ROOT.
exit /b 1

:pakiet
set "QGIS_PKG="
if exist "%QGIS_ROOT%\apps\qgis-ltr\python\qgis" set "QGIS_PKG=qgis-ltr"
if not defined QGIS_PKG if exist "%QGIS_ROOT%\apps\qgis\python\qgis" set "QGIS_PKG=qgis"
if defined QGIS_PKG goto srodowisko
echo W folderze "%QGIS_ROOT%" nie ma modułów Pythona QGIS.
exit /b 1

:srodowisko
call "%QGIS_ROOT%\bin\o4w_env.bat"
@echo off
path %OSGEO4W_ROOT%\apps\%QGIS_PKG%\bin;%PATH%
set "QGIS_PREFIX_PATH=%OSGEO4W_ROOT:\=/%/apps/%QGIS_PKG%"
set GDAL_FILENAME_IS_UTF8=YES
set VSI_CACHE=TRUE
set VSI_CACHE_SIZE=1000000
set "QT_PLUGIN_PATH=%OSGEO4W_ROOT%\apps\%QGIS_PKG%\qtplugins;%OSGEO4W_ROOT%\apps\qt5\plugins"
set "PYTHONPATH=%OSGEO4W_ROOT%\apps\%QGIS_PKG%\python;%PYTHONPATH%"
rem Python 3.8+ nie szuka bibliotek DLL w PATH – bez tego import osgeo przed qgis się nie powiedzie
set USE_PATH_FOR_GDAL_PYTHON=YES
set PYTHONUTF8=1
exit /b 0
