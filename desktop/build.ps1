param([string]$Python = "python", [switch]$ShellOnly, [switch]$BackendOnly)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
if (!$ShellOnly) {
    npm ci --prefix frontend
    if ($LASTEXITCODE) { throw 'Frontend dependencies failed' }
    npm run build --prefix frontend
    if ($LASTEXITCODE) { throw 'React build failed' }
    & $Python -m PyInstaller --noconfirm --clean --onedir --name preview-server --paths . `
        --distpath desktop/out --workpath desktop/target/pyinstaller --specpath desktop/target `
        --add-data "$PWD/job_studio/static;job_studio/static" --add-data "$PWD/job_studio/mcp_server.py;job_studio" `
        --exclude-module seleniumbase --exclude-module playwright --exclude-module mcp `
        --exclude-module google.genai --exclude-module tkinter --exclude-module pytest `
        --exclude-module numpy --exclude-module psutil --hidden-import keyring.backends.null `
        --collect-submodules job_studio desktop/backend.py
    if ($LASTEXITCODE) { throw 'Backend build failed' }
}
if (!$BackendOnly) {
    cargo build --locked --manifest-path desktop/Cargo.toml
    if ($LASTEXITCODE) { throw 'Tauri build failed' }
    New-Item -ItemType Directory -Force desktop/out | Out-Null
    Copy-Item desktop/target/debug/careeros-preview.exe desktop/out/CareerOS-Preview.exe -Force
}
