param([string]$Other, [switch]$CleanVM)
$ErrorActionPreference = 'Stop'
trap {
    [Console]::Error.WriteLine("Probe line $($_.InvocationInfo.ScriptLineNumber): $($_.Exception.Message)")
    exit 20
}
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
if ($CleanVM) {
    if ($Other -or !(Test-Path "$PSScriptRoot\setup.exe")) { exit 10 }
    if (Get-Command python,node,cargo,rustc,npm,cl,py -ErrorAction SilentlyContinue) {
        throw 'Use a fresh disposable VM without development tools or Python execution aliases'
    }
} elseif ($identity.Name -notmatch '\\co[0-9a-f]{10}$') { exit 10 }
if ([Security.Principal.WindowsPrincipal]::new($identity).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { exit 11 }
# Secondary logon can inherit runneradmin's environment before first interactive logon.
# Anchor the paths in the profile registered by Windows for the actual process SID.
$key = "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\ProfileList\$($identity.User.Value)"
$profileDir = Get-ItemPropertyValue -LiteralPath $key -Name ProfileImagePath
$env:USERNAME = $identity.Name.Split('\')[-1]
if (!$CleanVM -and $profileDir -ne "C:\Users\$env:USERNAME") { throw 'Unexpected disposable profile root' }
if ($CleanVM -and $profileDir -ne $env:USERPROFILE) { throw 'Profile mismatch' }
$env:USERPROFILE = $profileDir
$env:HOMEDRIVE = 'C:'
$env:HOMEPATH = "\Users\$env:USERNAME"
$env:LOCALAPPDATA = "$profileDir\AppData\Local"
$env:APPDATA = "$profileDir\AppData\Roaming"
$env:TEMP = "$env:LOCALAPPDATA\Temp"
$env:TMP = $env:TEMP
foreach ($dir in $env:APPDATA,$env:TEMP) {
    [IO.Directory]::CreateDirectory($dir) | Out-Null
}
$env:PATH = "$env:SystemRoot\System32"
if (Get-Command python,node,chrome,cargo,rustc,npm,cl,py -ErrorAction SilentlyContinue) {exit 13}
$webview = @("${env:ProgramFiles(x86)}", "$env:ProgramFiles", "$env:LOCALAPPDATA") |
    ForEach-Object { Get-Item -Path "$_\Microsoft\EdgeWebView\Application\*\msedgewebview2.exe" -ErrorAction SilentlyContinue }
if (!$webview) { throw 'Microsoft Edge WebView2 Runtime is required for the desktop shell' }
$folder = "$env:LOCALAPPDATA\CareerOS\workspace"
if ((Test-Path "$env:LOCALAPPDATA\CareerOS") -or (Test-Path "$env:LOCALAPPDATA\Programs\CareerOS") -or
    (Test-Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\CareerOS.Desktop_is1')) {exit 14}
$app = "$env:LOCALAPPDATA\Programs\CareerOS " + [char]0x0422 + [char]0x0435 + [char]0x0441 + [char]0x0442
if (Test-Path $app) {exit 14}
if ($Other) {
    try {
        $stream = [IO.File]::OpenRead("C:\Users\$Other\AppData\Local\CareerOS\workspace\jobs.sqlite3")
        $stream.Close()
        exit 15
    } catch [UnauthorizedAccessException] {
        # The previous test user's retained database must remain inaccessible.
    }
}
function Invoke-QuietInstaller([string]$Path) {
    $info = [Diagnostics.ProcessStartInfo]::new($Path, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-')
    $info.WorkingDirectory = $env:TEMP
    if ([IO.Path]::GetFileName($Path) -eq 'setup.exe') {
        $info.Arguments += ' /DIR="' + $app + '"'
    }
    $info.Arguments += ' /LOG="' + $env:TEMP + '\probe.log"'
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $process = [Diagnostics.Process]::Start($info)
    if (!$process.WaitForExit(180000)) { throw 'Installer timed out' }
    return $process
}
$setup = Invoke-QuietInstaller "$PSScriptRoot\setup.exe"
if ($setup.ExitCode) {exit 16}
if (!(Test-Path "$app\CareerOS.exe")) {throw 'Missing shell in Unicode install path'}
$runtime = "$app\runtime\runtime.exe"
& $runtime --doctor
if ($LASTEXITCODE) {exit 17}
& $runtime --new
if ($LASTEXITCODE -or !(Test-Path "$folder\jobs.sqlite3")) {exit 18}
function Get-TestDatabaseDigest {
    $sha = [Security.Cryptography.SHA256]::Create()
    $stream = [IO.File]::OpenRead("$folder\jobs.sqlite3")
    try { return [Convert]::ToBase64String($sha.ComputeHash($stream)) }
    finally { $stream.Dispose(); $sha.Dispose() }
}
$hash = Get-TestDatabaseDigest
# Match the installer's exclusive-open check after exiting the packaged interpreter.
$deadline = [DateTime]::UtcNow.AddSeconds(30)
while ($true) {
    try {
        $handle = [IO.File]::Open($runtime, 'Open', 'ReadWrite', 'None')
        $handle.Dispose()
        break
    } catch {
        if ([DateTime]::UtcNow -gt $deadline) { throw }
        [Threading.Thread]::Sleep(250)
    }
}
$upgrade = Invoke-QuietInstaller "$PSScriptRoot\setup.exe"
if ($upgrade.ExitCode -or (Get-TestDatabaseDigest) -ne $hash) {throw 'Upgrade failed or changed data'}
$uninstall = Invoke-QuietInstaller "$app\unins000.exe"
if ($uninstall.ExitCode -or [IO.File]::Exists($runtime)) {
    if ([IO.File]::Exists("$env:TEMP\probe.log")) {
        [Console]::Error.WriteLine(([IO.File]::ReadAllText("$env:TEMP\probe.log") -split "\n" | Select-Object -Last 5) -join " ")
    }
    throw "Uninstall returned $($uninstall.ExitCode), runtime remains: $([IO.File]::Exists($runtime))"
}
if ((Get-TestDatabaseDigest) -ne $hash) {throw 'Retained database changed'}
$again = Invoke-QuietInstaller "$PSScriptRoot\setup.exe"
if ($again.ExitCode -or !(Test-Path $runtime) -or (Get-TestDatabaseDigest) -ne $hash) {throw 'Reinstall failed'}
Write-Host 'Standard account passed install, doctor, workspace, upgrade, uninstall and reinstall.'
exit 0
