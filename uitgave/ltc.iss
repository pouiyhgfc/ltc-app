; Installer voor de LTC-app en LTC Foto's. Zonder beheerdersrechten, in de map van de gebruiker zelf.
; Instellingen staan in %LOCALAPPDATA%\LTC-gegevens en blijven bij bijwerken en verwijderen staan.
#ifndef Versie
  #define Versie "0.0.0"
#endif
[Setup]
AppId={{6C1C1E0B-6E0E-4F0B-9B7E-1D6B3B2C9A41}
AppName=LTC-app
AppVersion={#Versie}
AppPublisher=LTC
AppPublisherURL=https://github.com/pouiyhgfc/ltc-app
DefaultDirName={localappdata}\Programs\LTC-app
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=..\bouw
OutputBaseFilename=LTC-Setup
SetupIconFile=..\static\ltc.ico
UninstallDisplayIcon={app}\static\ltc.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no

[Languages]
Name: "nl"; MessagesFile: "compiler:Languages\Dutch.isl"

[Tasks]
Name: "bureaublad"; Description: "Snelkoppelingen op het bureaublad"
Name: "telefoon"; Description: "Ik wil foto's van een Android-telefoon halen (haalt adb op bij Google, 8 MB; je gaat akkoord met hun voorwaarden)"; Flags: unchecked

[InstallDelete]
; oude code eerst weg, zodat er na een update niets van de vorige versie blijft liggen
Type: filesandordirs; Name: "{app}\kern"
Type: filesandordirs; Name: "{app}\acties"
Type: filesandordirs; Name: "{app}\static"
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\hulp"

[Files]
Source: "..\bouw\app\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{userprograms}\LTC Foto's"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\kijken.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\static\ltc.ico"; AppUserModelID: "LTC.Fotos.2"
Name: "{userprograms}\LTC-app"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\start.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\static\ltc.ico"; AppUserModelID: "LTC.App.2"
Name: "{userdesktop}\LTC Foto's"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\kijken.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\static\ltc.ico"; AppUserModelID: "LTC.Fotos.2"; Tasks: bureaublad
Name: "{userdesktop}\LTC-app"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\start.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\static\ltc.ico"; AppUserModelID: "LTC.App.2"; Tasks: bureaublad

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\instellen.py"" --map ""{code:Fotomap}"""; Flags: waituntilterminated; StatusMsg: "Instellingen maken..."; Check: EersteKeer
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\instellen.py"" --adb"; Flags: waituntilterminated; StatusMsg: "adb ophalen bij Google..."; Tasks: telefoon
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\kijken.pyw"""; Description: "LTC Foto's openen"; Flags: nowait postinstall skipifsilent
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\kijken.pyw"""; Flags: nowait; Check: Weer('fotos')
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\start.pyw"""; Flags: nowait; Check: Weer('app')

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
var
  Pagina: TInputDirWizardPage;

function EersteKeer: Boolean;
begin
  Result := not FileExists(ExpandConstant('{localappdata}\LTC-gegevens\config.json'));
end;

function Weer(Naam: String): Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:START|}') = Naam);
end;

function Fotomap(Param: String): String;
begin
  Result := RemoveBackslashUnlessRoot(Pagina.Values[0]);
end;

procedure InitializeWizard;
var
  Map: String;
begin
  Pagina := CreateInputDirPage(wpWelcome, 'Waar staan je foto''s?', 'Kies de map die LTC Foto''s moet laten zien.',
    'Alle mappen daarbinnen doen mee. Er wordt nu niets verplaatst of veranderd.', False, '');
  Pagina.Add('');
  Pagina.Values[0] := ExpandConstant('{param:FOTOS|}');
  if Pagina.Values[0] = '' then
    if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders', 'My Pictures', Map) and DirExists(Map) then
      Pagina.Values[0] := Map                              { ook goed als Afbeeldingen in OneDrive staat }
    else
      Pagina.Values[0] := ExpandConstant('{%USERPROFILE}\Pictures');
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := (PageID = Pagina.ID) and not EersteKeer;
end;
