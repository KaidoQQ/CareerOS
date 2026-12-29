# Stage a disposable VM test kit. Never run the installer on the host.
param(
    [Parameter(Mandatory)][string]$Artifact,
    [Parameter(Mandatory)][string]$Destination
)
$ErrorActionPreference = 'Stop'
$manifest = Get-Content -LiteralPath (Join-Path $Artifact 'preview.json') -Raw | ConvertFrom-Json
$version = (Get-Content -LiteralPath "$PSScriptRoot/tauri.conf.json" -Raw | ConvertFrom-Json).version
if ($version -notmatch '^\d+\.\d+\.\d+$' -or
    $manifest.file -cne "CareerOS-$version-windows-x64.exe" -or
    $manifest.purpose -cne 'unsigned-test-only' -or
    $manifest.source -cnotmatch '^https://github\.com/KaidoQQ/CareerOS/tree/([a-f0-9]{40})$') {
    throw 'Unexpected installer manifest'
}
$commit = $Matches[1]
$probe = 'desktop/standard-user.ps1'
git -C "$PSScriptRoot/.." diff --quiet $commit -- $probe desktop/installer.iss desktop/tauri.conf.json
if ($LASTEXITCODE) {throw 'Use the checkout that produced the installer'}
$exe = Get-Item -LiteralPath (Join-Path $Artifact $manifest.file)
$hash = (Get-FileHash -LiteralPath $exe.FullName -Algorithm SHA256).Hash
if ($hash -ne $manifest.sha256 -or $exe.Length -ne $manifest.bytes -or
    $exe.VersionInfo.FileVersion.Trim() -cne $version -or
    $exe.VersionInfo.ProductVersion.Trim() -cne $version) {
    throw 'Installer digest, size or version mismatch'
}
if (Test-Path -LiteralPath $Destination) {throw 'Choose an unused destination'}
$kit = New-Item -ItemType Directory -Path $Destination
Copy-Item -LiteralPath $exe.FullName -Destination (Join-Path $kit.FullName 'setup.exe')
Copy-Item -LiteralPath "$PSScriptRoot/standard-user.ps1" -Destination $kit.FullName
Write-Host "Test kit for $commit, SHA-256 $hash"
