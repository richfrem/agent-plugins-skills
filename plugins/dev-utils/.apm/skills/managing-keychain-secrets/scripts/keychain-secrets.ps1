<#
.SYNOPSIS
    Move plain-text $env:NAME = "value" keys from a PowerShell profile into encrypted files.

.DESCRIPTION
    Windows version of keychain_secrets.py. Each value is encrypted by Windows (DPAPI) for the
    current user on the current PC and saved as ~/.shell-secrets/NAME.txt. The profile keeps one
    lookup line, so programs read the same environment variable. Values are never printed.
    Works in Windows PowerShell 5.1 and PowerShell 7. No modules to install.

    list            Show key names and where each one is stored. Changes nothing.
    copy            Encrypt copies (-All, or names) and read each back. Does not edit the profile.
    switch NAME     Replace one line with a lookup, test it, undo on failure.
    move NAME       copy and switch in one step, showing the state before and after.
    restore NAME    Put the plain-text value back in the profile.
    add NAME        New key: hidden prompt, encrypted file, lookup line.
    update NAME     Change a stored value: hidden prompt.
    remove NAME -From file|store|both   Delete the line, the stored value, or both.
    selftest        Full cycle with fake keys in a temporary folder.

.EXAMPLE
    .\keychain-secrets.ps1 list
.EXAMPLE
    .\keychain-secrets.ps1 move EXAMPLE_API_KEY
.EXAMPLE
    .\keychain-secrets.ps1 remove EXAMPLE_API_KEY -From both

.NOTES
    Exit codes: 0 success, 1 a problem, 2 wrong system or bad usage.
    Input: the profile of the PowerShell that runs the script, or -ProfilePath.
    This file is plain ASCII because Windows PowerShell 5.1 misreads other text without a BOM.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidateSet('list', 'copy', 'switch', 'move', 'restore', 'add', 'update', 'remove', 'selftest')]
    [string]$Command,
    [Parameter(Position = 1)][string[]]$Name = @(),
    [switch]$All,
    [ValidateSet('file', 'store', 'both')][string]$From,
    [string]$ProfilePath = $PROFILE
)

$ErrorActionPreference = 'Stop'
$script:Store = Join-Path $HOME '.shell-secrets'
$script:StoreText = '$HOME/.shell-secrets'
$MaxLength = 1500
$SecretName = '(^|_)(TOKEN|KEY|SECRET|PASSWORD|PASSWD|CREDENTIALS?)(_|$)'
$NotSecret = '_(EXPIRY|EXPIRES|ID|PATH|FILE|DIR|URL|NAME)$'
# One byte is one character, so every byte outside the changed line survives.
$Bytes = [Text.Encoding]::GetEncoding(28591)
$AssignPattern = '^((?:\u00EF\u00BB\u00BF)?\s*)\$env:([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$'
# PowerShell ignores case in variable names, so these must not match any local name.
$LiteralPattern = '^(?:"([^"$`]*)"|''((?:[^'']|'''')*)'')(\s*(?:#.*)?)$'

# Windows PowerShell 5.1 has no $IsWindows variable.
function Test-Windows {
    return ($PSVersionTable.PSVersion.Major -lt 6) -or $IsWindows
}

function Get-StorePath([string]$Key) {
    return Join-Path $script:Store "$Key.txt"
}

# Read one stored value, or $null when it is missing or belongs to another user or PC.
function Get-Stored([string]$Key) {
    $path = Get-StorePath $Key
    if (-not (Test-Path -LiteralPath $path)) { return $null }
    try {
        $secure = Get-Content -LiteralPath $path | ConvertTo-SecureString
        return [Net.NetworkCredential]::new('', $secure).Password
    } catch { return $null }
}

# Encrypt to a temporary file, check it, then swap it in.
function Set-Stored([string]$Key, [string]$Value) {
    if ($Value.Length -gt $MaxLength) { return $false }
    [void](New-Item -ItemType Directory -Force -Path $script:Store)
    $path = Get-StorePath $Key
    $temporary = "$path.new"
    try {
        $text = ConvertTo-SecureString $Value -AsPlainText -Force | ConvertFrom-SecureString
        [IO.File]::WriteAllText($temporary, $text)
        $check = Get-Content -LiteralPath $temporary | ConvertTo-SecureString
        if ([Net.NetworkCredential]::new('', $check).Password -cne $Value) { return $false }
        Move-Item -LiteralPath $temporary -Destination $path -Force
    } finally {
        if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary }
    }
    return (Get-Stored $Key) -ceq $Value
}

function Get-LookupLine([string]$Key, [string]$Prefix = '', [string]$Suffix = '') {
    return $Prefix + '$env:' + $Key + ' = [Net.NetworkCredential]::new('''', (Get-Content "' +
        $script:StoreText + '/' + $Key + '.txt" | ConvertTo-SecureString)).Password' + $Suffix
}

