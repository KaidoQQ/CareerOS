param([string]$Other)
$ErrorActionPreference = 'Stop'
trap {
    [Console]::Error.WriteLine("Probe line $($_.InvocationInfo.ScriptLineNumber): $($_.Exception.Message)")
    exit 20
}
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
if ($identity.Name -notmatch '\\co[0-9a-f]{10}$') { exit 10 }
if ([Security.Principal.WindowsPrincipal]::new($identity).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { exit 11 }
$env:LOCALAPPDATA = [Environment]::GetFolderPath('LocalApplicationData')
$env:USERPROFILE = [Environment]::GetFolderPath('UserProfile')
$env:APPDATA = [Environment]::GetFolderPath('ApplicationData')
$env:TEMP = $env:TMP = Join-Path $env:LOCALAPPDATA 'Temp'
New-Item -ItemType Directory -Force -Path $env:TEMP | Out-Null
if (!$env:LOCALAPPDATA.StartsWith([Environment]::GetFolderPath('UserProfile') + '\')) {exit 12}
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
$hash = (Get-FileHash "$folder\jobs.sqlite3").Hash
$uninstall = Invoke-QuietInstaller "$app\unins000.exe"
if ($uninstall.ExitCode -or (Get-FileHash "$folder\jobs.sqlite3").Hash -ne $hash) {exit 19}
exit 0
