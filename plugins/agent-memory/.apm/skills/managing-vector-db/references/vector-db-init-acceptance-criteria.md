# Acceptance Criteria: Vector DB Init

**Chroma workflow only.** Check [backend selection](selection.md) first. For NumPy, SQLite or an application-owned format use [local workflows](local-indexes.md).

This skill MUST satisfy the following success metrics:

1. **Guided setup**: The agent interviews the user, then creates or merges the profile in the consumer project's `.agent/learning/vector_profiles.json`. For a default `wiki` profile it runs `scripts/init.py`, which asks no questions and keeps existing settings.