# Lines keep their endings. A missing profile counts as empty.
function Read-Lines {
    if (-not (Test-Path -LiteralPath $ProfilePath)) { return , @() }
    $text = $Bytes.GetString([IO.File]::ReadAllBytes($ProfilePath))
    if ($text -match '^(\u00FF\u00FE|\u00FE\u00FF)') {
        Write-Host 'STOP     the profile is saved as UTF-16; save it as UTF-8 first'
        exit 1
    }
    return , @([regex]::Matches($text, '[^\n]*\n|[^\n]+$') | ForEach-Object { $_.Value })
}

# Write a complete temporary file, then swap it in. Replace keeps the file's permissions.
function Write-Lines([string[]]$Lines) {
    $data = $Bytes.GetBytes(($Lines -join ''))
    if (-not (Test-Path -LiteralPath $ProfilePath)) {
        $folder = Split-Path -Parent $ProfilePath
        if ($folder) { [void](New-Item -ItemType Directory -Force -Path $folder) }
        [IO.File]::WriteAllBytes($ProfilePath, $data)
        return
    }
    $item = Get-Item -LiteralPath $ProfilePath -Force
    if ($item.LinkType -eq 'SymbolicLink') {
        Write-Host 'STOP     the profile is a symbolic link; pass the real file with -ProfilePath'
        exit 1
    }
    $temporary = $item.FullName + '.keychain-secrets-new'
    try {
        [IO.File]::WriteAllBytes($temporary, $data)
        [IO.File]::Replace($temporary, $item.FullName, [NullString]::Value)
    } finally {
        if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary }
    }
}

# Find keys by secret-looking names, or the exact names asked for. Variable names ignore case.
function Get-Entries([string[]]$Names = @()) {
    $lines = Read-Lines
    for ($i = 0; $i -lt $lines.Count; $i++) {
        $line = $lines[$i].TrimEnd("`r", "`n")
        $match = [regex]::Match($line, $AssignPattern, 'IgnoreCase')
        if (-not $match.Success) { continue }
        $key = $match.Groups[2].Value
        if ($Names.Count) { if ($Names -notcontains $key) { continue } }
        elseif ($key -notmatch $SecretName -or $key -match $NotSecret) { continue }
        $value = $null
        $literal = [regex]::Match($match.Groups[3].Value, $LiteralPattern)
        if ($literal.Success) {
            $value = if ($literal.Groups[1].Success) { $literal.Groups[1].Value }
            else { $literal.Groups[2].Value.Replace("''", "'") }
            if ($value -cnotmatch '^[ -~]+$') { $value = $null }
        }
        $lookup = Get-LookupLine $key $match.Groups[1].Value
        [pscustomobject]@{
            Index = $i; Name = $key; Prefix = $match.Groups[1].Value; Value = $value
            Suffix = $literal.Groups[3].Value
            FromStore = $line.StartsWith($lookup, [StringComparison]::OrdinalIgnoreCase)
        }
    }
}

