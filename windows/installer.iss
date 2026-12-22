[Setup]
AppId={{6F1C2A8E-5B7D-4E0B-9C3A-52D0A7E4B911}
AppName=Rebuilt
AppVersion={#Version}
AppPublisher=Rohit-1123
AppPublisherURL=https://github.com/Rohit-1123/Rebuilt
; Per user, so no administrator rights are needed.
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\Rebuilt
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
OutputDir=..\dist
OutputBaseFilename=Rebuilt-Setup-{#Version}
SetupIconFile=rebuilt.ico
UninstallDisplayIcon={app}\windows\rebuilt.ico
Compression=lzma2/normal
SolidCompression=yes
LZMANumBlockThreads=2
WizardStyle=modern

[Tasks]
Name: desktopicon; Description: "Create a desktop shortcut"

[Files]
Source: "..\dist\app\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[UninstallDelete]
; Caches written while running. User data lives in {localappdata}\Rebuilt and is kept.
Type: filesandordirs; Name: "{app}\api"
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\web"
Type: dirifempty; Name: "{app}"

[Icons]
Name: "{autoprograms}\Rebuilt"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy RemoteSigned -WindowStyle Hidden -File ""{app}\windows\launch.ps1"""; WorkingDir: "{app}"; IconFilename: "{app}\windows\rebuilt.ico"
Name: "{autoprograms}\Restore a Rebuilt backup"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -STA -ExecutionPolicy RemoteSigned -WindowStyle Hidden -File ""{app}\windows\restore.ps1"""; WorkingDir: "{app}"; IconFilename: "{app}\windows\rebuilt.ico"
Name: "{autodesktop}\Rebuilt"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy RemoteSigned -WindowStyle Hidden -File ""{app}\windows\launch.ps1"""; WorkingDir: "{app}"; IconFilename: "{app}\windows\rebuilt.ico"; Tasks: desktopicon

[Run]
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy RemoteSigned -WindowStyle Hidden -File ""{app}\windows\launch.ps1"""; Description: "Open Rebuilt"; Flags: postinstall nowait skipifsilent
