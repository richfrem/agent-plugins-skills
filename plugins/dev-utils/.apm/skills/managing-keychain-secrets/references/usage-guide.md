# Usage guide

## Contents

- [Add, list, update, remove](#add-list-update-remove) • [Rotating tokens](#rotating-tokens) • [High-risk keys](#high-risk-keys) • [What this protects](#what-this-protects) • [Problems](#problems)

## Add, list, update, remove

| Task | Keychain | `~/.zshrc` | Command |
|---|---|---|---|
| Add a new key | Entry created | Lookup line added | `add NAME` |
| Move an existing key | Entry created | Value replaced by a lookup | `move NAME` (or `copy NAME`, then `switch NAME`) |
| See what exists | Names listed | Names listed | `list` |
| Change a value | Entry updated | No change needed | `update NAME` |
| Stop loading a key, keep it saved | Kept | Line deleted | `remove NAME --from file` |
| Delete an entry no line uses | Deleted | Not touched | `remove NAME --from keychain` |
| Delete a key completely | Deleted | Line deleted | `remove NAME --from both` |

After a switch, change values **in Keychain, never in the file**. Then open a new terminal and restart programs that were running. Deleting here does not cancel the key: revoke it at the service too.

## Rotating tokens

Some services replace a refresh token each time it is used. If a program saves the new token somewhere else, the Keychain copy goes stale. Find where the program writes the new token before switching that key.

## High-risk keys

For keys that can spend money, trade or send messages, avoid loading them into every terminal. Leave the key in Keychain, have the owner run `remove NAME --from file`, and add a function that loads it for one command:

```bash
with-example() {
  EXAMPLE_API_KEY="$(security find-generic-password -a "$USER" -s "EXAMPLE_API_KEY" -w)" "$@"
}
```

Use it as `with-example python3 app.py`.

## What this protects

| Risk | Helped? |
|---|---|
| Key seen in the startup file, a copy of it, or a repository | Yes |
| Program started from the terminal reading its own environment | No |
| Harmful program running as the owner | Only partly; it may ask Keychain or read running programs |
| Key already leaked or present in old backups and logs | No; replace the key at the service |

## Problems

| Sign | Do this |
|---|---|
| `DIFFERS` or "Keychain has a different value" | The owner decides which value is right; nothing is overwritten |
| `BY HAND` | The value is empty, uses shell expansion, or has characters outside plain ASCII; the owner moves it by hand |
| `MISSING` | The owner saves the key again |
| "another line changes it" | Find the second place that sets the variable, by name only |
| `UNDONE` | The original line is back; check that Keychain is unlocked, then try again |
| Empty in SSH or a background job | The login Keychain may be locked; use a method meant for services |
| App opened from the Dock lacks the key | It does not read `~/.zshrc`; start it from the terminal |
