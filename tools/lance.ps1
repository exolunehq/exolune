# Le lanceur du jeu : compile au besoin, puis ouvre MyPlanetEngine.exe en plein écran avec la palette « Tests », un bouton
# par ligne du fichier de tests et F1 à F12 (D3DApp, MYPLANETENGINE_TESTS). Le jeu est le comportement par défaut de l'exe :
# le lanceur pose la palette, le soleil, l'écran, les scans et le modèle de vaisseau. Les MYPLANETENGINE_* sont effacées le
# temps du lancement, puis restaurées.
#
# powershell -NoProfile -ExecutionPolicy Bypass -File tools\lance.ps1 [-Build] [-NoLaunch] [-Parcours tools\tests\<date>.txt]
#     [-Position '<alt> <lat> <lon> <tangage> <cap>'] [-Soleil '<lat> <lon>'] [-Resolution '1920 1080' | fenetre]
#     [-ModeleVaisseau chasseur | classique | navigateur | navette] [-PassePleine] [-SansNuages] [-Exe <exécutable>] [-Scans <dossier>] [-Plantes <catalogue>] [-Ville <dossier>] [-Personnages <dossier>]
#     [-VilleLune <banque posée sur la lune 1>]
#     [-Camera cockpit | poursuite | sans | libre | orbite | altitude-fixe | marche]
param(
    [switch]$Build,
    [switch]$NoLaunch,
    [string]$Parcours = (Join-Path $PSScriptRoot 'tests\vues.txt'),
    [string]$ParcoursSuivant,
    [ValidateRange(0,1000)][int]$DepartTest = 0,
    [string]$Position = '10000000 -0.5 -18.225 90 0',
    [string]$Soleil = '10 -5',
    # Plein écran à cette résolution, celle des bancs ; 'fenetre' pour la fenêtre 1280x720, où la palette s'affiche.
    [string]$Resolution = '1920 1080',
    # Les nuages en passe unique, sans leur passe temporelle (docs/optimisation.md) : pour comparer.
    [switch]$PassePleine,
    # Masquer les nuages pour examiner le terrain ; N les réaffiche pendant le vol.
    [switch]$SansNuages,
    [ValidateSet('chasseur', 'classique', 'navigateur', 'navette')]
    [string]$ModeleVaisseau = 'chasseur',
    [ValidateSet('pluie', 'nuage', 'givre')]
    [string]$Verriere,
    [ValidateSet('cockpit', 'poursuite', 'sans', 'libre', 'orbite', 'altitude-fixe', 'marche')]
    [string]$Camera,
    # Un autre exécutable que x64\Release, par exemple une compilation à part (x64\Verif).
    [string]$Exe = '',
    # Catalogue externe pour un POC d'assets ; le catalogue du jeu reste le défaut.
    [string]$Plantes = '',
    [string]$Ville = '',
    [string]$Personnages = '',
    # Banque d'une ville posée sur la lune 1 (le spatioport lunaire), chargée avec -Ville.
    [string]$VilleLune = '',
    [string]$Scans = $(if ($env:MYPLANETENGINE_SCANS) { $env:MYPLANETENGINE_SCANS } else { Join-Path (Split-Path (Split-Path $PSScriptRoot)) 'scans' })
)
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path $PSScriptRoot
$exe = if ($Exe) { (Resolve-Path -LiteralPath $Exe).Path } else { Join-Path $repoRoot 'x64\Release\MyPlanetEngine.exe' }

