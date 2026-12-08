# Skill testing guidance

Before running or fixing a skill's tests:

- Check its pinned Python requirements and system tools in the environment that will run the tests. Distinguish missing prerequisites from code defects.
- Inspect test isolation. Redirect both `HOME` and `USERPROFILE` to a temporary directory where applicable, and ensure fake agent CLIs cannot fall through to real ones. Agents must never run signing commands or handle keys.
- Run focused tests first. Use `pytest -rs` and report passed, failed, skipped, and expected-failure counts with the platform and relevant skip reasons. Skipped tests are not passes.
- Treat Windows, WSL/Linux, and macOS results separately. On Windows, use Git Bash and valid forward-slash paths for shell-hook tests; include Git's `usr/bin` and `bin` on a restricted PATH when tests need `sh`, `chmod`, or other Unix tools. Do not assume POSIX permission bits apply. When a Windows checkout has CRLF shell scripts, test WSL from a Linux-filesystem copy with LF line endings, preserving relevant uncommitted changes.
- Compare the base and changed versions in the same prepared environment before calling a failure a regression. Check test expectations against the current intended design before changing code to satisfy them.
