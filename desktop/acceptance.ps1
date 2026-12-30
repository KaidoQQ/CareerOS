# Run only on a fresh, disposable Windows runner. Never uninstall a developer's copy.
param([ValidatePattern('^[0-9]+[.][0-9]+[.][0-9]+(-beta[.][1-9][0-9]{0,4})?$')][string]$TargetVersion='0.1.0')
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted') { throw 'Requires hosted Windows runner' }
$compiler = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (Test-Path "$PSScriptRoot/out/compliance/components.json") {
    $inventory = Get-Content "$PSScriptRoot/out/compliance/components.json" -Raw | ConvertFrom-Json
    $engine = @($inventory.components.PSObject.Properties.Name | Where-Object { $_ -match '^Inno Setup@\d+\.\d+\.\d+' })
    if ($engine.Count -ne 1) {throw 'Cannot determine Inno Setup version'}
    Write-Host "Compiler identity: $engine"
}
$app = "$env:LOCALAPPDATA\Programs\CareerOS"
$data = "$env:LOCALAPPDATA\CareerOS"
if ((Test-Path $app) -or (Test-Path $data)) { throw 'Nonempty runner' }
function Invoke-SetupCheck([string]$Path) {
    $result = Start-Process -FilePath $Path -WindowStyle Hidden -Wait -PassThru -ArgumentList '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-'
    if ($result.ExitCode -ne 0) { throw "Setup failed $($result.ExitCode)" }
}
foreach ($version in '0.0.9',$TargetVersion) {
    $flags = @()
    $display = $version
    $baseVersion = $version
    $revision = '0'
    if ($version -match '^(.+)-beta[.]([0-9]+)$') {
        $baseVersion = $Matches[1]
        $revision = $Matches[2]
        $flags += "/DBetaNumber=$revision"
    }
    if ($env:CAREEROS_BETA_ONE -eq 'true' -and $version -eq $TargetVersion) {
        if ($version -ne '0.1.0') { throw 'Unexpected beta base version' }
        $flags += '/DClosedBeta'
        $display = "$version-beta.1"
    }
    & $compiler /Qp @flags "/DBuildVersion=$baseVersion" "$PSScriptRoot\installer.iss"
    if ($LASTEXITCODE) {throw 'ISCC failed'}
    $setup = "$PSScriptRoot\out\CareerOS-$version-windows-x64.exe"
    $info = (Get-Item -LiteralPath $setup).VersionInfo
    $numeric = "$($info.FileMajorPart).$($info.FileMinorPart).$($info.FileBuildPart).$($info.FilePrivatePart)"
    if ($info.FileVersion.Trim() -cne $display -or $numeric -cne "$baseVersion.$revision" -or
        $info.ProductVersion.Trim() -cne $display -or $info.ProductName.Trim() -cne 'CareerOS') {
        throw "Unexpected installer version resource for $version"
    }
    Write-Host "Installer FileVersion $version ($numeric)"
    if ($version -eq $TargetVersion) {
        # Silent upgrades must fail before modifying the installation and succeed once released.
        $locked = [IO.File]::Open("$app\runtime\runtime.exe", 'Open', 'Read', 'None')
        try {
            $blocked = Start-Process -FilePath $setup -WindowStyle Hidden -PassThru -ArgumentList '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-'
            if (!$blocked.WaitForExit(60000) -or $blocked.ExitCode -ne 7) { throw 'Expected PrepareToInstall lock failure' }
            if ((Get-FileHash $db).Hash -ne $before) { throw 'Blocked upgrade modified database' }
        } finally { $locked.Dispose() }
        Copy-Item "$env:windir\System32\vcruntime140.dll" "$app\runtime\_internal\vcruntime140.dll"
        Copy-Item "$env:windir\System32\ucrtbase.dll" "$app\runtime\_internal\ucrtbase.dll"
        # The previous public test package did not include a version file or upgrade command.
        Rename-Item -LiteralPath "$app\runtime\_internal\desktop\tauri.conf.json" -NewName "legacy.config"
    }
    Invoke-SetupCheck $setup
    if ($version -eq '0.0.9' -and (Test-Path "$PSScriptRoot/out/compliance/components.json")) {
        python -m desktop.inventory verify --installed $app
        if ($LASTEXITCODE) {throw 'Installed payload differs from the inventory'}
    }
    if (!(Test-Path "$app\CareerOS.exe")) { throw 'Missing executable' }
    if ($version -eq '0.0.9') {
        & "$app\runtime\runtime.exe" --new
        if ($LASTEXITCODE) { throw 'Workspace failed' }
        $db = "$data\workspace\jobs.sqlite3"
        $before = (Get-FileHash $db).Hash
        $exeHash = (Get-FileHash "$app\CareerOS.exe").Hash
        foreach ($mode in 'CancelSetup','InterruptUpdate','InterruptedWrite','MissingRuntime','OldRuntime') {
            & $compiler /Qp "/D$mode" /DBuildVersion=65535.0.0 "$PSScriptRoot\installer.iss"
            if ($LASTEXITCODE) {throw 'Failed to build fault fixture'}
            $test = Start-Process -FilePath "$PSScriptRoot\out\CareerOS-65535.0.0-windows-x64.exe" -WindowStyle Hidden -Wait -PassThru -ArgumentList '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-'
            Write-Host "Fixture $mode exited with $($test.ExitCode)"
            if ($mode -in 'MissingRuntime','OldRuntime' -and $test.ExitCode -ne 7) {
                throw "Expected prerequisite rejection for $mode, got $($test.ExitCode)"
            }
            if ((Test-Path "$app\acceptance-probe.ico") -or !$test.ExitCode -or (Get-FileHash $db).Hash -ne $before -or (Get-FileHash "$app\CareerOS.exe").Hash -ne $exeHash) {
                throw "Rollback failed for $mode (exit $($test.ExitCode))"
            }
        }
    }
}
if (Get-ChildItem "$app\runtime\_internal" -Recurse -File -Include 'api-ms-win-*.dll','ucrtbase.dll','vcruntime140.dll','vcruntime140_1.dll') {
    throw 'Application-local system runtime found after upgrade'
}
if (Test-Path "$app\runtime\_internal\desktop\legacy.config") {
    Remove-Item -LiteralPath "$app\runtime\_internal\desktop\legacy.config"
}
if (!(Test-Path "$data\workspace\upgrade.json")) {throw 'No verified upgrade checkpoint'}
if ((Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -ErrorAction SilentlyContinue).CareerOS) {throw 'Unexpected auto-start'}
if (!(Test-Path "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\CareerOS.lnk")) { throw 'No shortcut' }
if ((Get-FileHash $db).Hash -ne $before) {throw 'Database changed during upgrade'}
& "$app\runtime\runtime.exe" --check-forms
if ($LASTEXITCODE) {throw 'Offline form failed'}
python -m tests.desktop_runtime "$app\runtime\runtime.exe"
if ($LASTEXITCODE) {throw 'Runtime smoke failed'}
python -m tests.desktop_upgrade "$app\runtime\runtime.exe"
if ($LASTEXITCODE) {throw 'Legacy import and recovery failed'}
python -m tests.installed_shell "$app\CareerOS.exe"
if ($LASTEXITCODE) {throw 'Installed shell failed'}
Invoke-SetupCheck "$app\unins000.exe"
if ((Test-Path "$app\CareerOS.exe") -or (Get-FileHash $db).Hash -ne $before) {throw 'Unsafe uninstall'}
Invoke-SetupCheck $setup
& "$app\runtime\runtime.exe" --doctor
if ($LASTEXITCODE -or (Get-FileHash $db).Hash -ne $before) {throw 'Reinstall failed'}
Invoke-SetupCheck "$app\unins000.exe"
