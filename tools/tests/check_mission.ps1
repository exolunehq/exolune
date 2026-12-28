# Functional CPU checks of the transport mission (Mission.h); no GPU, no engine, no benchmark.
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$compiler = Get-ChildItem "${env:ProgramFiles}\Microsoft Visual Studio\2022\*\VC\Tools\MSVC\*\bin\Hostx64\x64\cl.exe" |
    Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
$vc = Split-Path (Split-Path (Split-Path (Split-Path $compiler)))
$sdk = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\Include\*\um\windows.h" |
    Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
$inc = Split-Path (Split-Path $sdk)
$lib = Join-Path (Split-Path (Split-Path $inc)) ('Lib\' + (Split-Path $inc -Leaf))
$out = Join-Path $repo 'artifacts\mission-2026-11-28'
New-Item -ItemType Directory -Path $out -Force | Out-Null
$oldInclude,$oldLib = $env:INCLUDE,$env:LIB
try {
    $env:INCLUDE = "$vc\include;$inc\ucrt;$inc\shared;$inc\um"
    $env:LIB = "$vc\lib\x64;$lib\ucrt\x64;$lib\um\x64"
    Push-Location $out
    try {
        # The engine's own language level: Mission.h is compiled into it.
        & $compiler /nologo /std:c++14 /EHsc /O2 /W4 /Fe:mission_checks.exe (Join-Path $PSScriptRoot 'mission_checks.cpp')
        if ($LASTEXITCODE -ne 0) { throw 'Mission checks did not compile.' }
        & (Join-Path $out 'mission_checks.exe') @args
        if ($LASTEXITCODE -ne 0) { throw 'Mission checks failed.' }
        & $compiler /nologo /std:c++14 /EHsc /utf-8 /O2 (Join-Path $PSScriptRoot 'companion_guidance_checks.cpp')
        if ($LASTEXITCODE -ne 0) { throw 'Vehicle guidance checks did not compile.' }
        & (Join-Path $out 'companion_guidance_checks.exe')
        if ($LASTEXITCODE -ne 0) { throw "Vehicle guidance checks failed ($LASTEXITCODE)." }
        & $compiler /nologo /std:c++14 /EHsc /utf-8 /O2 (Join-Path $PSScriptRoot 'story_checks.cpp')
        if ($LASTEXITCODE -ne 0) { throw 'Story checks did not compile.' }
        Push-Location $repo
        try {
            & (Join-Path $out 'story_checks.exe')
            if ($LASTEXITCODE -ne 0) { throw 'Story checks failed.' }
        } finally { Pop-Location }
    } finally { Pop-Location }
} finally { $env:INCLUDE,$env:LIB = $oldInclude,$oldLib }
