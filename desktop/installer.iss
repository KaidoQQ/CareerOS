#define Product "CareerOS"
#ifndef BuildVersion
  #define BuildVersion "0.1.0"
#endif
[Setup]
AppId=CareerOS.Desktop
AppName={#Product}
AppVersion={#BuildVersion}
AppPublisher=CareerOS
AppPublisherURL=https://github.com/KaidoQQ/CareerOS
DefaultDirName={localappdata}\Programs\CareerOS
DisableDirPage=yes
InfoBeforeFile=..\PRIVACY.md
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
SetupIconFile=icons\icon.ico
UninstallDisplayIcon={app}\CareerOS.exe
OutputDir=out
OutputBaseFilename=CareerOS-{#BuildVersion}-windows-x64
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
CloseApplications=no
RestartApplications=no
UsePreviousTasks=no
[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked
Name: "startup"; Description: "{cm:AutoStart}"; Flags: unchecked
[CustomMessages]
english.AutoStart=Start CareerOS when I sign in
russian.AutoStart=Запускать CareerOS при входе в Windows
english.Busy=Close CareerOS and its MCP clients before continuing.
russian.Busy=Закройте CareerOS и его клиенты MCP перед продолжением.
english.Erase=Keep your data? Choose No only to open a separate permanent deletion prompt for
russian.Erase=Сохранить данные? Только если хотите удалить их навсегда, нажмите «Нет» и подтвердите удаление отдельно для
[Files]
#ifdef InterruptedWrite
Source: "icons\icon.ico"; DestDir: "{app}"; DestName: "acceptance-probe.ico"
Source: "icons\icon.png"; DestDir: "{app}\acceptance-probe.ico"; DestName: "impossible.png"
#else
#ifdef InterruptUpdate
Source: "icons\icon.ico"; DestName: "acceptance-probe.ico"; Flags: dontcopy
#else
Source: "out\CareerOS.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "out\WebView2Loader.dll"; DestDir: "{app}"; Flags: ignoreversion
Source: "out\runtime\*"; DestDir: "{app}\runtime"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "out\compliance\components.json"; DestDir: "{app}\compliance"; Flags: ignoreversion skipifsourcedoesntexist
Source: "out\compliance\THIRD_PARTY_NOTICES.txt"; DestDir: "{app}\compliance"; Flags: ignoreversion skipifsourcedoesntexist
#endif
#endif
[Icons]
Name: "{userprograms}\CareerOS"; Filename: "{app}\CareerOS.exe"
Name: "{userdesktop}\CareerOS"; Filename: "{app}\CareerOS.exe"; Tasks: desktopicon
[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "CareerOS"; ValueData: """{app}\CareerOS.exe"""; Tasks: startup; Flags: uninsdeletevalue
[Code]
#ifdef CancelSetup
function InitializeSetup(): Boolean;
begin
  Result := False;
end;
#endif
function CreateFile(Name: string; Access, Share, Security, Disposition, Flags, Template: LongWord): THandle;
  external 'CreateFileW@kernel32.dll stdcall';
function CloseHandle(H: THandle): Boolean;
  external 'CloseHandle@kernel32.dll stdcall';

function Busy(): Boolean;
var H: THandle; Path: string;
begin
  Path := ExpandConstant('{app}\runtime\runtime.exe');
  Result := False;
  if not FileExists(Path) then exit;
  H := CreateFile(Path, $C0000000, 0, 0, 3, 0, 0);
  Result := H = THandle(-1);
  if not Result then CloseHandle(H);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var Code: Integer; Runtime: String;
begin
  Result := '';
  if Busy() then begin
    Result := CustomMessage('Busy');
    exit;
  end;
  Runtime := ExpandConstant('{app}\runtime\runtime.exe');
#ifndef InterruptUpdate
#ifndef InterruptedWrite
  // E5 has no preflight command. Stage the incoming runtime before replacing any installed file.
  if FileExists(Runtime) and FileExists(ExpandConstant('{localappdata}\CareerOS\workspace\desktop.json'))
    and not FileExists(ExpandConstant('{app}\runtime\_internal\desktop\tauri.conf.json')) then begin
    ExtractTemporaryFiles('{app}\runtime\*');
    Runtime := ExpandConstant('{tmp}\') + '{app}\runtime\runtime.exe';
    if not FileExists(Runtime) then begin
      Result := 'Failed to stage upgrade tools.';
      exit;
    end;
  end;
#endif
#endif
  if FileExists(Runtime) and FileExists(ExpandConstant('{localappdata}\CareerOS\workspace\desktop.json')) then
    if not Exec(Runtime, '--prepare-upgrade {#BuildVersion}', '', SW_HIDE, ewWaitUntilTerminated, Code) or (Code <> 0) then
      Result := 'Cannot verify the workspace backup. Close CareerOS, check available space and review pending sends.';
#ifdef InterruptUpdate
  ExtractTemporaryFile('acceptance-probe.ico');
  Result := 'Simulated interruption during staging';
#endif
end;

function InitializeUninstall(): Boolean;
begin
  Result := not Busy();
  if not Result then SuppressibleMsgBox(CustomMessage('Busy'), mbError, MB_OK, IDOK);
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
var Code: Integer;
begin
  if (Step = usUninstall) and not UninstallSilent() and DirExists(ExpandConstant('{localappdata}\CareerOS')) then
    if MsgBox(CustomMessage('Erase') + #13#10 + ExpandConstant('{localappdata}\CareerOS'), mbConfirmation, MB_YESNO) = IDNO then
      if not Exec(ExpandConstant('{app}\runtime\runtime.exe'), '--erase-local-data', '', SW_HIDE, ewWaitUntilTerminated, Code) or (Code <> 0) then
        RaiseException(CustomMessage('Busy'));
end;
