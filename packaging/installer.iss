; Inno Setup script: build KeyfiatPro-Setup.exe
; Install Inno Setup (free), then: ISCC packaging\installer.iss
; Requires dist\KeyfiatPro from PyInstaller first.

#define AppName "KeyfiatPro"
#define AppVersion "1.0.0"
#define AppPublisher "Pouria"

[Setup]
AppId={{8F3A2C41-KEYF-IATP-RO00-000000000001}}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
OutputDir=..\dist-installer
OutputBaseFilename=KeyfiatPro-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"

[Files]
Source: "..\dist\KeyfiatPro\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\KeyfiatPro.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\KeyfiatPro.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\KeyfiatPro.exe"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent
