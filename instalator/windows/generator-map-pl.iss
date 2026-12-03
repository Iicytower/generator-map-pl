; Instalator generatora map turystycznych (Windows, Inno Setup 6.3+). Budowany w GitHub Actions w dwóch wariantach:
;   offline: iscc /DWERSJA=1.0.0 /DZRODLO=<folder generator-map-pl z paczki> /DQGIS_MSI_URL=… /DQGIS_WERSJA=… generator-map-pl.iss
;   online:  to samo z /DONLINE – zamiast plików programu pobiera najnowszą paczkę z GitHub Releases
; Program aktualizuje się, uruchamiając instalator offline z parametrami:
;   /SILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER|/ALLUSERS [/URUCHOM=1]

#define Nazwa "Generator map turystycznych"
#define Repo "https://github.com/Iicytower/generator-map-pl"
#define PaczkaUrl Repo + "/releases/latest/download/generator-map-pl-windows.zip"

[Setup]
; AppId nie może się zmienić – po nim instalator rozpoznaje poprzednią instalację
AppId={{5B7E3D2A-9C41-4F6B-8E2D-1A7C3F9B6E54}
AppName={#Nazwa}
AppVersion={#WERSJA}
AppPublisherURL={#Repo}
AppSupportURL={#Repo}/issues
AppUpdatesURL={#Repo}/releases
DefaultDirName={autopf}\generator-map-pl
DefaultGroupName={#Nazwa}
DisableProgramGroupPage=yes
; wybór w instalatorze: tylko dla mnie (bez uprawnień administratora) albo dla wszystkich
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog commandline
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
; program działa w Pythonie z QGIS-a i nie blokuje swoich plików
CloseApplications=no
UninstallDisplayName={#Nazwa}
OutputDir=wyniki
#ifdef ONLINE
OutputBaseFilename=generator-map-pl-instalator-windows-online
#else
OutputBaseFilename=generator-map-pl-instalator-windows
#endif

[Languages]
Name: "pl"; MessagesFile: "compiler:Languages\Polish.isl"

[Tasks]
Name: "pulpit"; Description: "Utwórz skrót na pulpicie"; Flags: unchecked

#ifndef ONLINE
[Files]
Source: "{#ZRODLO}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
#endif

[InstallDelete]
; moduły usunięte w nowej wersji nie mogą zostać po starej
Type: filesandordirs; Name: "{app}\generator"

[Icons]
Name: "{group}\{#Nazwa}"; Filename: "{app}\mapa-gui.bat"; WorkingDir: "{app}"; Flags: runminimized
Name: "{group}\{#Nazwa} (terminal)"; Filename: "{app}\mapa.bat"; WorkingDir: "{app}"
Name: "{group}\Odinstaluj"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#Nazwa}"; Filename: "{app}\mapa-gui.bat"; WorkingDir: "{app}"; Flags: runminimized; Tasks: pulpit

[Run]
Filename: "{app}\mapa-gui.bat"; Description: "Uruchom program"; Flags: postinstall nowait skipifsilent shellexec runminimized runasoriginaluser
Filename: "{app}\mapa-gui.bat"; Flags: nowait shellexec runminimized runasoriginaluser; Check: UruchomPoAktualizacji

[UninstallDelete]
; tylko pliki programu (wariant online rozpakowuje je poza kontrolą deinstalatora), na wypadek gdyby ktoś
; wybrał folder, w którym trzyma też coś innego
Type: filesandordirs; Name: "{app}\generator"
Type: files; Name: "{app}\mapa.bat"
Type: files; Name: "{app}\mapa-gui.bat"
Type: files; Name: "{app}\README.md"
Type: files; Name: "{app}\WERSJA.txt"
Type: files; Name: "{app}\instalacja.json"
Type: dirifempty; Name: "{app}"

[Code]
var
  StronaQgis: TInputOptionWizardPage;
  StronaPobierania: TDownloadWizardPage;
  QgisZnaleziony: Boolean;

function QgisMaPythona(const Root: String): Boolean;
begin
  Result := DirExists(Root + '\apps\qgis-ltr\python\qgis') or DirExists(Root + '\apps\qgis\python\qgis');
end;

{ to samo sprawdzenie co generator\qgis-env.bat }
function QgisJest: Boolean;
var
  Root: String;
  F: TFindRec;
begin
  Root := GetEnv('QGIS_ROOT');
  if Root = '' then
  begin
    if FindFirst(ExpandConstant('{commonpf64}\QGIS 3.*'), F) then
    try
      repeat
        if (F.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0 then
          Root := ExpandConstant('{commonpf64}\') + F.Name;
      until not FindNext(F);
    finally
      FindClose(F);
    end;
  end;
  if (Root = '') and FileExists('C:\OSGeo4W\bin\o4w_env.bat') then
    Root := 'C:\OSGeo4W';
  Result := (Root <> '') and QgisMaPythona(Root);
end;

function UruchomPoAktualizacji: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:URUCHOM|0}') = '1');
end;

function InstalujQgis: Boolean;
begin
  Result := not QgisZnaleziony and StronaQgis.Values[0];
end;

procedure InitializeWizard;
begin
  QgisZnaleziony := QgisJest;
  StronaQgis := CreateInputOptionPage(wpSelectTasks, 'QGIS', 'Program potrzebuje QGIS 3.x do rysowania map.',
    'Nie znaleziono QGIS 3.x na tym komputerze. Instalator może pobrać i zainstalować QGIS {#QGIS_WERSJA} LTR ' +
    'ze strony qgis.org (ok. 1,5 GB do pobrania; instalacja wymaga uprawnień administratora). ' +
    'Możesz też zainstalować go później samodzielnie ze strony https://qgis.org/download/.', False, False);
  StronaQgis.Add('Pobierz i zainstaluj QGIS {#QGIS_WERSJA} LTR');
  StronaPobierania := CreateDownloadPage(SetupMessage(msgWizardPreparing), SetupMessage(msgPreparingDesc), nil);
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := (PageID = StronaQgis.ID) and QgisZnaleziony;
end;

function Pobierz: Boolean;
begin
  Result := True;
  StronaPobierania.Clear;
#ifdef ONLINE
  StronaPobierania.Add('{#PaczkaUrl}', 'paczka.zip', '');
#endif
  if InstalujQgis then
    StronaPobierania.Add('{#QGIS_MSI_URL}', 'qgis.msi', '');
#ifndef ONLINE
  if not InstalujQgis then
    Exit;
#endif
  StronaPobierania.Show;
  try
    try
      StronaPobierania.Download;
    except
      if StronaPobierania.AbortedByUser then
        Log('Pobieranie przerwane')
      else
        SuppressibleMsgBox('Nie udało się pobrać plików: ' + GetExceptionMessage, mbCriticalError, MB_OK, IDOK);
      Result := False;
    end;
  finally
    StronaPobierania.Hide;
  end;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if (CurPageID = StronaQgis.ID) and not StronaQgis.Values[0] and not WizardSilent then
    Result := MsgBox('Bez QGIS program nie będzie działać. Kontynuować instalację bez QGIS?',
      mbConfirmation, MB_YESNO) = IDYES;
  { wywoływane także w trybie cichym }
  if CurPageID = wpReady then
    Result := Pobierz;
end;

#ifdef ONLINE
procedure Rozpakuj;
var
  Kod: Integer;
begin
  { tar.exe jest w Windows 10 od wersji 1803 i obsługuje zip }
  if not Exec(ExpandConstant('{sys}\tar.exe'),
              ExpandConstant('-xf "{tmp}\paczka.zip" -C "{app}" --strip-components 1'), '', SW_HIDE,
              ewWaitUntilTerminated, Kod) or (Kod <> 0) then
    RaiseException('Nie udało się rozpakować programu (tar, kod ' + IntToStr(Kod) + ').');
end;
#endif

procedure ZainstalujQgis;
var
  Kod: Integer;
  Czasownik: String;
begin
  WizardForm.StatusLabel.Caption := 'Instalowanie QGIS {#QGIS_WERSJA} (może potrwać kilkanaście minut)…';
  { przy instalacji tylko dla mnie instalator QGIS sam poprosi o uprawnienia administratora }
  if IsAdminInstallMode then Czasownik := '' else Czasownik := 'runas';
  if not ShellExec(Czasownik, 'msiexec.exe', ExpandConstant('/i "{tmp}\qgis.msi" /passive /norestart'), '',
                   SW_SHOW, ewWaitUntilTerminated, Kod) or ((Kod <> 0) and (Kod <> 3010)) then
    SuppressibleMsgBox('Nie udało się zainstalować QGIS (kod ' + IntToStr(Kod) + '). Zainstaluj go samodzielnie ' +
      'ze strony https://qgis.org/download/.', mbError, MB_OK, IDOK);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Tryb, Wariant: String;
begin
  if CurStep = ssPostInstall then
  begin
#ifdef ONLINE
    Rozpakuj;
    Wariant := 'online';
#else
    Wariant := 'offline';
#endif
    if IsAdminInstallMode then Tryb := 'system' else Tryb := 'user';
    SaveStringToFile(ExpandConstant('{app}\instalacja.json'),
      '{"tryb": "' + Tryb + '", "wariant": "' + Wariant + '"}' + #13#10, False);
    if InstalujQgis then
      ZainstalujQgis;
  end;
end;

{ --- deinstalacja: magazyn pobranych danych zawsze, ustawienia i profile po pytaniu --- }

procedure UsunKafle(const Folder: String);
var
  F: TFindRec;
begin
  if FindFirst(Folder + '\*_*.tif', F) then
  try
    repeat
      DeleteFile(Folder + '\' + F.Name);
    until not FindNext(F);
  finally
    FindClose(F);
  end;
  RemoveDir(Folder);
end;

{ te same pliki co magazyn.Magazyn.pliki() }
procedure UsunMagazyn(const Folder: String);
var
  K: String;
begin
  if not DirExists(Folder) then
    Exit;
  DeleteFile(Folder + '\pokrycie.json');
  DeleteFile(Folder + '\pokrycie.json.tmp');
  DeleteFile(Folder + '\polska.gpkg');
  DeleteFile(Folder + '\polska.gpkg-wal');
  DeleteFile(Folder + '\polska.gpkg-shm');
  DeleteFile(Folder + '\polska.gpkg-journal');
  K := Folder + '\topo_10k';
  DeleteFile(K + '.vrt');
  DeleteFile(K + '.vrt.aux.xml');
  UsunKafle(K);
  K := Folder + '\ortofotomapa_gugik';
  DeleteFile(K + '.vrt');
  DeleteFile(K + '.vrt.aux.xml');
  UsunKafle(K);
end;

{ folder magazynu z ustawień (zapis json.dump z wcięciem: jeden klucz w wierszu) }
function MagazynZUstawien(const Plik: String): String;
var
  Linie: TArrayOfString;
  I, P: Integer;
  S: String;
begin
  Result := '';
  if not LoadStringsFromFile(Plik, Linie) then
    Exit;
  for I := 0 to GetArrayLength(Linie) - 1 do
  begin
    S := Trim(Linie[I]);
    if Pos('"magazyn": "', S) = 1 then
    begin
      Delete(S, 1, Length('"magazyn": "'));
      P := Length(S);
      while (P > 0) and (S[P] <> '"') do
        P := P - 1;
      S := Copy(S, 1, P - 1);
      StringChangeEx(S, '\\', '\', True);
      Result := S;
    end;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Dane, Inny: String;
begin
  if CurUninstallStep <> usPostUninstall then
    Exit;
  { ten sam folder co zadanie.domyslny_magazyn() }
  Dane := ExpandConstant('{localappdata}\generator-map-pl');
  UsunMagazyn(Dane);
  Inny := MagazynZUstawien(Dane + '\ustawienia.json');
  if (Inny <> '') and (CompareText(Inny, Dane) <> 0) then
    UsunMagazyn(Inny);
  DelTree(Dane + '\aktualizacja', True, True, True);
  if not UninstallSilent and (FileExists(Dane + '\ustawienia.json') or FileExists(Dane + '\profile.json')) and
     (MsgBox('Usunąć też ustawienia programu i zapisane profile wydruków?', mbConfirmation,
             MB_YESNO or MB_DEFBUTTON2) = IDYES) then
  begin
    DeleteFile(Dane + '\ustawienia.json');
    DeleteFile(Dane + '\profile.json');
  end;
  RemoveDir(Dane);
end;
