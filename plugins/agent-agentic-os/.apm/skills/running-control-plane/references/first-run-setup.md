# First-run setup for a governed job

When a user requests a governed job, check the target repository before intake.

1. Ensure the Python environment contains this skill’s pinned `requirements.txt` dependencies before running the probe. From this skill directory, run `python3 scripts/control_plane/installation_probe.py --target <project-path>` and inspect its state and missing substrate.
2. For `FRESH` or `PARTIAL_OR_DRIFTED`, invoke the installed `setting-up-agentic-os` skill by name and follow its `init` workflow to completion before resuming control-plane intake. Read that skill’s own instructions and let it direct its setup commands, read-only preflight, retrofit protections and verification; do not call its scripts directly from this skill. Preserve existing instructions and configuration. If that skill is unavailable, report the missing dependency. Do not treat missing setup as a blocked approval gate.
3. Once setup is complete, check mode with `python3 scripts/control_plane_mode.py status --target <project-path>`. Setup normally declares `on-demand`: unregistered work passes, while the requested registered job uses the governed workflow. A missing mode file reports `enabled`; that default alone does not prove setup is complete. Respect an explicitly configured mode and follow the mode workflow for changes.
4. Resume intake for the requested job. Human signing setup and signatures remain the human's responsibility; never enroll a key or sign on their behalf.

A status check or simulation alone does not request a repository retrofit. Do not silently modify a repository for a read-only status request.
