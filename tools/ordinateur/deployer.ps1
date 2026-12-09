param([string]$Region = 'eu-central', [string]$Subdomain, [string]$UserProject, [string]$SecretsFile, [string]$Python, [string]$Lk)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
if (!$Lk) {
    $command = Get-Command lk -ErrorAction SilentlyContinue
    $Lk = if ($command) { $command.Source } else { Join-Path $env:LOCALAPPDATA 'Exolune/livekit-tools/lk/lk.exe' }
}
if (!$Python) {
    $Python = & py -3 (Join-Path $root 'bootstrap.py') --install | Select-Object -Last 1
    if ($LASTEXITCODE -ne 0) { throw 'Cockpit runtime installation failed.' }
}
if ($SecretsFile) { $SecretsFile = (Resolve-Path -LiteralPath $SecretsFile).Path }
$config = Join-Path $root 'livekit.toml'
$tempRoot = [IO.Path]::GetFullPath([IO.Path]::GetTempPath())
$bundle = Join-Path $tempRoot ('exolune-agent-' + [guid]::NewGuid().ToString('N'))
[void][IO.Directory]::CreateDirectory($bundle)
try {
    foreach ($name in @('Dockerfile', '.dockerignore', 'requirements.txt')) {
        Copy-Item -LiteralPath (Join-Path $root "server/$name") -Destination $bundle
    }
    foreach ($name in @('hosted_agent.py', 'room_protocol.py', 'skills')) {
        Copy-Item -LiteralPath (Join-Path $root $name) -Destination $bundle -Recurse
    }
    Push-Location $root
    try {
        & $Python -c "import json,sys; from pathlib import Path; from pilot import tool_contract; Path(sys.argv[1]).write_text(json.dumps(tool_contract()),encoding='utf-8')" (Join-Path $bundle 'tools.json')
        if ($LASTEXITCODE -ne 0) { throw 'Could not export the flight tool contract.' }
    } finally { Pop-Location }
    $options = @('--yes')
    if ($UserProject) { $options += @('--user-auth', '--project', $UserProject) }
    elseif ($Subdomain) { $options += @('--subdomain', $Subdomain) }
    if ($SecretsFile) { $options += @('--secrets-file', $SecretsFile) }
    if (Test-Path -LiteralPath $config) {
        Copy-Item -LiteralPath $config -Destination $bundle
        $action = 'deploy'
    } else {
        $action = 'create'
        $options += @('--region', $Region)
    }
    Push-Location $bundle
    try {
        & $Lk agent $action . @options
        $code = $LASTEXITCODE
        if ((Test-Path -LiteralPath 'livekit.toml') -and !(Test-Path -LiteralPath $config)) {
            Copy-Item -LiteralPath 'livekit.toml' -Destination $config
        }
        if ($code -ne 0) { throw "LiveKit agent $action failed ($code)." }
    } finally { Pop-Location }
} finally {
    $resolved = (Resolve-Path -LiteralPath $bundle).Path
    if ([IO.Path]::GetDirectoryName($resolved) -eq $tempRoot.TrimEnd('\','/') -and
        [IO.Path]::GetFileName($resolved) -match '^exolune-agent-[a-f0-9]{32}$') {
        Remove-Item -LiteralPath $resolved -Recurse -Force
    }
}