# A name must appear exactly once before its line is touched.
function Get-Single([string]$Key) {
    $entries = @(Get-Entries @($Key))
    if ($entries.Count -eq 1) { return $entries[0] }
    Write-Host "STOP     ${Key}: found $($entries.Count) lines in the profile, expected 1"
    return $null
}

function Set-Line([int]$Index, [string]$NewLine) {
    $lines = Read-Lines
    $old = $lines[$Index]
    $ending = $old.Substring($old.TrimEnd("`r", "`n").Length)
    $lines[$Index] = $NewLine.TrimEnd("`r", "`n") + $ending
    Write-Lines $lines
    return $old
}

# Start a new PowerShell without the variable, load the profile and read what a program would get.
function Get-ShellValue([string]$Key) {
    $file = (Resolve-Path -LiteralPath $ProfilePath).ProviderPath.Replace("'", "''")
    $code = "`$ProgressPreference='SilentlyContinue'; try { . '$file' *> `$null } catch { }; " +
        "[Console]::Out.Write('@@VALUE' + `$env:$Key + '@@END')"
    $start = New-Object Diagnostics.ProcessStartInfo
    $start.FileName = (Get-Process -Id $PID).Path
    $start.Arguments = '-NoProfile -NonInteractive -EncodedCommand ' +
        [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($code))
    $start.UseShellExecute = $false
    $start.RedirectStandardOutput = $true
    $start.RedirectStandardError = $true
    $start.EnvironmentVariables.Remove($Key)
    $process = [Diagnostics.Process]::Start($start)
    $output = $process.StandardOutput.ReadToEndAsync()
    $errors = $process.StandardError.ReadToEndAsync()
    if (-not $process.WaitForExit(30000)) { $process.Kill(); return $null }
    [void]$errors.Result
    $match = [regex]::Match($output.Result, '@@VALUE(.+)@@END$', 'Singleline')
    if ($match.Success) { return $match.Groups[1].Value }
    return $null
}

function Get-State($Entry) {
    $stored = Get-Stored $Entry.Name
    if ($Entry.FromStore) { if ($null -ne $stored) { return 'STORED' } else { return 'MISSING' } }
    if ($null -eq $Entry.Value) { return 'BY HAND' }
    if ($null -eq $stored) { return 'PLAIN' }
    if ($stored -ceq $Entry.Value) { return 'COPIED' }
    return 'DIFFERS'
}

function Invoke-List {
    $entries = @(Get-Entries)
    foreach ($entry in $entries) {
        Write-Host ('{0,-9}{1} (line {2})' -f (Get-State $entry), $entry.Name, ($entry.Index + 1))
    }
    $saved = @()
    if (Test-Path -LiteralPath $script:Store) {
        $saved = @(Get-ChildItem -LiteralPath $script:Store -Filter '*.txt' | ForEach-Object { $_.BaseName } |
            Where-Object { @(Get-Entries @($_)).Count -eq 0 })
    }
    foreach ($key in $saved) { Write-Host ('{0,-9}{1} (stored only)' -f 'SAVED', $key) }
    Write-Host "`n$($entries.Count + $saved.Count) keys. Nothing was changed."
    return 0
}

function Invoke-Copy([string[]]$Names) {
    $entries = @(Get-Entries $Names)
    $problems = 0
    foreach ($key in $Names) {
        if (@($entries | Where-Object { $_.Name -eq $key }).Count -eq 0) {
            Write-Host "SKIP     ${key}: not set in this profile"; $problems++
        }
    }
    foreach ($group in @($entries | Group-Object Name)) {
        $entry = $group.Group[0]; $key = $entry.Name; $stored = Get-Stored $key
        if ($group.Count -gt 1 -or ($null -eq $entry.Value -and -not $entry.FromStore)) {
            Write-Host "SKIP     ${key}: set more than once, empty, or not a plain value"; $problems++
        } elseif ($entry.FromStore -or $stored -ceq $entry.Value) {
            Write-Host "ALREADY  $key"
        } elseif (Test-Path -LiteralPath (Get-StorePath $key)) {
            Write-Host "SKIP     ${key}: a different or unreadable value is stored; not overwritten"; $problems++
        } elseif (Set-Stored $key $entry.Value) {
            Write-Host "COPIED   $key"
        } else { Write-Host "FAILED   $key"; $problems++ }
    }
    Write-Host "`nThe profile was not changed."
    return [int]($problems -gt 0)
}

