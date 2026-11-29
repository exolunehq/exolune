# Les photos de sol du moteur (Scans.cpp, kScans) : Poly Haven, CC0, hors du dépôt, dans ..\scans\<nom>\<nom>_*.
# Les télécharge quand elles manquent, ou toutes avec -Force. Usage : powershell -File tools\telecharger_scans.ps1
param(
    [string]$Scans = $(if ($env:MYPLANETENGINE_SCANS) { $env:MYPLANETENGINE_SCANS } else { Join-Path (Split-Path (Split-Path $PSScriptRoot)) 'scans' }),
    [switch]$Force
)
$ErrorActionPreference = 'Stop'
$Scans = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Scans)
$manifest = Import-Csv -LiteralPath (Join-Path $PSScriptRoot 'scans-polyhaven.csv')

function Test-ScanFile($path, $entry) {
    if (!(Test-Path -LiteralPath $path -PathType Leaf)) { return $false }
    if ((Get-Item -LiteralPath $path).Length -ne [long]$entry.bytes) { return $false }
    return (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -eq $entry.sha256
}

foreach ($entry in $manifest) {
    $name = $entry.asset
    $leaf = "${name}_$($entry.map)"
    $dir = Join-Path $Scans $name
    $file = Join-Path $dir $leaf
    if (!$Force -and (Test-ScanFile $file $entry)) { continue }
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $format = [IO.Path]::GetExtension($leaf).TrimStart('.')
    $url = "https://dl.polyhaven.org/file/ph-assets/Textures/$format/2k/$name/$leaf"
    $temporary = Join-Path $dir (".$leaf.$([guid]::NewGuid().ToString('N')).tmp")
    try {
        Write-Host $url
        Invoke-WebRequest -Uri $url -OutFile $temporary -UseBasicParsing
        if (!(Test-ScanFile $temporary $entry)) { throw "Scan Poly Haven incomplet ou modifié : $leaf" }
        if ([IO.File]::Exists($file)) {
            [IO.File]::Replace($temporary, $file, [System.Management.Automation.Language.NullString]::Value)
        } else {
            try { [IO.File]::Move($temporary, $file) }
            catch [IO.IOException] {
                if (!(Test-ScanFile $file $entry)) { throw }
            }
        }
    } finally {
        if ([IO.File]::Exists($temporary)) { Remove-Item -LiteralPath $temporary }
    }
}
