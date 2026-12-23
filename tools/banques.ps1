# Cooked game banks, hosted on Cloudflare R2. Git holds only assets/banques.json: name, destination, file, SHA-256, size.
#   Attach shared banks:       powershell -File tools\banques.ps1
#   Detach managed links:      powershell -File tools\banques.ps1 -Detacher
#   Work on a private copy:    powershell -File tools\banques.ps1 -Nom ville -Prive
#   Stage a bank:             powershell -File tools\banques.ps1 -Publier -Nom ville -Source <bank folder> [-Inclure '*.bin']
#   Send staged banks to R2:  powershell -File tools\banques.ps1 -Envoyer   (wrangler, signed in to the Cloudflare account)
param(
    [switch]$Publier,
    [switch]$Envoyer,
    [string]$Nom = '',
    [string]$Source = '',
    [string[]]$Inclure = @('*'),
    [string]$Depot = $(if ($env:EXOLUNE_BANQUES) { $env:EXOLUNE_BANQUES } else { 'G:\ExoluneAssets\banques' }),
    [string]$Cache = $(if ($env:EXOLUNE_CACHE_BANQUES) { $env:EXOLUNE_CACHE_BANQUES } else { Join-Path $env:LOCALAPPDATA 'Exolune\Banques' }),
    [string[]]$Exclure = @(),
    [switch]$Prive,
    [switch]$Detacher,
    [switch]$Force
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Inclure = $Inclure -split ','   # powershell -File passes a list as one string
$root = Split-Path $PSScriptRoot
$manifestPath = Join-Path $root 'assets\banques.json'
$manifest = Get-Content -Raw -LiteralPath $manifestPath | ConvertFrom-Json

function Get-Sha([string]$Path) {
    $stream = [IO.File]::OpenRead($Path)
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '').ToLowerInvariant() }
    finally { $stream.Dispose(); $sha.Dispose() }
}

if ($Publier) {
    $bank = $manifest.banques | Where-Object { $_.nom -eq $Nom }
    if (!$bank) { throw "Banque inconnue dans assets/banques.json : $Nom" }
    $src = (Resolve-Path -LiteralPath $Source).Path
    New-Item -ItemType Directory -Force -Path $Depot | Out-Null
    # Relative list of the files to ship; cook caches never leave the machine.
    $list = Join-Path $Depot "$Nom.list"
    $files = Get-ChildItem -LiteralPath $src -Recurse -File |
        Where-Object { $_.FullName -notmatch '\\cook-cache\\' -and $_.Name -notin '.banque.sha256', '.banque.json' } |
        Where-Object { $n = $_.Name; @($Inclure | Where-Object { $n -like $_ }).Count -gt 0 } |
        ForEach-Object { $_.FullName.Substring($src.Length + 1).Replace('\', '/') }
    if (!$files) { throw "Aucun fichier à publier dans $src" }
    [IO.File]::WriteAllLines($list, [string[]]$files)
    $tar = Join-Path $Depot "$Nom.tar"
    & tar.exe -cf $tar -C $src -T $list
    if ($LASTEXITCODE -ne 0) { throw 'Échec de tar.' }
    $sha = Get-Sha $tar
    $file = "$Nom-$($sha.Substring(0, 12)).tar"
    Move-Item -Force -LiteralPath $tar -Destination (Join-Path $Depot $file)
    Remove-Item -LiteralPath $list
    $bank.fichier = $file; $bank.sha256 = $sha; $bank.octets = (Get-Item (Join-Path $Depot $file)).Length; $bank.source = $src.Replace('\', '/')
    [IO.File]::WriteAllText($manifestPath, ($manifest | ConvertTo-Json -Depth 4) + "`n")
    '{0}  {1:N0} Mo  {2}' -f $file, ($bank.octets / 1MB), $sha
    return
}

if ($Envoyer) {
    foreach ($bank in $manifest.banques) {
        if ($Nom -and $bank.nom -ne $Nom) { continue }
        if (!$bank.fichier) { continue }
        $local = Join-Path $Depot $bank.fichier
        if (!(Test-Path -LiteralPath $local)) { Write-Host "Absente du dépôt local, déjà envoyée ? $($bank.fichier)"; continue }
        if ((Get-Sha $local) -ne $bank.sha256) { throw "Hash différent du manifeste : $local" }
        # wrangler uploads at most 300 MiB per object: the archive goes up in 256 MiB parts, <file>.000, .001…
        $in = [IO.File]::OpenRead($local); $buffer = New-Object byte[] (256MB); $i = 0
        try {
            while (($n = $in.Read($buffer, 0, $buffer.Length)) -gt 0) {
                $part = '{0}.{1:D3}' -f $local, $i
                $out = [IO.File]::Create($part); $out.Write($buffer, 0, $n); $out.Close()
                & npx -y wrangler@4 r2 object put "$($manifest.bucket)/$($manifest.prefixe)/$(Split-Path -Leaf $part)" --file $part --remote
                $ok = $LASTEXITCODE -eq 0
                Remove-Item -LiteralPath $part
                if (!$ok) { throw "Échec de l'envoi : $part" }
                $i++
            }
        } finally { $in.Close() }
        $bank | Add-Member -Force -NotePropertyName parts -NotePropertyValue $i
    }
    [IO.File]::WriteAllText($manifestPath, ($manifest | ConvertTo-Json -Depth 4) + "`n")
    return
}

$selected = @($manifest.banques | Where-Object { !$Nom -or $_.nom -eq $Nom })
if (!$selected) { throw "Banque inconnue : $Nom" }
$selected = @($selected | Where-Object { $_.nom -notin $Exclure })
if (!$selected) { return }
. (Join-Path $PSScriptRoot 'cache_banques.ps1')
if ($Detacher -and ($Force -or $Prive)) { throw '-Detacher ne peut pas être combiné avec -Prive ou -Force.' }
$Cache = [IO.Path]::GetFullPath($Cache).TrimEnd('\')
$views = Join-Path $root 'assets\banks'
foreach ($parent in @((Join-Path $root 'assets'), $views)) {
    if ([IO.Directory]::Exists($parent) -and ([IO.File]::GetAttributes($parent) -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Dossier parent externe protégé : $parent"
    }
}
if (!$Detacher) { [void][IO.Directory]::CreateDirectory($Cache) }
[void][IO.Directory]::CreateDirectory($views)
$viewLock = Open-BankLock (Join-Path $views '.installation.lock')
try {
    foreach ($bank in $selected) {
        if (!$bank.fichier) { Write-Host "Pas encore publiée : $($bank.nom)"; continue }
        Install-Bank $bank
    }
} finally { $viewLock.Dispose() }
