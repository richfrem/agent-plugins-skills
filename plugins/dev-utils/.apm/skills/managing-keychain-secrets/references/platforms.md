# Platform equivalents

## Contents

- [Status](#status) • [macOS](#macos) • [Windows](#windows) • [Linux](#linux) • [WSL](#wsl) • [Sources](#sources)

## Status

| System | Run | Values kept in | Startup file | Tested |
|---|---|---|---|---|
| macOS | `keychain_secrets.py` | Login Keychain | `~/.zshrc` | Yes, on a real Mac |
| Windows | `keychain-secrets.ps1` | `~/.shell-secrets`, encrypted by Windows | `$PROFILE` | Logic only, with PowerShell 7 on a Mac. **Not yet on Windows** |
| WSL | `keychain_secrets.py` | Same Windows files | `~/.bashrc` or `~/.zshrc` | Logic only, simulated. **Not yet in WSL** |
| Linux | No script; commands below | Secret Service | `~/.bashrc` or `~/.zshrc` | **No**, from documentation |

On Windows and WSL, run `selftest` first and stop if it fails. In every case programs read the same environment variable.

## macOS

Save (prompts for the value; keep `-w` last):

```bash
security add-generic-password -U -a "$USER" -s "EXAMPLE_API_KEY" -w
```

Line in `~/.zshrc`:

```bash
export EXAMPLE_API_KEY="$(security find-generic-password -a "$USER" -s "EXAMPLE_API_KEY" -w)"
```

## Windows

Nothing to install. In the skill folder:

```powershell
.\scripts\keychain-secrets.ps1 selftest
.\scripts\keychain-secrets.ps1 list
.\scripts\keychain-secrets.ps1 move EXAMPLE_API_KEY
.\scripts\keychain-secrets.ps1 restore EXAMPLE_API_KEY
.\scripts\keychain-secrets.ps1 add EXAMPLE_API_KEY
.\scripts\keychain-secrets.ps1 update EXAMPLE_API_KEY
.\scripts\keychain-secrets.ps1 remove EXAMPLE_API_KEY -From both   # or file, or store
```

`copy -All`, `copy NAME` and `switch NAME` also work. `list` says `STORED` where the Mac says `KEYCHAIN`. The line left in the profile:

```powershell
$env:EXAMPLE_API_KEY = [Net.NetworkCredential]::new('', (Get-Content "$HOME/.shell-secrets/EXAMPLE_API_KEY.txt" | ConvertTo-SecureString)).Password
```

- Windows (DPAPI) encrypts each value for this user on this PC. The files cannot be opened on another PC, so keep the original key in a password manager.
- Windows PowerShell and PowerShell 7 have different profiles. Run the script in the one you use, or pass `-ProfilePath`.
- If Windows says running scripts is disabled, the profile does not load either. The owner decides whether to change the execution policy.
- The script reads the profile only. Keys set with `setx` or in System Properties are plain text in the registry; `add` them here, then the owner removes the old variable.
- Only programs started from PowerShell get the variable.
- Alternative: Microsoft's SecretManagement and SecretStore modules. They need installing, and by default ask for a vault password.

## Linux

`secret-tool` needs a running Secret Service, such as GNOME Keyring, and a D-Bus session. On Debian and Ubuntu the packages are normally `libsecret-tools` and `gnome-keyring`.

```bash
secret-tool store --label='EXAMPLE_API_KEY' service EXAMPLE_API_KEY account "$USER"
export EXAMPLE_API_KEY="$(secret-tool lookup service EXAMPLE_API_KEY account "$USER")"
```

The first command prompts for the value. The second goes in the startup file. An error that names `org.freedesktop.secrets` means no Secret Service is running, which is common on servers.

## WSL

Use the same commands as on the Mac:

```bash
python3 scripts/keychain_secrets.py selftest
python3 scripts/keychain_secrets.py move EXAMPLE_API_KEY
```

The script detects WSL, asks Windows to encrypt the value, and writes a lookup line that calls `powershell.exe`.

- WSL and Windows share `~/.shell-secrets` in the Windows home folder. Removing a stored value affects both.
- It needs WSL interop: `powershell.exe` must be on `PATH`.
- Each lookup starts PowerShell, so every key makes a new terminal slower to open. With many keys, load them only when needed ([usage-guide.md](usage-guide.md#high-risk-keys)).

## Sources

- [Get started with SecretStore](https://learn.microsoft.com/powershell/utility-modules/secretmanagement/get-started/using-secretstore)
- [secret-tool manual](https://docs.oracle.com/cd/E88353_01/html/E37839/secret-tool-1.html)
- [GNOME Keyring, ArchWiki](https://wiki.archlinux.org/title/GNOME/Keyring)
- [ConvertFrom-SecureString](https://learn.microsoft.com/powershell/module/microsoft.powershell.security/convertfrom-securestring): encrypted by DPAPI on Windows, not encrypted elsewhere
- [WSL interop](https://learn.microsoft.com/windows/dev-environment/wsl-interop)
- macOS: `man security`
