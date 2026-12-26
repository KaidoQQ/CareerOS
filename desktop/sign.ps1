$ErrorActionPreference = 'Stop'
if (!$env:PFX -or !$env:PFX_PASSWORD -or $env:CERT_SHA256 -notmatch '^[a-fA-F0-9]{64}$') {
    throw 'Windows signing identity is not configured'
}
$installer = @(Get-ChildItem dist -Filter '*.exe' -File)
if ($installer.Count -ne 1) {throw 'Expected one installer'}
$pin = (Get-Content -LiteralPath "$PSScriptRoot/publisher.sha256" -Raw).Trim()
if ($pin -ne $env:CERT_SHA256) {throw 'Publisher pin differs from the release environment'}
$cert = [Security.Cryptography.X509Certificates.X509Certificate2]::new(
    [Convert]::FromBase64String($env:PFX), $env:PFX_PASSWORD,
    [Security.Cryptography.X509Certificates.X509KeyStorageFlags]::UserKeySet)
$env:PFX = $null
$env:PFX_PASSWORD = $null
try {
    if (!$cert.HasPrivateKey -or $cert.GetCertHashString('SHA256') -ne $env:CERT_SHA256) {throw 'Wrong signer'}
    if ($cert.NotBefore -gt (Get-Date) -or $cert.NotAfter -le (Get-Date)) {throw 'Expired or inactive signer'}
    $usage = $cert.Extensions | Where-Object { $_.Oid.Value -eq '2.5.29.37' }
    if (!$usage -or $usage.EnhancedKeyUsages.Value -notcontains '1.3.6.1.5.5.7.3.3') {throw 'Code signing usage required'}
    $null = Set-AuthenticodeSignature -FilePath $installer[0].FullName -Certificate $cert -HashAlgorithm SHA256 -TimestampServer 'http://timestamp.digicert.com'
    $result = Get-AuthenticodeSignature -FilePath $installer[0].FullName
    if ($result.Status -ne 'Valid' -or !$result.TimeStamperCertificate -or $result.SignerCertificate.GetCertHashString('SHA256') -ne $env:CERT_SHA256) {
        throw 'Signature verification failed'
    }
} finally {
    $cert.Dispose()
}
