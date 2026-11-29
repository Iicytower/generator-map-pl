@echo off
rem Generator map turystycznych – wersja bez okna (pyta w oknie konsoli albo działa z pliku zadania / flag).
chcp 65001 >nul
setlocal
call "%~dp0generator\qgis-env.bat"
if errorlevel 1 goto blad
python -u "%~dp0generator\mapa.py" %*
set KOD=%errorlevel%
if "%~1"=="" pause
exit /b %KOD%

:blad
pause
exit /b 1