if ($Build) {
    $msbuild = Get-ChildItem "${env:ProgramFiles}\Microsoft Visual Studio\2022\*\MSBuild\Current\Bin\MSBuild.exe" |
        Select-Object -First 1 -ExpandProperty FullName
    if (!$msbuild) { throw 'MSBuild de Visual Studio 2022 est nécessaire pour compiler.' }
    & $msbuild (Join-Path $repoRoot 'MyPlanetEngine.sln') /t:Build /p:Configuration=Release /p:Platform=x64 /m /nologo /verbosity:minimal
    if ($LASTEXITCODE -ne 0) { throw 'Échec de la compilation.' }
}
if ($NoLaunch) { return }
if (!(Test-Path -LiteralPath $exe)) { throw "Exécutable absent, lancer avec -Build : $exe" }
# Complete older scan sets as well as new installations.
try {
    & (Join-Path $PSScriptRoot 'telecharger_scans.ps1') -Scans $Scans | Out-Null
} catch {
    Write-Warning "Scans incomplets. Les matières manquantes seront procédurales. $($_.Exception.Message)"
}
# Explicit development banks already take precedence in the engine.
$overrides = @{ vegetation = $Plantes; ville = $Ville; spatioport = $VilleLune; personnages = $Personnages }
$skipBanks = @($overrides.Keys | Where-Object { $overrides[$_] })
try {
    & (Join-Path $PSScriptRoot 'banques.ps1') -Exclure $skipBanks
} catch {
    Write-Warning "Installation des banques incomplète : $_"
}
$tests = (Resolve-Path -LiteralPath $Parcours).Path
$nextTests = if ($ParcoursSuivant) { (Resolve-Path -LiteralPath $ParcoursSuivant).Path }

$previous = @{}
Get-ChildItem Env: | Where-Object { $_.Name -like 'MYPLANETENGINE_*' } | ForEach-Object { $previous[$_.Name] = $_.Value }
try {
    Get-ChildItem Env: | Where-Object { $_.Name -like 'MYPLANETENGINE_*' } | ForEach-Object { Remove-Item -LiteralPath "Env:$($_.Name)" }
    if ($DepartTest) { $env:MYPLANETENGINE_FIRST_TEST = "$DepartTest" }
    if (Test-Path -LiteralPath $Scans -PathType Container) {
        $env:MYPLANETENGINE_SCANS = (Resolve-Path -LiteralPath $Scans).Path
    }
    if ($Plantes) { $env:MYPLANETENGINE_FOLIAGE_ASSETS = (Resolve-Path -LiteralPath $Plantes).Path }
    if ($Ville) { $env:MYPLANETENGINE_CITY_ASSETS = (Resolve-Path -LiteralPath $Ville).Path }
    if ($Personnages) { $env:MYPLANETENGINE_CHARACTER_ASSETS = (Resolve-Path -LiteralPath $Personnages).Path }
    if ($VilleLune) { $env:MYPLANETENGINE_CITY_MOON_ASSETS = (Resolve-Path -LiteralPath $VilleLune).Path }
    $env:MYPLANETENGINE_SUN = $Soleil
    $direct = $DepartTest -or $Camera -or $PSBoundParameters.ContainsKey('Position') -or
              ($PSBoundParameters.ContainsKey('ModeleVaisseau') -and $ModeleVaisseau -ne 'navette')
    if ($direct -or $PSBoundParameters.ContainsKey('Parcours') -or $nextTests) { $env:MYPLANETENGINE_TESTS = $tests }
    $env:MYPLANETENGINE_MODELE_VAISSEAU = if ($direct) { $ModeleVaisseau } else { 'navette' }
    if ($Verriere) { $env:MYPLANETENGINE_VERRIERE = $Verriere }
    if ($Camera) { $env:MYPLANETENGINE_VAISSEAU = $Camera }
    if ($Resolution -ne 'fenetre') { $env:MYPLANETENGINE_RESOLUTION = $Resolution; $env:MYPLANETENGINE_FULLSCREEN = '1' }
    if ($PassePleine) { $env:MYPLANETENGINE_CLOUD_FULL = '1' }
    if ($SansNuages) { $env:MYPLANETENGINE_NO_CLOUDS = '1' }
    $start = @{ FilePath = $exe; WorkingDirectory = (Split-Path $exe) }
    if ($direct) { $start.ArgumentList = $Position }
    if ($nextTests) {
        # The planet seed belongs to the process. Release its GPU resources before starting the next route.
        $firstLeg = Start-Process @start -PassThru
        $firstLeg.WaitForExit()
        if ($firstLeg.ExitCode -ne 0) { throw "Le premier parcours s'est arrêté avec le code $($firstLeg.ExitCode)." }
        $env:MYPLANETENGINE_TESTS = $nextTests
    }
    Start-Process @start
} finally {
    Get-ChildItem Env: | Where-Object { $_.Name -like 'MYPLANETENGINE_*' } | ForEach-Object { Remove-Item -LiteralPath "Env:$($_.Name)" }
    foreach ($key in $previous.Keys) { Set-Item -LiteralPath "Env:$key" -Value $previous[$key] }
}
