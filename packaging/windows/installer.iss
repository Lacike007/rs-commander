; Inštalátor Rsync Commandera pre Windows (Inno Setup 6). Spúšťa ho scripts\windows\package.ps1:
;   ISCC /DAppVersion=2.7 packaging\windows\installer.iss
; Inštaluje sa pre prihláseného používateľa bez práv správcu (dá sa prepnúť na „pre všetkých“).
#define AppName "Rsync Commander"
#ifndef AppVersion
  #define AppVersion "0.0"
#endif

[Setup]
AppId={{6B2F3D0A-4C1E-4E57-9A53-0D1C6E8B7A42}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Rsync Commander
AppPublisherURL=https://github.com/Lacike007/rsync-commander
DefaultDirName={autopf}\Rsync Commander
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\..\dist
OutputBaseFilename=rsync-commander-{#AppVersion}-windows-x64-setup
SetupIconFile=build\rsync-commander.ico
UninstallDisplayIcon={app}\Rsync Commander.exe
UninstallDisplayName={#AppName}
LicenseFile=..\..\LICENSE
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
; Bežiaci Rsync Commander pred inštaláciou zavrieť. Znova ho spustí len /RELAUNCH (aktualizácia z appky).
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "sk"; MessagesFile: "compiler:Languages\Slovak.isl"
Name: "cs"; MessagesFile: "compiler:Languages\Czech.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\..\build\windows\app\Rsync Commander\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Rsync Commander"; Filename: "{app}\Rsync Commander.exe"
Name: "{autodesktop}\Rsync Commander"; Filename: "{app}\Rsync Commander.exe"; Tasks: desktopicon

[Run]
; runasoriginaluser: appka sa po inštalácii spustí pod používateľom, nie pod správcom (inak by si dáta uložila inde).
Filename: "{app}\Rsync Commander.exe"; Description: "{cm:LaunchProgram,Rsync Commander}"; Flags: nowait postinstall skipifsilent runasoriginaluser
; Aktualizácia z appky (tichá inštalácia s /RELAUNCH): po inštalácii ju znova spustiť. Bez /RELAUNCH
; (napr. tichá inštalácia v skúškach) sa nespustí.
Filename: "{app}\Rsync Commander.exe"; Flags: nowait runasoriginaluser; Check: Relaunch

[Code]
function Relaunch: Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/RELAUNCH') = 0 then
      Result := True;
end;