function Invoke-Switch([string]$Key) {
    $entry = Get-Single $Key
    if ($null -eq $entry) { return 1 }
    if ($entry.FromStore) { Write-Host "ALREADY  $Key"; return 0 }
    if ($null -eq $entry.Value) { Write-Host "STOP     ${Key}: not a plain value; change it by hand"; return 1 }
    if ((Get-Stored $Key) -cne $entry.Value) {
        Write-Host "STOP     ${Key}: run copy first; the stored value is not the same"; return 1
    }
    if ((Get-ShellValue $Key) -cne $entry.Value) {
        Write-Host "STOP     ${Key}: a new PowerShell does not get this value, so the result could not be checked"
        return 1
    }
    $old = Set-Line $entry.Index (Get-LookupLine $entry.Name $entry.Prefix $entry.Suffix)
    if ((Get-ShellValue $Key) -ceq $entry.Value) {
        Write-Host "SWITCHED ${Key}: a new PowerShell gets the same value. Now test the program that uses it."
        return 0
    }
    [void](Set-Line $entry.Index $old)
    Write-Host "UNDONE   ${Key}: the test failed, so the original line was put back"
    return 1
}

function Invoke-Move([string]$Key) {
    $entry = Get-Single $Key
    if ($null -eq $entry) { return 1 }
    Write-Host "BEFORE   ${Key}: $(Get-State $entry)"
    if (-not $entry.FromStore -and (Invoke-Copy @($Key)) -ne 0) { return 1 }
    $result = Invoke-Switch $Key
    Write-Host "AFTER    ${Key}: $(Get-State (Get-Single $Key))"
    return $result
}

function Invoke-Restore([string]$Key) {
    $entry = Get-Single $Key
    if ($null -eq $entry) { return 1 }
    $value = Get-Stored $Key
    if (-not $entry.FromStore -or $null -eq $value) {
        Write-Host "STOP     ${Key}: the line is not a lookup, or no value is stored"; return 1
    }
    $quoted = if ($value -match '["$`]') { "'" + $value.Replace("'", "''") + "'" } else { '"' + $value + '"' }
    [void](Set-Line $entry.Index ($entry.Prefix + '$env:' + $entry.Name + ' = ' + $quoted))
    Write-Host "RESTORED ${Key}: the value is plain text in the profile again. The stored copy was kept."
    return 0
}

# The owner types the value; it is never shown.
function Read-Value([string]$Key) {
    if ([Console]::IsInputRedirected) {
        Write-Host 'STOP     run this yourself in a terminal; the value is typed at a hidden prompt'; return $null
    }
    $first = [Net.NetworkCredential]::new('', (Read-Host "Value for $Key (hidden)" -AsSecureString)).Password
    if ($first -cnotmatch '^[ -~]+$' -or $first.Length -gt $MaxLength) {
        Write-Host "STOP     ${Key}: empty, too long, or has characters outside plain ASCII"; return $null
    }
    $second = [Net.NetworkCredential]::new('', (Read-Host 'Same value again' -AsSecureString)).Password
    if ($first -cne $second) { Write-Host "STOP     ${Key}: the two values did not match"; return $null }
    return $first
}

function Confirm-Name([string]$Key, [string]$What) {
    if ([Console]::IsInputRedirected) {
        Write-Host 'STOP     run this yourself in a terminal; it asks you to type the name'; return $false
    }
    Write-Host "This permanently deletes $What. It cannot be undone."
    return (Read-Host "Type $Key to delete").Trim() -ceq $Key
}

