@echo off
rem Generator map turystycznych – wersja bez okna (pyta w oknie konsoli albo działa z pliku zadania / flag).
chcp 65001 >nul
setlocal
call "%~dp0generator\qgis-env.bat"
if errorlevel 1 goto blad
rem Dalszy ciąg w jednym bloku: cmd wczytuje go w całości przed uruchomieniem Pythona, a aktualizacja
rem z programu może podmienić ten plik, zanim program się zakończy.
(
  python -u "%~dp0generator\mapa.py" %*
  if errorlevel 1 (
    if "%~1"=="" pause
    exit /b 1
  )
  if "%~1"=="" pause
  exit /b 0
)

:blad
pause
exit /b 1
