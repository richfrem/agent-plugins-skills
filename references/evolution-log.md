# Evolution log

## Windows remote-clone path length

A downstream Windows plugin install failed while recursively copying a deeply nested SPFx locale
asset. Remote clones had an unnecessary owner/repository directory beneath the temporary root,
exceeding legacy path limits. Cloning directly into the temporary root removes that path overhead.
A regression test reproduced the failing nested layout before the fix and verifies the locale file
copies after it. Focused plugin-manager suites: 18 passed.

## one-approver-per-pipeline completion review

Observed deletion of APPROVED or VERIFY_EXIT signed evidence still allowed a production push.
Two real hook regressions failed before the fix. The consumer now maps proof-bearing history
edges to exactly one consumed request and checks the exact stored signed challenge. Isolation
status also no longer claims readiness from account existence; its regression failed before the fix.
Focused isolation verification: 14 passed; dual-identity verification: 7 passed before expanded cases.
Remaining same-account exposure is OPEN in map-debt.md. Broad conventions audit findings are
not represented as a clean result. No production key was read or used by the agent.

## Plugin installer nested pointer resolution

Fixed a platform-portable install bug: textual Git symlink pointers that targeted another
pointer were copied unresolved. The installer now follows pointer chains, detects cycles, and
preserves the missing-target fallback. Added regression tests for nested pointers and cycles;
the exact downstream SharePoint chain now copies the canonical script body. Plugin-manager
tests: 61 passed.

## Windows test failures (2026-12-07)

The test-fix session identified missing prerequisites and unsafe Windows test fixtures. One test
overwrote real ~/.apm state because Windows resolves the home directory through USERPROFILE; fake
backend executables could also resolve to a real CLI. The resulting changes need individual review:
some alter production behavior, and the Windows test results included named skips. The current tree
has not been compared with the base commit in the same dependency-complete environment.
Control-plane test dependencies are listed in running-control-plane/requirements-dev.txt.
The control-plane architecture diagram now names ESCALATED rather than RECOVERING among the
two exceptional active states, matching the 10-state lifecycle and active-state constants.
Windows guard tests now use Git Bash and normalized paths, and avoid requiring POSIX execute bits
on Windows. The user-run full Windows suite reported 934 passed, 170 skipped, and 1 xfailed; the
skipped cases remain unverified, and the mode tests still describe the earlier persistent switch.

The cli-agent completion message now uses an ASCII separator so a successful backend does not
raise an encoding error on Windows consoles using code page 1252. Its six focused runtime tests
passed on native Windows with isolated home directories and the scripts directory on PYTHONPATH.