function Invoke-Add([string]$Key) {
    if (@(Get-Entries @($Key)).Count -or (Test-Path -LiteralPath (Get-StorePath $Key))) {
        Write-Host "STOP     ${Key}: already exists; use update, or move"; return 1
    }
    $value = Read-Value $Key
    if ($null -eq $value) { return 1 }
    if (-not (Set-Stored $Key $value)) {
        Write-Host "FAILED   ${Key}: the value was not stored; the profile was not changed"; return 1
    }
    $lines = Read-Lines
    if ($lines.Count -and -not $lines[-1].EndsWith("`n")) { $lines[-1] += [Environment]::NewLine }
    Write-Lines ($lines + ((Get-LookupLine $Key) + [Environment]::NewLine))
    if ((Get-ShellValue $Key) -cne $value) {
        Write-Host "CHECK    ${Key}: saved, but a new PowerShell does not get the value yet"; return 1
    }
    Write-Host "ADDED    ${Key}: open a new PowerShell window to use it"
    return 0
}

function Invoke-Update([string]$Key) {
    if (-not (Test-Path -LiteralPath (Get-StorePath $Key))) {
        Write-Host "STOP     ${Key}: nothing stored; use add, or move"; return 1
    }
    if (@(Get-Entries @($Key) | Where-Object { -not $_.FromStore }).Count) {
        Write-Host "STOP     ${Key}: the profile does not read the stored value; run switch first"; return 1
    }
    $value = Read-Value $Key
    if ($null -eq $value) { return 1 }
    if (-not (Set-Stored $Key $value)) { Write-Host "FAILED   ${Key}: run update again"; return 1 }
    Write-Host "UPDATED  ${Key}: open a new PowerShell window and restart programs that use it"
    return 0
}

# Refuses to leave a broken lookup or to drop the only copy by accident.
function Invoke-Remove([string]$Key, [string]$Place) {
    $entries = @(Get-Entries @($Key))
    $path = Get-StorePath $Key
    $exists = Test-Path -LiteralPath $path
    $stored = Get-Stored $Key
    if (($Place -eq 'file' -and -not $entries.Count) -or ($Place -eq 'store' -and -not $exists) -or
        (-not $entries.Count -and -not $exists)) {
        Write-Host "STOP     ${Key}: not found there"; return 1
    }
    if ($Place -eq 'store' -and @($entries | Where-Object { $_.FromStore }).Count) {
        Write-Host "STOP     ${Key}: the profile still reads it; use -From both, or restore first"; return 1
    }
    $onlyCopy = @($entries | Where-Object { -not $_.FromStore -and ($null -eq $_.Value -or $_.Value -cne $stored) })
    if ($Place -eq 'file' -and $onlyCopy.Count) {
        Write-Host "STOP     ${Key}: no matching stored copy; run copy first, or use -From both"; return 1
    }
    $what = @{ file = 'its line in the profile'; store = 'its stored value'
        both = 'its line and its stored value' }[$Place]
    if (-not (Confirm-Name $Key $what)) { Write-Host "KEPT     ${Key}: nothing was deleted"; return 1 }
    if ($Place -ne 'store' -and $entries.Count) {
        $skip = @($entries | ForEach-Object { $_.Index }); $lines = Read-Lines
        Write-Lines @(for ($i = 0; $i -lt $lines.Count; $i++) { if ($skip -notcontains $i) { $lines[$i] } })
    }
    if ($Place -ne 'file' -and $exists) { Remove-Item -LiteralPath $path }
    Write-Host "REMOVED  ${Key}: $what"
    return 0
}

