; The installer, for one user and without administrator rights. Build both programs first, then: ISCC /DVersion=1.2.3 scripts\installer.iss
[Setup]
; Never change it: a new version finds the old one by it.
AppId={{B936C47D-019C-4482-A24D-8054EC79CC48}
AppName=Blood.Archive
AppVersion={#Version}
AppPublisher=dyeabel
AppPublisherURL=https://github.com/dyeabel/Blood.Archive
VersionInfoVersion={#Version}
PrivilegesRequired=lowest
DefaultDirName={autopf}\Blood.Archive
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
MinVersion=10.0
WizardStyle=modern
SetupIconFile=..\window\icon.ico
UninstallDisplayIcon={app}\blood-archive-desktop.exe
OutputDir=..\out
OutputBaseFilename=Blood.Archive-v{#Version}-windows-x64-setup

[Tasks]
; What the user turned off or deleted since the last version stays so: checkedonce leaves a task alone that was done before.
Name: desktop; Description: "Create a desktop shortcut"; Flags: checkedonce
Name: explorer; Description: "Add Blood.Archive to the right-click menu of Explorer and to Open with"; Flags: unchecked checkedonce

[Files]
Source: "..\blood-archive-desktop.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\blood-archive.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Blood.Archive"; Filename: "{app}\blood-archive-desktop.exe"
Name: "{autodesktop}\Blood.Archive"; Filename: "{app}\blood-archive-desktop.exe"; Tasks: desktop

[Run]
Filename: "{app}\blood-archive-desktop.exe"; Parameters: "--register"; Tasks: explorer
Filename: "{app}\blood-archive-desktop.exe"; Description: "Start Blood.Archive"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "{app}\blood-archive-desktop.exe"; Parameters: "--unregister"; RunOnceId: "unregister"

[Code]
{ Windows does not let a running program be changed or deleted. }
function IsRunning(Exe: String): Boolean;
begin
  Result := False;
  if not FileExists(Exe) then Exit;
  try
    TFileStream.Create(Exe, fmOpenReadWrite or fmShareExclusive).Free;
  except
    Result := True;
  end;
end;

function InitializeUninstall: Boolean;
begin
  Result := True;
  while Result and (IsRunning(ExpandConstant('{app}\blood-archive-desktop.exe')) or IsRunning(ExpandConstant('{app}\blood-archive.exe'))) do
    Result := SuppressibleMsgBox('Blood.Archive is running. Close it and try again.', mbError, MB_RETRYCANCEL, IDCANCEL) = IDRETRY;
end;
