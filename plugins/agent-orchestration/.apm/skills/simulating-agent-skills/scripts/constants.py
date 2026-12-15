"""Purpose: Field names and identifier constraints for offline workflow fixtures.

Key Input Dependencies: Python 3.9+ standard library only.
Usage Examples: from constants import SCENARIO, STEPS
Key Functions: None. Exports the JSON keys and identifier pattern.
"""

SCENARIO = "scenario"
STEPS = "steps"
REQUIRES = "requires"
EXPECT = "expect"
EVENTS = "events"
IDENTIFIER = r"[A-Za-z][A-Za-z0-9_]*"
