# Windows PowerShell 5.1. Only a worktree's junction changes when its manifest changes.
function Open-BankLock([string]$Path) {
    $end = [DateTime]::UtcNow.AddMinutes(20)
    while ($true) {
        try { return [IO.File]::Open($Path, 'OpenOrCreate', 'ReadWrite', 'None') }
        catch [IO.IOException] {
            if (($_.Exception.HResult -band 65535) -ne 32 -or [DateTime]::UtcNow -gt $end) { throw }
            Start-Sleep -Milliseconds 250
        }
    }
}

function Get-BankArchive($Bank, [string]$Folder) {
    $local = [IO.Path]::Combine($Depot, $Bank.fichier)
    if ([IO.File]::Exists($local)) { return $local }

    # Keep incomplete downloads out of the depot and stream one R2 part at a time.
    $path = Join-Path $Folder 'bank.tar'
    $output = [IO.File]::Create($path)
    try {
        for ($i = 0; $i -lt $Bank.parts; $i++) {
            $uri = '{0}/{1}.{2:D3}' -f $manifest.url, $Bank.fichier, $i
            $part = Join-Path $Folder 'part'
            Invoke-WebRequest -Uri $uri -OutFile $part -UseBasicParsing
            $stream = [IO.File]::OpenRead($part)
            try { $stream.CopyTo($output) } finally { $stream.Dispose() }
            [IO.File]::Delete($part)
        }
    } finally { $output.Dispose() }
    return $path
}

function Protect-Bank([string]$Path) {
    # Change the ACL only on a fresh extraction. Shared files cannot be edited or
    # removed through a junction. The owner can still reset the ACL for maintenance.
    $acl = Get-Acl -LiteralPath $Path
    $acl.SetAccessRuleProtection($true, $false)
    $owner = [Security.Principal.WindowsIdentity]::GetCurrent().User
    $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new(
        $owner, 'ReadAndExecute', 'ContainerInherit,ObjectInherit', 'None', 'Allow'))
    Set-Acl -LiteralPath $Path -AclObject $acl
}

function New-SharedBank($Bank, [string]$Target) {
    $stage = Join-Path $Cache ('.stage-' + [guid]::NewGuid().ToString('N'))
    $body = Join-Path $stage 'data'
    [void][IO.Directory]::CreateDirectory($body)
    try {
        $tar = Get-BankArchive $Bank $stage
        if ([IO.FileInfo]::new($tar).Length -ne $Bank.octets -or (Get-Sha $tar) -ne $Bank.sha256) {
            throw "Archive invalide : $($Bank.fichier)"
        }
        & tar.exe -xf $tar -C $body
        if ($LASTEXITCODE -ne 0) { throw "Échec de l'extraction : $($Bank.fichier)" }

        $index = foreach ($entry in Get-ChildItem -LiteralPath $body -Recurse -Force) {
            if ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Lien inattendu : $entry" }
            if ($entry.PSIsContainer) { continue }
            if ($entry.Name -in '.banque.sha256', '.banque.json') { throw "Fichier réservé : $entry" }
            [ordered]@{
                path = $entry.FullName.Substring($body.Length + 1)
                size = $entry.Length
                sha256 = Get-Sha $entry.FullName
            }
        }
        if (!$index) { throw "Banque vide : $($Bank.nom)" }
        [IO.File]::WriteAllText((Join-Path $body '.banque.json'), (ConvertTo-Json -InputObject @($index) -Compress))
        [IO.File]::WriteAllText((Join-Path $body '.banque.sha256'), $Bank.sha256)
        Protect-Bank $body
        # A forced repair must leave the previous version intact until verification succeeds.
        $saved = $null
        if ([IO.Directory]::Exists($Target)) {
            if (!$Force -or ([IO.File]::GetAttributes($Target) -band [IO.FileAttributes]::ReparsePoint)) {
                throw "Entrée du cache déjà présente : $Target"
            }
            $saved = "$Target.invalid-" + [guid]::NewGuid().ToString('N')
            [IO.Directory]::Move($Target, $saved)
        }
        try { [IO.Directory]::Move($body, $Target) }
        catch {
            if ($saved) { [IO.Directory]::Move($saved, $Target) }
            throw
        }
        if ($saved) { Write-Warning "Ancienne banque isolée : $saved" }
    } finally {
        # Only this invocation's unique staging directory, never a worktree link.
        if ([IO.Directory]::Exists($body)) {
            & icacls.exe $body /reset /T /Q | Out-Null
        }
        if ([IO.Path]::GetDirectoryName($stage) -eq $Cache -and [IO.Directory]::Exists($stage)) {
            [IO.Directory]::Delete($stage, $true)
        }
    }
}

