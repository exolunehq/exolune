# Functional CPU checks only. The test never opens the player's profile.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$compiler = Get-ChildItem "${env:ProgramFiles}\Microsoft Visual Studio\2022\*\VC\Tools\MSVC\*\bin\Hostx64\x64\cl.exe" |
    Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
$vc = Split-Path (Split-Path (Split-Path (Split-Path $compiler)))
$sdk = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\Include\*\um\windows.h" |
    Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
$inc = Split-Path (Split-Path $sdk)
$lib = Join-Path (Split-Path (Split-Path $inc)) ('Lib\' + (Split-Path $inc -Leaf))
$out = Join-Path $root 'artifacts\save-game'
New-Item -ItemType Directory -Path $out -Force | Out-Null
$oldInclude,$oldLib = $env:INCLUDE,$env:LIB
Push-Location $out
try {
    $env:INCLUDE = "$vc\include;$inc\ucrt;$inc\shared;$inc\um"
    $env:LIB = "$vc\lib\x64;$lib\ucrt\x64;$lib\um\x64"
    & $compiler /nologo /std:c++14 /utf-8 /EHsc /O2 /W4 (Join-Path $PSScriptRoot 'save_game_checks.cpp')
    if ($LASTEXITCODE -ne 0) { throw 'Save game checks did not compile.' }
    & (Join-Path $out 'save_game_checks.exe') (Join-Path $root 'gameplay\stories\releve.story')
    if ($LASTEXITCODE -ne 0) { throw 'Save game checks failed.' }
} finally {
    $env:INCLUDE,$env:LIB = $oldInclude,$oldLib
    Pop-Location
}
