; Inno Setup-script: maakt LiveOndertitels-Setup-<versie>.exe (installeert per gebruiker, zonder beheerdersrechten)
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
#define AppName "Live Ondertitels"

[Setup]
AppId={{B5B1E0C2-7A53-4C7B-9D4B-2F6D1C0A9E31}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppName}
DefaultDirName={autopf}\Live Ondertitels
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\installer
OutputBaseFilename=LiveOndertitels-Setup-{#AppVersion}
SetupIconFile=..\icon.ico
UninstallDisplayIcon={app}\LiveOndertitels.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\LICENSE

[Languages]
Name: "dutch"; MessagesFile: "compiler:Languages\Dutch.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\LiveOndertitels\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Live Ondertitels"; Filename: "{app}\LiveOndertitels.exe"
Name: "{autodesktop}\Live Ondertitels"; Filename: "{app}\LiveOndertitels.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\LiveOndertitels.exe"; Description: "{cm:LaunchProgram,Live Ondertitels}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; gedownloade modellen en instellingen ook opruimen
Type: filesandordirs; Name: "{localappdata}\LiveOndertitels"
Type: filesandordirs; Name: "{userappdata}\LiveOndertitels"
