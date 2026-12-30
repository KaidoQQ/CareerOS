#define Product "CareerOS"
#ifndef BuildVersion
  #define BuildVersion "0.1.0"
#endif
#ifdef BetaNumber
  #define DisplayVersion BuildVersion + "-beta." + BetaNumber
  #define PackageVersion DisplayVersion
#else
  #define BetaNumber "0"
  #define PackageVersion BuildVersion
  #ifdef ClosedBeta
    #define DisplayVersion BuildVersion + "-beta.1"
  #else
    #define DisplayVersion BuildVersion
  #endif
#endif
[Setup]
AppId=CareerOS.Desktop
AppName={#Product}
AppVersion={#DisplayVersion}
VersionInfoVersion={#BuildVersion}.{#BetaNumber}
VersionInfoTextVersion={#DisplayVersion}
VersionInfoProductVersion={#BuildVersion}.{#BetaNumber}
VersionInfoProductTextVersion={#DisplayVersion}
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
OutputBaseFilename=CareerOS-{#PackageVersion}-windows-x64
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
english.RuntimeNeeded=Install or repair Microsoft Visual C++ v14 Redistributable (x64, 14.38.33126 or later), then retry setup.
russian.RuntimeNeeded=Установите или восстановите Microsoft Visual C++ v14 Redistributable (x64, 14.38.33126 или новее), затем повторите установку.
english.AutoStart=Start CareerOS when I sign in
russian.AutoStart=Запускать CareerOS при входе в Windows
english.Busy=Close CareerOS and its MCP clients before continuing.
russian.Busy=Закройте CareerOS и его клиенты MCP перед продолжением.
english.RetryLock=Finish any active tasks and close CareerOS, including its tray window. If connected, disconnect the CareerOS MCP server in your agent. Then click Retry.
russian.RetryLock=Дождитесь завершения задач и закройте CareerOS, в том числе в трее. Если подключён MCP, отключите сервер CareerOS в вашем агенте. Затем нажмите «Повторить».
english.McpLock=Disconnect the CareerOS MCP server in this client after active tasks finish. If the connection persists, exit the client. Then click Retry.
russian.McpLock=Дождитесь завершения задач и отключите MCP-сервер CareerOS в этом клиенте. Если подключение осталось, выйдите из клиента. Затем нажмите «Повторить».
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
[Run]
Filename: "{app}\CareerOS.exe"; Flags: postinstall nowait skipifsilent unchecked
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

function RuntimeReady(Name: String): Boolean;
var MS, LS: Cardinal;
begin
  Result := False;
#ifdef MissingRuntime
  Name := 'CareerOS-absent-fixture.dll';
#endif
  if not GetVersionNumbers(ExpandConstant('{sys}\') + Name, MS, LS) then exit;
#ifdef OldRuntime
  MS := (14 shl 16) + 38;
  LS := 0;
#endif
  Result := ((MS shr 16) = 14) and
    (((MS and 65535) > 38) or (((MS and 65535) = 38) and ((LS shr 16) >= 33126)));
end;

// WMI is advisory only. Never pass process arguments to UI, logs or a shell.
function LockHint(): String;
var
  Locator, Service, Processes, Proc, Parents, Client: Variant;
  I, ParentPid, RuntimePid: Integer;
  Cmd, Path, Names, ParentName: String;
begin
  Result := CustomMessage('RetryLock');
  try
    Locator := CreateOleObject('WbemScripting.SWbemLocator');
    Service := Locator.ConnectServer('.', 'root\CIMV2');
    Processes := Service.ExecQuery('SELECT ExecutablePath,CommandLine,ProcessId,ParentProcessId FROM Win32_Process WHERE Name=''runtime.exe'' AND ExecutablePath IS NOT NULL AND CommandLine IS NOT NULL');
    Path := ExpandConstant('{app}\runtime\runtime.exe');
    Names := '';
    for I := 0 to Processes.Count - 1 do begin
      Proc := Processes.ItemIndex(I);
      if CompareText(Proc.ExecutablePath, Path) = 0 then begin
        Cmd := Proc.CommandLine;
        if (Pos(' --mcp ', Cmd + ' ') > 0) or (Pos(' --mcp-read-only ', Cmd + ' ') > 0) then begin
          ParentName := 'MCP';
          ParentPid := Proc.ParentProcessId;
          RuntimePid := Proc.ProcessId;
          Parents := Service.ExecQuery('SELECT Name FROM Win32_Process WHERE ProcessId=' + IntToStr(ParentPid));
          if Parents.Count = 1 then begin
            Client := Parents.ItemIndex(0);
            ParentName := Client.Name;
          end;
          Names := Names + ParentName + ' (MCP PID ' + IntToStr(RuntimePid) + ')' + #13#10;
        end;
      end;
    end;
    if Names <> '' then Result := Names + #13#10 + CustomMessage('McpLock');
  except
    Log('Process details unavailable. Using generic lock instructions.');
  end;
end;

function WaitForUnlock(Silent: Boolean): Boolean;
begin
  Result := False;
  while Busy() do begin
    if Silent then exit;
    if SuppressibleMsgBox(LockHint(), mbInformation, MB_RETRYCANCEL, IDCANCEL) <> IDRETRY then exit;
  end;
  Result := True;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var Code: Integer; Runtime, Target: String; MS, LS: Cardinal;
begin
  Result := '';
  if not RuntimeReady('vcruntime140.dll') or not RuntimeReady('vcruntime140_1.dll') then begin
    Result := CustomMessage('RuntimeNeeded') + #13#10 + 'https://aka.ms/vc14/vc_redist.x64.exe';
    Log(Result);
    exit;
  end;
  if not WaitForUnlock(WizardSilent) then begin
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
  Target := '{#PackageVersion}';
  // Older runtimes accept numeric versions only. Full beta runtimes carry the iteration in LS.
  if FileExists(Runtime) and FileExists(ExpandConstant('{localappdata}\CareerOS\workspace\desktop.json')) then begin
    if not GetVersionNumbers(Runtime, MS, LS) then begin
      Result := 'Cannot determine installed runtime version.';
      exit;
    end;
    if (LS and $FFFF) = 0 then Target := '{#BuildVersion}';
    if not Exec(Runtime, '--prepare-upgrade ' + Target, '', SW_HIDE, ewWaitUntilTerminated, Code) or (Code <> 0) then
      Result := 'Cannot verify the workspace backup. Close CareerOS, check available space and review pending sends.';
  end;
#ifdef InterruptUpdate
  ExtractTemporaryFile('acceptance-probe.ico');
  Result := 'Simulated interruption during staging';
#endif
end;

function InitializeUninstall(): Boolean;
begin
  Result := WaitForUnlock(UninstallSilent);
end;

// Only retire the exact application-local DLL names from the previous package.
procedure RemoveLegacyLibrary(Name: String);
var Target: String;
begin
  Target := ExpandConstant('{app}\runtime\_internal\') + Name;
  if FileExists(Target) and not DeleteFile(Target) then
    RaiseException('Cannot retire previous runtime file: ' + Name);
end;

procedure CurStepChanged(Step: TSetupStep);
begin
  if Step <> ssPostInstall then exit;
  RemoveLegacyLibrary('VCRUNTIME140.dll');
  RemoveLegacyLibrary('VCRUNTIME140_1.dll');
  RemoveLegacyLibrary('api-ms-win-core-console-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-datetime-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-debug-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-errorhandling-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-fibers-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-fibers-l1-1-1.dll');
  RemoveLegacyLibrary('api-ms-win-core-file-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-file-l1-2-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-file-l2-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-handle-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-heap-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-interlocked-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-kernel32-legacy-l1-1-1.dll');
  RemoveLegacyLibrary('api-ms-win-core-libraryloader-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-localization-l1-2-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-memory-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-namedpipe-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-processenvironment-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-processthreads-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-processthreads-l1-1-1.dll');
  RemoveLegacyLibrary('api-ms-win-core-profile-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-rtlsupport-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-string-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-synch-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-synch-l1-2-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-sysinfo-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-sysinfo-l1-2-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-timezone-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-core-util-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-crt-conio-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-crt-convert-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-crt-environment-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-crt-filesystem-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-crt-heap-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-crt-locale-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-crt-math-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-crt-process-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-crt-runtime-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-crt-stdio-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-crt-string-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-crt-time-l1-1-0.dll');
  RemoveLegacyLibrary('api-ms-win-crt-utility-l1-1-0.dll');
  RemoveLegacyLibrary('ucrtbase.dll');
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
var Code: Integer;
begin
  if (Step = usUninstall) and not UninstallSilent() and DirExists(ExpandConstant('{localappdata}\CareerOS')) then
    if MsgBox(CustomMessage('Erase') + #13#10 + ExpandConstant('{localappdata}\CareerOS'), mbConfirmation, MB_YESNO) = IDNO then
      if not Exec(ExpandConstant('{app}\runtime\runtime.exe'), '--erase-local-data', '', SW_HIDE, ewWaitUntilTerminated, Code) or (Code <> 0) then
        RaiseException(CustomMessage('Busy'));
end;
