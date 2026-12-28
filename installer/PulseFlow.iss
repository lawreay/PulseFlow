#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif

[Setup]
AppId={{E6FDC13A-5C4D-4E78-9D84-8D2A2F0B1A10}
AppName=PulseFlow
AppVersion={#MyAppVersion}
AppVerName=PulseFlow {#MyAppVersion}
AppPublisher=Lawrence Phuka Chikapa
AppPublisherURL=https://lawreay.github.io/portfolio/
AppSupportURL=https://lawreay.github.io/portfolio/
DefaultDirName={localappdata}\Programs\PulseFlow
DefaultGroupName=PulseFlow
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
LicenseFile=..\docs\TERMS.txt
OutputDir=..\dist-installer
OutputBaseFilename=PulseFlow-Setup-{#MyAppVersion}
UninstallDisplayIcon={app}\PulseFlow.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "..\dist\PulseFlow\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\docs\PRIVACY.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\docs\TERMS.txt"; DestDir: "{app}\docs"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\PulseFlow"; Filename: "{app}\PulseFlow.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\PulseFlow"; Filename: "{app}\PulseFlow.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\PulseFlow.exe"; Description: "Launch PulseFlow"; Flags: nowait postinstall skipifsilent
