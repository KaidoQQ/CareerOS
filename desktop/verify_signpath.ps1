param([Parameter(Mandatory)][string]$Installer, [switch]$Unsigned)
$ErrorActionPreference = 'Stop'
$info = (Get-Item -LiteralPath $Installer).VersionInfo
if ($info.ProductName.Trim() -cne 'CareerOS' -or
    $info.ProductVersion.Trim() -cne $env:VERSION -or
    $info.FileVersion.Trim() -cne $env:VERSION) { throw 'Unexpected installer metadata' }
$sig = Get-AuthenticodeSignature -LiteralPath $Installer
if ($Unsigned) {
    if ($sig.Status -ne 'NotSigned') { throw 'Expected an unsigned installer' }
    return
}
if ($sig.Status -ne 'Valid' -or $sig.SignatureType -ne 'Authenticode' -or
    !$sig.TimeStamperCertificate -or !$sig.SignerCertificate) { throw 'Missing trusted timestamped Authenticode signature' }
$cert = $sig.SignerCertificate
if (!$env:SIGNER_SUBJECT -or $cert.Subject -cne $env:SIGNER_SUBJECT -or
    $cert.GetCertHashString('SHA256') -ne $env:CERT_SHA256) { throw 'Unexpected publisher' }
$eku = $cert.Extensions | Where-Object { $_.Oid.Value -eq '2.5.29.37' }
if ('1.3.6.1.5.5.7.3.3' -notin $eku.EnhancedKeyUsages.Value) { throw 'Missing code signing usage' }
