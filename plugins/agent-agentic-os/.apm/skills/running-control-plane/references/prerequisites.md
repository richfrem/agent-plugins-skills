# Prerequisites

Check these before running the scripts or tests. A missing item looks like a code failure.

## System tools

| Tool | Needed for | Check | Install |
|---|---|---|---|
| `sqlite3` command line tool | The two git guards read `context/control_plane.db` with it. Git for Windows and a default Ubuntu WSL may not include it | `sqlite3 --version` | Windows: `winget install SQLite.SQLite`. Debian or Ubuntu: `sudo apt install sqlite3` |
| `git` and `bash` | The guards and worktrees | `git --version`, `bash --version` | Windows: Git for Windows (use its `bash`, not the WSL launcher) |
| `ssh-keygen` (OpenSSH 8.1+) | Signed gates and simulations | `ssh -V` | Ships with macOS, Linux and Windows 10/11 |

## Python packages

From this skill's folder, in a virtual environment:

```bash
python3 -m pip install -r requirements.txt                              # run the skill
python3 -m pip install -r requirements.txt -r requirements-dev.txt      # also run its tests
```

## Windows

Installing these tools and packages does not make signed gates work on native Windows: the isolation check refuses there (`WINDOWS_ISOLATION_UNSUPPORTED`), including for the agent's simulation key. Use Linux or WSL, with the repository on the Linux filesystem, for signed runs and for the full test suite.
