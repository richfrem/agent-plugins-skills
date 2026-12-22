# Acceptance Criteria: Vector DB Launch

**Chroma workflow only.** Check [backend selection](selection.md) first. For NumPy, SQLite or an application-owned format use [local workflows](local-indexes.md).

This skill MUST satisfy the following success metrics:

1. **Service Verification**: The agent successfully verifies if port 8110 is active, resolving potential port collision conflicts before attempting to launch duplicate daemon processes.
