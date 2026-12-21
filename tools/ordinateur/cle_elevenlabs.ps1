# Store only an ElevenLabs token, under the signed-in Windows account.
# Never pass it on the command line, log it or place it in the source checkout.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$directory = Join-Path $env:LOCALAPPDATA 'Exolune\credentials'
$target = Join-Path $directory 'elevenlabs.dpapi'
$token = $null
$bytes = $null
try {
    $token = (Get-Clipboard -Raw -Format Text)
    if (!$token -or $token.Trim() -cnotmatch '^sk_[A-Za-z0-9_-]{20,200}$') {
        throw 'Copiez uniquement la cle API ElevenLabs (sk_...) avant de lancer ce fichier.'
    }
    Add-Type -AssemblyName System.Security
    $bytes = [Text.Encoding]::UTF8.GetBytes($token.Trim())
    $protected = [Security.Cryptography.ProtectedData]::Protect(
        $bytes, $null, [Security.Cryptography.DataProtectionScope]::CurrentUser)
    [void][IO.Directory]::CreateDirectory($directory)
    [IO.File]::WriteAllBytes($target, $protected)
    Write-Output 'Cle chiffree pour votre compte Windows. Vous pouvez fermer cette fenetre.'
} finally {
    if ($bytes) { [Array]::Clear($bytes, 0, $bytes.Length) }
    $token = $null
}
