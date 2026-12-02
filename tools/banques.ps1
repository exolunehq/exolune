# Cooked game banks, hosted on Cloudflare R2. Git holds only assets/banques.json: name, destination, file, SHA-256, size.
#   Download what is missing:  powershell -File tools\banques.ps1
#   Stage a bank:             powershell -File tools\banques.ps1 -Publier -Nom ville -Source <bank folder> [-Inclure '*.bin']
#   Send staged banks to R2:  powershell -File tools\banques.ps1 -Envoyer   (wrangler, signed in to the Cloudflare account)
param(
    [switch]$Publier,
    [switch]$Envoyer,
    [string]$Nom = '',
    [string]$Source = '',
    [string[]]$Inclure = @('*'),
    [string]$Depot = $(if ($env:EXOLUNE_BANQUES) { $env:EXOLUNE_BANQUES } else { 'G:\ExoluneAssets\banques' }),
    [switch]$Force
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Inclure = $Inclure -split ','   # powershell -File passes a list as one string
$root = Split-Path $PSScriptRoot
$manifestPath = Join-Path $root 'assets\banques.json'
$manifest = Get-Content -Raw -LiteralPath $manifestPath | ConvertFrom-Json

function Get-Sha([string]$path) { (Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash.ToLowerInvariant() }

if ($Publier) {
    $bank = $manifest.banques | Where-Object { $_.nom -eq $Nom }
    if (!$bank) { throw "Banque inconnue dans assets/banques.json : $Nom" }
    $src = (Resolve-Path -LiteralPath $Source).Path
    New-Item -ItemType Directory -Force -Path $Depot | Out-Null
    # Relative list of the files to ship; cook caches never leave the machine.
    $list = Join-Path $Depot "$Nom.list"
    $files = Get-ChildItem -LiteralPath $src -Recurse -File |
        Where-Object { $_.FullName -notmatch '\\cook-cache\\' } |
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

foreach ($bank in $manifest.banques) {
    if (!$bank.fichier) { Write-Host "Pas encore publiée : $($bank.nom)"; continue }
    $dest = Join-Path $root $bank.dest
    $mark = Join-Path $dest '.banque.sha256'
    if (!$Force -and (Test-Path -LiteralPath $mark) -and ((Get-Content -Raw -LiteralPath $mark).Trim() -eq $bank.sha256)) { continue }
    $tmp = Join-Path $Depot $bank.fichier
    $downloaded = !(Test-Path -LiteralPath $tmp)
    if ($downloaded) {
        $tmp = Join-Path ([IO.Path]::GetTempPath()) $bank.fichier
        Write-Host "$($manifest.url)/$($bank.fichier)  ($([math]::Round($bank.octets / 1MB)) Mo, $($bank.parts) parties)"
        $out = [IO.File]::Create($tmp)
        try {
            for ($i = 0; $i -lt $bank.parts; $i++) {
                $part = '{0}.{1:D3}' -f $tmp, $i
                Invoke-WebRequest -Uri ('{0}/{1}.{2:D3}' -f $manifest.url, $bank.fichier, $i) -OutFile $part -UseBasicParsing
                $bytes = [IO.File]::ReadAllBytes($part); $out.Write($bytes, 0, $bytes.Length); Remove-Item -LiteralPath $part
            }
        } finally { $out.Close() }
    }
    if ((Get-Sha $tmp) -ne $bank.sha256) { if ($downloaded) { Remove-Item -LiteralPath $tmp }; throw "Hash invalide : $($bank.fichier)" }
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    & tar.exe -xf $tmp -C $dest
    if ($LASTEXITCODE -ne 0) { throw "Échec de l'extraction : $($bank.fichier)" }
    if ($downloaded) { Remove-Item -LiteralPath $tmp }
    Set-Content -LiteralPath $mark -Value $bank.sha256 -Encoding ascii
    Write-Host "$($bank.nom) -> $($bank.dest)"
}
