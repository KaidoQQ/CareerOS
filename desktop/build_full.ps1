param([string]$Python="python", [switch]$BackendOnly, [string]$NodeBinary)
$ErrorActionPreference="Stop"
Push-Location "$PSScriptRoot/.."
try {
    New-Item -ItemType Directory -Force desktop/target | Out-Null
    npm run build --prefix frontend -- --metafile=../desktop/target/frontend-inputs.json
    if ($LASTEXITCODE) {throw "Frontend build failed"}
    $node=if ($NodeBinary) { (Get-Item -LiteralPath $NodeBinary -ErrorAction Stop).FullName } else { (Get-Command node.exe).Source }
    if ((Split-Path -Leaf $node) -ne 'node.exe') {throw 'Expected node.exe'}
    $manifest=@{}
    foreach ($path in @("job_studio/static/index.html","job_studio/static/studio.js","job_studio/static/studio.css",
        "job_studio/static/launch.js","job_studio/static/recovery.js","job_studio/mcp_server.py",
        "integrations/career-ops/score.mjs","integrations/career-ops/prescore.generated.mjs")) {
        $manifest[$path]=(Get-FileHash $path -Algorithm SHA256).Hash.ToLowerInvariant()
    }
    foreach ($path in @("desktop/update.pub","desktop/tauri.conf.json","desktop/publisher.sha256")) {
        if (Test-Path -LiteralPath $path) {
            $manifest[$path]=(Get-FileHash $path -Algorithm SHA256).Hash.ToLowerInvariant()
        }
    }
    $manifest | ConvertTo-Json | Set-Content desktop/target/resources.json -Encoding utf8
    & $Python -m desktop.runtime_version
    if ($LASTEXITCODE) {throw "Could not generate runtime version"}
    $argsBuild=@(
        "--additional-hooks-dir","$PWD/desktop/hooks",
        "--version-file","$PWD/desktop/target/runtime.version",
        "--add-data","$PWD/desktop/tauri.conf.json;desktop",
        "--add-data","$PWD/desktop/target/resources.json;.",
        "--icon","$PWD/desktop/icons/icon.ico","--onedir","--name","runtime","--paths",".",
        "--specpath","desktop/target",
        "--add-data","$PWD/job_studio/static;job_studio/static",
        "--add-data","$PWD/job_studio/mcp_server.py;job_studio",
        "--add-data","$PWD/integrations/career-ops/score.mjs;integrations/career-ops",
        "--add-data","$PWD/integrations/career-ops/prescore.generated.mjs;integrations/career-ops",
        "--add-binary","$node;.","--collect-submodules","job_studio","--collect-all","playwright",
        "--collect-submodules","seleniumbase","--copy-metadata","seleniumbase","--collect-data","seleniumbase",
        "--collect-all","docx","--exclude-module","google.genai.tests","--hidden-import","keyring.backends.Windows",
        "--hidden-import","keyring.backends.null","--copy-metadata","mcp","desktop/runtime.py"
    )
    if (Test-Path desktop/update.pub) {
        $argsBuild = @("--add-data","$PWD/desktop/update.pub;desktop") + $argsBuild
    }
    if (Test-Path desktop/publisher.sha256) {
        $argsBuild = @("--add-data","$PWD/desktop/publisher.sha256;desktop") + $argsBuild
    }
    & $Python -m PyInstaller.utils.cliutils.makespec @argsBuild
    if ($LASTEXITCODE) {throw "Cannot create PyInstaller spec"}
    & $Python -m desktop.windows_runtime
    if ($LASTEXITCODE) {throw "Cannot apply Windows runtime policy"}
    & $Python -m PyInstaller --noconfirm --distpath desktop/out --workpath desktop/target/full desktop/target/runtime.spec
    if ($LASTEXITCODE) {throw "Packaging failed"}
    $runtime = (Get-Item desktop/out/runtime/runtime.exe).VersionInfo
    $expected = (Get-Content desktop/tauri.conf.json -Raw | ConvertFrom-Json).version
    if ($runtime.ProductName -cne "CareerOS" -or $runtime.ProductVersion -cne $expected -or
        $runtime.FileVersion -cne $expected -or $runtime.OriginalFilename -cne "runtime.exe") {
        throw "Unexpected runtime version metadata"
    }
    & desktop/out/runtime/runtime.exe --doctor
    if ($LASTEXITCODE) {throw "Doctor failed"}
    if (!$BackendOnly) {
        $env:TAURI_CONFIG='{"productName":"CareerOS","identifier":"app.careeros.desktop"}'
        cargo build --manifest-path desktop/Cargo.toml --release --locked --features desktop --message-format=json-render-diagnostics |
            Set-Content -Encoding utf8 desktop/target/components.jsonl
        if ($LASTEXITCODE) {throw "Shell build failed"}
        # MSVC need not copy the DLL next to the executable. Use only the
        # x64 output reported by the locked dependency in this Cargo build.
        $loader = & $Python -c "from desktop.inventory import ROOT, webview_loader; print(webview_loader().relative_to(ROOT))"
        if ($LASTEXITCODE -ne 0) {throw "Cannot resolve WebView2 loader"}
        $signature = Get-AuthenticodeSignature -LiteralPath $loader
        if ($signature.Status -ne "Valid" -or $signature.SignerCertificate.Subject -notmatch '(^|, )O=Microsoft Corporation(,|$)') {
            throw "Missing or untrusted Microsoft WebView2 loader"
        }
        Copy-Item -LiteralPath $loader -Destination desktop/out/WebView2Loader.dll
        Copy-Item desktop/target/release/careeros-preview.exe desktop/out/CareerOS.exe
        & $Python -m desktop.inventory build
        if ($LASTEXITCODE) {throw "Distribution inventory failed"}
    }
} finally {Pop-Location}
