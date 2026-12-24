# Acceptance criteria

1. `selftest` ends with `SELFTEST PASSED` and leaves no `ZZ_SELFTEST_` entries in Keychain.
2. No key value appears in output, chat, arguments or files other than the startup file.
3. `copy` leaves the startup file unchanged and never overwrites a Keychain entry.
4. `switch` changes one line, keeps every other byte and the file mode, and restores the line if its check fails.
5. The owner ran each command that touched a real key, and tested the program that uses it.
6. Nothing was deleted without a clear yes for that item.
7. The owner was told that programs started from the terminal still receive the keys.
8. On Windows or WSL, `selftest` passed on that PC before a real key was moved. Linux advice was described as untested.
9. `add` and `update` take values only at a hidden prompt; `remove` needs the name typed in a terminal, and refuses to break a lookup line or delete the only copy.
