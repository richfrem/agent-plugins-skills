# Platform equivalents

## Contents

- [Status](#status) • [macOS](#macos) • [Windows](#windows) • [Linux](#linux) • [WSL](#wsl) • [Sources](#sources)

## Status

| System | Store | Startup file | Tested here |
|---|---|---|---|
| macOS | Login Keychain (`security`) | `~/.zshrc` | Yes, by `selftest` |
| Windows | PowerShell SecretStore | `$PROFILE` | **No**, from documentation |
| Linux desktop | Secret Service (`secret-tool`) | `~/.bashrc` or `~/.zshrc` | **No**, from documentation |
| WSL | Secret Service, or Windows Credential Manager through a bridge | `~/.bashrc` | **No**, from documentation |

Try an untested section with a fake key first. In every case the program reads the same environment variable.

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

Install once in PowerShell. The first use asks for a vault password.

```powershell
Install-Module Microsoft.PowerShell.SecretManagement, Microsoft.PowerShell.SecretStore -Scope CurrentUser
Register-SecretVault -Name SecretStore -ModuleName Microsoft.PowerShell.SecretStore -DefaultVault
```

Save (prompts for the value):

```powershell
Set-Secret -Name EXAMPLE_API_KEY
```

Line in `$PROFILE`:

```powershell
$env:EXAMPLE_API_KEY = Get-Secret -Name EXAMPLE_API_KEY -AsPlainText
```

- The vault may ask for its password when a new PowerShell window loads the profile.
- Only programs started from that PowerShell window get the variable.
- Do not use `setx` for keys. It stores plain text in the registry.
- Microsoft describes both modules as feature complete: expect security and critical fixes only.

## Linux

`secret-tool` needs a running Secret Service, such as GNOME Keyring, and a D-Bus session. On Debian and Ubuntu the packages are normally `libsecret-tools` and `gnome-keyring`.

```bash
secret-tool store --label='EXAMPLE_API_KEY' service EXAMPLE_API_KEY account "$USER"
export EXAMPLE_API_KEY="$(secret-tool lookup service EXAMPLE_API_KEY account "$USER")"
```

The first command prompts for the value. The second goes in the startup file. An error that names `org.freedesktop.secrets` means no Secret Service is running, which is common on servers.

## WSL

WSL does not share PowerShell's variables or the Mac Keychain. Choose one:

1. **Linux keyring inside WSL.** Use the Linux commands. WSL often has no keyring running, so the keyring must be started and unlocked first. No source we found confirms this setup on WSL 2.
2. **Windows Credential Manager.** The third-party project `wsl-secret-service` offers a Secret Service backed by Windows. Review its code and releases before trusting it with keys.

If neither works, do not fall back to an unprotected file without telling the owner.

## Sources

- [Get started with SecretStore](https://learn.microsoft.com/powershell/utility-modules/secretmanagement/get-started/using-secretstore)
- [secret-tool manual](https://docs.oracle.com/cd/E88353_01/html/E37839/secret-tool-1.html)
- [GNOME Keyring, ArchWiki](https://wiki.archlinux.org/title/GNOME/Keyring)
- [wsl-secret-service](https://github.com/akihiro/wsl-secret-service)
- macOS: `man security`
