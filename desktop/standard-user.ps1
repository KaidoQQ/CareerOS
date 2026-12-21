param([string]$Other)
$ErrorActionPreference = 'Stop'
trap {
    [Console]::Error.WriteLine("Probe line $($_.InvocationInfo.ScriptLineNumber): $($_.Exception.Message)")
    exit 20
}
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
if ($identity.Name -notmatch '\\co[0-9a-f]{10}$') { exit 10 }
if ([Security.Principal.WindowsPrincipal]::new($identity).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { exit 11 }
# Secondary logon can inherit runneradmin's environment before first interactive logon.
# Anchor the paths in the profile registered by Windows for the actual process SID.
$key = "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\ProfileList\$($identity.User.Value)"
$profileDir = Get-ItemPropertyValue -LiteralPath $key -Name ProfileImagePath
$env:USERNAME = $identity.Name.Split('\')[-1]
if ($profileDir -ne "C:\Users\$env:USERNAME") { throw 'Unexpected disposable profile root' }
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
if (Get-Command python,node,chrome -ErrorAction SilentlyContinue) {exit 13}
$folder = "$env:LOCALAPPDATA\CareerOS\workspace"
if (Test-Path $folder) {exit 14}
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
    $info.Arguments += ' /LOG="' + $env:TEMP + '\probe.log"'
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $process = [Diagnostics.Process]::Start($info)
    if (!$process.WaitForExit(180000)) { throw 'Installer timed out' }
    return $process
}
$setup = Invoke-QuietInstaller "$PSScriptRoot\setup.exe"
if ($setup.ExitCode) {exit 16}
$app = "$env:LOCALAPPDATA\Programs\CareerOS"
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
$uninstall = Invoke-QuietInstaller "$app\unins000.exe"
if ($uninstall.ExitCode -or [IO.File]::Exists($runtime)) {
    if ([IO.File]::Exists("$env:TEMP\probe.log")) {
        [Console]::Error.WriteLine(([IO.File]::ReadAllText("$env:TEMP\probe.log") -split "\n" | Select-Object -Last 5) -join " ")
    }
    throw "Uninstall returned $($uninstall.ExitCode), runtime remains: $([IO.File]::Exists($runtime))"
}
if ((Get-TestDatabaseDigest) -ne $hash) {throw 'Retained database changed'}
exit 0
