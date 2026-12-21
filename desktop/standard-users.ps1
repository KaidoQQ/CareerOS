# Disposable GitHub-hosted Windows machines only. Never run on an owner machine.
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows') {
    throw 'Only supported on GitHub-hosted Windows'
}
$base = Join-Path $env:PUBLIC ("CareerOS-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $base | Out-Null
Copy-Item "$PSScriptRoot\out\CareerOS-0.1.0-windows-x64.exe" "$base\setup.exe"
Copy-Item "$PSScriptRoot\standard-user.ps1" "$base\probe.ps1"
$first = ''
foreach ($index in 1,2) {
    $id = 'co' + [guid]::NewGuid().ToString('N').Substring(0,10)
    $pw = ConvertTo-SecureString ([guid]::NewGuid().ToString('N') + 'aA9!') -AsPlainText -Force
    $user = New-LocalUser -Name $id -Password $pw -AccountExpires (Get-Date).AddHours(1)
    try {
        $group = Get-LocalGroup -SID 'S-1-5-32-545'
        if (!(Get-LocalGroupMember $group.Name | Where-Object {$_.SID -eq $user.SID})) {
            Add-LocalGroupMember -Group $group.Name -Member $user
        }
        $credential = [pscredential]::new("$env:COMPUTERNAME\$id",$pw)
        $argsProbe = "-NoProfile -NonInteractive -File `"$base\probe.ps1`""
        if ($first) { $argsProbe += " -Other $first" }
        $test = Start-Process -FilePath "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -WindowStyle Hidden -Credential $credential -LoadUserProfile -WorkingDirectory $base -ArgumentList $argsProbe -PassThru -Wait -RedirectStandardError "$base\probe-$index.err"
        if ($test.ExitCode) {
            Get-Content "$base\probe-$index.err" -Tail 6
            throw "Standard user $index failed check $($test.ExitCode)"
        }
        $first = $id
        Write-Host "Standard user $index passed"
    } finally {
        Remove-LocalUser -SID $user.SID
    }
}
