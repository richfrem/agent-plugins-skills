"""
Purpose:
    Check that the building-ontologies rehearsal scenarios agree with their
    generated diagram, checklist, input hashes and fixture trace. This tests the
    scenario files only; it says nothing about how an agent behaves.

Key Input Dependencies:
    - The `simulating-agent-skills` source in this repository; pytest.

Usage:
    python3 -m pytest plugins/agent-ontology/tests/simulations -q
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent / "building-ontologies"
TOOLS = ROOT.parents[4] / "plugins/agent-orchestration/.apm/skills/simulating-agent-skills/scripts"
CASES = sorted(p.parent for p in ROOT.glob("*/scenario.json"))


# Run one rehearsal tool.
def _tool(script: str, *args: object) -> subprocess.CompletedProcess:
    """Run `script` from the rehearsal skill."""
    return subprocess.run([sys.executable, "-B", str(TOOLS / script), *map(str, args)], capture_output=True, text=True)


def test_three_scenarios_exist() -> None:
    """A moved folder must not turn the parametrized tests into silent passes."""
    assert len(CASES) == 3


@pytest.mark.parametrize("case", CASES, ids=lambda p: p.name)
def test_scenario_matches_generated_files(case: Path, tmp_path: Path) -> None:
    """Diagram, checklist, sealed inputs and fixture trace all match the contract."""
    scenario = case / "scenario.json"
    rendered = _tool("simulating_skill_workflows.py", scenario, "--render")
    assert rendered.returncode == 0 and rendered.stdout == (case / "workflow.mmd").read_text(encoding="utf-8")
    planned = _tool("simulating_skill_workflows.py", scenario)
    assert planned.returncode == 0 and planned.stdout == (case / "checklist.md").read_text(encoding="utf-8")
    sealed = _tool("evidence.py", case, "--seal")
    assert sealed.returncode == 0, sealed.stdout + sealed.stderr
    done = tmp_path / "checklist.md"
    done.write_text(planned.stdout.replace("[ ]", "[x]"), encoding="utf-8")
    replay = _tool("simulating_skill_workflows.py", scenario, "--mmd", case / "workflow.mmd",
                   "--trace", case / "fixture/trace.json", "--checklist", done)
    assert replay.returncode == 0, replay.stdout + replay.stderr


@pytest.mark.parametrize("case", CASES, ids=lambda p: p.name)
def test_skipped_step_fails_replay(case: Path, tmp_path: Path) -> None:
    """Negative control: leaving out one required step is a divergence."""
    trace = json.loads((case / "fixture/trace.json").read_text(encoding="utf-8"))
    del trace["events"][2]
    path = tmp_path / "trace.json"
    path.write_text(json.dumps(trace), encoding="utf-8")
    assert _tool("simulating_skill_workflows.py", case / "scenario.json", "--trace", path).returncode == 1


@pytest.mark.parametrize("case", CASES, ids=lambda p: p.name)
def test_role_card_separates_public_and_private(case: Path) -> None:
    """The worker brief must not give away the private notes."""
    card = (case / "role-card.md").read_text(encoding="utf-8")
    assert card.index("## Worker brief") < card.index("## Private simulated user notes") < card.index("## Observer")
