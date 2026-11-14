# Export a moon's relief for the city planner: moon_probe.ps1 <moon 1-3> <lat> <lon> <odd side> <cell m> <out.bin>
# Builds moon_probe.cpp with the airless field beside the output (no generated file in Git), then runs it.
$ErrorActionPreference='Stop'
if($args.Count -ne 6){throw 'moon_probe.ps1 <moon 1-3> <latitude> <longitude> <odd side> <cell metres> <out.bin>'}
$repo=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$out=[IO.Path]::GetFullPath($args[5]);$dir=Split-Path $out;New-Item -ItemType Directory -Path $dir -Force | Out-Null
$exe=Join-Path $dir 'moon_probe.exe'
$sources=@((Join-Path $PSScriptRoot 'moon_probe.cpp'),(Join-Path $repo 'MyPlanetEngine\AirlessTerrain.cpp'),
    (Join-Path $repo 'MyPlanetEngine\AirlessField.hlsli'),(Join-Path $repo 'MyPlanetEngine\CelestialManifest.h'))
if(-not (Test-Path $exe) -or ($sources | Where-Object {(Get-Item $_).LastWriteTime -gt (Get-Item $exe).LastWriteTime})){
    $compiler=Get-ChildItem "${env:ProgramFiles}\Microsoft Visual Studio\2022\*\VC\Tools\MSVC\*\bin\Hostx64\x64\cl.exe" | Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
    $vc=Split-Path (Split-Path (Split-Path (Split-Path $compiler)))
    $sdk=Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\Include\*\um\windows.h" | Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
    $inc=Split-Path (Split-Path $sdk);$lib=Join-Path (Split-Path (Split-Path $inc)) ('Lib\'+(Split-Path $inc -Leaf))
    $oldInclude,$oldLib=$env:INCLUDE,$env:LIB
    try {
        $env:INCLUDE="$vc\include;$inc\ucrt;$inc\shared;$inc\um";$env:LIB="$vc\lib\x64;$lib\ucrt\x64;$lib\um\x64"
        Push-Location $dir
        try {& $compiler /nologo /std:c++17 /EHsc /O2 /W4 /Fe:moon_probe.exe $sources[0] $sources[1] | Out-Null
             if($LASTEXITCODE -ne 0){throw 'moon_probe did not compile.'}} finally {Pop-Location}
    } finally {$env:INCLUDE,$env:LIB=$oldInclude,$oldLib}
}
& $exe $args[0] $args[1] $args[2] $args[3] $args[4] $out
if($LASTEXITCODE -ne 0){throw 'moon_probe failed.'}
