; Inno Setup script for Trainer Session Timer.
; Built by build.ps1 (which passes the version in). Installs per user, so no administrator
; rights are needed. User data in %APPDATA%\TrainerSessionTimer is not removed on uninstall.

#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif

#define MyAppName "Trainer Session Timer"
#define MyAppExe "TrainerSessionTimer.exe"

[Setup]
AppId={{6F1B0C5E-2D4A-4B8E-9C3F-7A1D2E5B9C10}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppName}
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=Output
OutputBaseFilename=TrainerSessionTimer-Setup-{#MyAppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayName={#MyAppName}
UninstallDisplayIcon={app}\{#MyAppExe}

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\TrainerSessionTimer\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\samples\Sample_Training_Schedule.xlsx"; DestDir: "{app}\samples"; Flags: ignoreversion
Source: "..\samples\Sample_Training_Schedule.docx"; DestDir: "{app}\samples"; Flags: ignoreversion
Source: "..\samples\Sample_AI_Workshop_Schedule.xlsx"; DestDir: "{app}\samples"; Flags: ignoreversion
Source: "..\samples\Sample_Quick_Alarm_Test.xlsx"; DestDir: "{app}\samples"; Flags: ignoreversion
Source: "..\samples\Blank_Tracking_Workbook.xlsx"; DestDir: "{app}\samples"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Run]
; Normal install: offer to start the app at the end.
Filename: "{app}\{#MyAppExe}"; Description: "Start {#MyAppName}"; Flags: nowait postinstall skipifsilent
; Update from inside the app (silent install): start the new version again.
Filename: "{app}\{#MyAppExe}"; Flags: nowait skipifnotsilent runasoriginaluser