# Fake keys, temporary profile and temporary store. Nothing of the owner's is read or changed.
function Invoke-SelfTest {
    $fake = [ordered]@{
        ZZ_SELFTEST_ONE_KEY = 'fake-simple-12345'; ZZ_SELFTEST_TWO_KEY = 'fake+with/slash=and=='
        ZZ_SELFTEST_THREE_KEY = 'fake with spaces & symbols #!%'; ZZ_SELFTEST_FOUR_KEY = 'fake_' + ('x9Y' * 60)
        ZZ_SELFTEST_FIVE_KEY = "fake'single'quote"
    }
    $folder = Join-Path ([IO.Path]::GetTempPath()) ('keychain-secrets-' + [guid]::NewGuid().ToString('N'))
    [void](New-Item -ItemType Directory -Path $folder)
    try {
        $script:Store = Join-Path $folder 'store'
        $script:StoreText = $script:Store
        $script:ProfilePath = Join-Path $folder 'profile.ps1'
        $body = -join @($fake.Keys | ForEach-Object { '$env:' + $_ + ' = "' + $fake[$_] + "`"`r`n" })
        $original = "# before`r`n$body# after`r`n"
        [IO.File]::WriteAllText($ProfilePath, $original)
        $ok = (Invoke-Copy @()) -eq 0 -and [IO.File]::ReadAllText($ProfilePath) -ceq $original
        foreach ($key in $fake.Keys) { if ((Invoke-Switch $key) -ne 0) { $ok = $false } }
        $text = [IO.File]::ReadAllText($ProfilePath)
        foreach ($key in $fake.Keys) {
            if ($text.Contains($fake[$key]) -or (Get-ShellValue $key) -cne $fake[$key]) { $ok = $false }
            $file = [IO.File]::ReadAllText((Get-StorePath $key))
            $plainHex = [BitConverter]::ToString([Text.Encoding]::Unicode.GetBytes($fake[$key])).Replace('-', '')
            if ((Test-Windows) -and ($file.Contains($fake[$key]) -or $file -match $plainHex)) { $ok = $false }
        }
        foreach ($key in $fake.Keys) { if ((Invoke-Restore $key) -ne 0) { $ok = $false } }
        if ([IO.File]::ReadAllText($ProfilePath) -cne $original) { $ok = $false }
    } finally { Remove-Item -LiteralPath $folder -Recurse -Force }
    $result = if ($ok) { 'PASSED' } else { 'FAILED' }
    Write-Host "`nSELFTEST $result. Fake keys removed; your profile was not touched."
    if (-not (Test-Windows)) { Write-Host 'NOTE     not Windows: this checked the logic, not the encryption.' }
    return [int](-not $ok)
}

$testing = $env:KEYCHAIN_SECRETS_UNENCRYPTED_TEST -eq '1'
if ($Command -ne 'selftest' -and -not (Test-Windows) -and -not $testing) {
    Write-Host 'ERROR: values are only encrypted on Windows. On macOS or WSL use keychain_secrets.py.'
    exit 2
}
if (@($Name | Where-Object { $_ -notmatch '^[A-Za-z_][A-Za-z0-9_]*$' }).Count) {
    Write-Host 'ERROR: give variable names only, never values.'; exit 2
}
if ($Command -notin 'list', 'selftest', 'copy' -and $Name.Count -ne 1) {
    Write-Host "ERROR: $Command needs exactly one key name."; exit 2
}
if ($Command -eq 'copy' -and [bool]$All -eq [bool]$Name.Count) {
    Write-Host 'ERROR: copy needs key names, or -All.'; exit 2
}
if ($Command -eq 'remove' -and -not $From) { Write-Host 'ERROR: remove needs -From file, store or both.'; exit 2 }

switch ($Command) {
    'list' { exit (Invoke-List) }
    'copy' { exit (Invoke-Copy $Name) }
    'switch' { exit (Invoke-Switch $Name[0]) }
    'move' { exit (Invoke-Move $Name[0]) }
    'restore' { exit (Invoke-Restore $Name[0]) }
    'add' { exit (Invoke-Add $Name[0]) }
    'update' { exit (Invoke-Update $Name[0]) }
    'remove' { exit (Invoke-Remove $Name[0] $From) }
    'selftest' { exit (Invoke-SelfTest) }
}