function Get-BankIndex([string]$Target, [string]$Hash) {
    $mark = Join-Path $Target '.banque.sha256'
    if ([IO.File]::ReadAllText($mark).Trim() -ne $Hash) { throw "Marqueur invalide : $Target" }
    $list = [IO.File]::ReadAllText((Join-Path $Target '.banque.json')) | ConvertFrom-Json
    if (!$list) { throw "Catalogue vide : $Target" }
    foreach ($row in $list) {
        $path = [IO.Path]::GetFullPath([IO.Path]::Combine($Target, $row.path))
        if (!$path.StartsWith($Target + '\', [StringComparison]::OrdinalIgnoreCase) -or
            ![IO.File]::Exists($path) -or [IO.FileInfo]::new($path).Length -ne $row.size -or
            ($Force -and (Get-Sha $path) -ne $row.sha256)) {
            throw "Fichier de banque invalide : $path"
        }
    }
    return $list
}

function Set-BankView([string]$Destination, [string]$Target, $Index, $Existing, [bool]$WasManaged) {
    $id = [guid]::NewGuid().ToString('N')
    $next = "$Destination.new-$id"
    $old = "$Destination.local-$id"
    try {
        if ($Prive) {
            [void][IO.Directory]::CreateDirectory($next)
            foreach ($row in $Index) {
                $file = [IO.Path]::Combine($next, $row.path)
                [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($file))
                [IO.File]::Copy([IO.Path]::Combine($Target, $row.path), $file)
            }
            [IO.File]::Copy((Join-Path $Target '.banque.sha256'), (Join-Path $next '.banque.sha256'))
        } else {
            New-Item -ItemType Junction -Path $next -Target $Target -ErrorAction Stop | Out-Null
        }

        # Keep the previous view available for rollback until the new one is ready.
        if ($Existing) { [IO.Directory]::Move($Destination, $old) }
        try { [IO.Directory]::Move($next, $Destination) }
        catch {
            if ($Existing) { [IO.Directory]::Move($old, $Destination) }
            throw
        }
        if ($Existing) {
            if ($WasManaged) {
                [IO.Directory]::Delete($old)  # unlink only, never recurse
            } else {
                Write-Warning "Copie locale conservée : $old"
            }
        }
    } finally {
        if ([IO.Directory]::Exists($next)) {
            if ($Prive) { [IO.Directory]::Delete($next, $true) }
            else { [IO.Directory]::Delete($next) }
        }
    }
}

function Install-Bank($Bank) {
    $hash = $Bank.sha256
    if ($hash -notmatch '^[0-9a-f]{64}$' -or $Bank.nom -notmatch '^[a-z0-9_-]+$' -or
        $Bank.dest -ne "assets/banks/$($Bank.nom)" -or $Bank.fichier -notmatch '^[a-z0-9_-]+\.tar$') {
        throw "Entrée invalide dans assets/banques.json : $($Bank.nom)"
    }
    $target = Join-Path $Cache $hash
    $dest = Join-Path $root $Bank.dest
    $item = Get-Item -LiteralPath $dest -Force -ErrorAction SilentlyContinue
    $isLink = $item -and ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)
    $managed = $false
    if ($isLink -and $item.LinkType -eq 'Junction') {
        $current = @($item.Target)[0]
        $managed = $current -and [IO.Path]::GetDirectoryName($current) -eq $Cache -and
            [IO.Path]::GetFileName($current) -match '^[0-9a-f]{64}$'
    }
    if ($Detacher) {
        if ($managed) { [IO.Directory]::Delete($dest) }
        return
    }
    if ($item -and !$managed) {
        # Existing local banks and manually configured links belong to the user.
        $marker = Join-Path $dest '.banque.sha256'
        if (!$Force -and !($Prive -and $isLink) -and [IO.File]::Exists($marker) -and [IO.File]::ReadAllText($marker).Trim() -eq $hash) { return }
        if ($isLink -or !$item.PSIsContainer) { throw "Chemin externe protégé : $dest" }
        if (!$Force -and ![IO.File]::Exists($marker) -and (Get-ChildItem -LiteralPath $dest -Force -Recurse -File | Select-Object -First 1)) {
            throw "Dossier local sans marqueur : $dest. Utiliser -Force pour le conserver à part."
        }
    }

    $lock = Open-BankLock (Join-Path $Cache "$hash.lock")
    try {
        $index = $null
        if ([IO.Directory]::Exists($target)) {
            if ([IO.File]::GetAttributes($target) -band [IO.FileAttributes]::ReparsePoint) {
                throw "Lien inattendu dans le cache : $target"
            }
            try { $index = Get-BankIndex $target $hash }
            catch {
                if (!$Force) { throw "$_ Relancer tools/banques.ps1 -Nom $($Bank.nom) -Force pour réparer." }
            }
        }
        if (!$index) {
            New-SharedBank $Bank $target
            $index = Get-BankIndex $target $hash
        }
        if ($managed -and $current -eq $target -and !$Prive) { return }
        Set-BankView $dest $target $index $item $managed
        Write-Host "$($Bank.nom) -> $dest"
    } finally { $lock.Dispose() }
}
