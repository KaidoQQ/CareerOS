$ErrorActionPreference = 'Stop'
if (!$env:PFX -or !$env:PFX_PASSWORD -or $env:CERT_SHA256 -notmatch '^[a-fA-F0-9]{64}$') {
    throw 'Windows signing identity is not configured'
}
$installer = @(Get-ChildItem dist -Filter '*.exe' -File)
if ($installer.Count -ne 1) {throw 'Expected one installer'}
$cert = [Security.Cryptography.X509Certificates.X509Certificate2]::new(
    [Convert]::FromBase64String($env:PFX), $env:PFX_PASSWORD,
    [Security.Cryptography.X509Certificates.X509KeyStorageFlags]::UserKeySet)
try {
    if (!$cert.HasPrivateKey -or $cert.GetCertHashString('SHA256') -ne $env:CERT_SHA256) {throw 'Wrong signer'}
    $null = Set-AuthenticodeSignature -FilePath $installer[0].FullName -Certificate $cert -HashAlgorithm SHA256 -TimestampServer 'http://timestamp.digicert.com'
    $result = Get-AuthenticodeSignature -FilePath $installer[0].FullName
    if ($result.Status -ne 'Valid' -or !$result.TimeStamperCertificate -or $result.SignerCertificate.GetCertHashString('SHA256') -ne $env:CERT_SHA256) {
        throw 'Signature verification failed'
    }
} finally {
    $cert.Dispose()
}
