---
name: managing-keychain-secrets
plugin: dev-utils
description: >
  Moves plain-text API keys, tokens and passwords out of ~/.zshrc, ~/.bashrc or a
  PowerShell profile into macOS Keychain or Windows encrypted storage (including WSL), one
  tested step at a time, so programs still read the same environment variables. Use when keys are exported in a shell startup file, when adding, checking or
  restoring a Keychain-backed key, or when asking for the Linux equivalent. Not for HuggingFace transfers, CI secrets, cloud key vaults or .env files.
allowed-tools: Bash, Read, Write
---

# Managing Keychain Secrets (`managing-keychain-secrets`)

The key moves to Keychain; one lookup line in `~/.zshrc` loads it into the same variable. Program code does not change.

## Contents

- [Critical Constraints](#critical-constraints) • [Quick start](#quick-start) • [Workflow](#workflow) • [Verification](#verification) • [References](#references)

## Critical Constraints

1. **Never show a value.** Do not open or print the startup file, run `security ... -w` on a real key, or put a value in a command, log or chat. Use `list`, which prints names only.
2. **The owner runs every command that changes a real key.** Give them the command. The agent may run `selftest` and `list`.
3. **Ask before each deletion.** Delete a key, line, Keychain entry or backup only after a clear yes for that exact item. An unclear answer is a no.
4. **One key at a time.** Test the program that uses a key before switching the next.
5. **State the limit.** This removes plain text from the file. Programs started from the terminal still receive the keys, and other programs running as the owner may be able to ask Keychain for them.
6. **Pick the script for the system.** macOS and WSL: `keychain_secrets.py`. Windows: `keychain-secrets.ps1`, same commands. Read [platforms.md](references/platforms.md) first on anything but macOS; those versions are not yet confirmed on a real Windows PC, so `selftest` must pass there.

## Quick start

macOS and WSL (Python 3.9+, standard library only). For Windows see [platforms.md](references/platforms.md#windows).

```bash
python3 scripts/keychain_secrets.py selftest                # fake keys, temporary file
python3 scripts/keychain_secrets.py list                    # names only, changes nothing
python3 scripts/keychain_secrets.py move EXAMPLE_API_KEY    # copy, swap the line, test, undo on failure
python3 scripts/keychain_secrets.py restore EXAMPLE_API_KEY # put the plain value back
```

```bash
python3 scripts/keychain_secrets.py add EXAMPLE_API_KEY     # new key: hidden prompt, adds the line
python3 scripts/keychain_secrets.py update EXAMPLE_API_KEY  # new value: Keychain only
python3 scripts/keychain_secrets.py remove EXAMPLE_API_KEY --from both   # or file, or keychain
```

`remove` asks the owner to type the name. `move` is `copy` then `switch`; run them apart to pause between. `copy --all` copies every key it can. `--file PATH`, placed before the command, selects another startup file.

## Workflow

1. Run `selftest`. Stop if it fails.
2. Run `list` and explain the results: `PLAIN` not copied, `COPIED` ready to switch, `DIFFERS` Keychain holds another value, `KEYCHAIN` done, `SAVED` Keychain only, `MISSING` lookup has no entry, `BY HAND` empty or built by the shell.
3. The owner runs `move` for one key. It never overwrites a Keychain entry and shows the state before and after.
4. The owner runs `list` again, opens a new terminal and tests the program that uses it.
5. If the program fails, the owner runs `restore`. Otherwise repeat step 3 for the next key.
6. For later changes, a rotating token or a high-risk key, read [usage-guide.md](references/usage-guide.md).

## Verification

`list` shows `KEYCHAIN` for each switched key, and the owner confirms each program works. Tests: `python3 -m pytest tests`. Check [acceptance-criteria.md](references/acceptance-criteria.md).

## References

- [platforms.md](references/platforms.md): macOS, Windows, WSL and Linux commands
- [usage-guide.md](references/usage-guide.md): add, update, remove, rotation, safer loading, problems
- [acceptance-criteria.md](references/acceptance-criteria.md): what must be true when finished
