"""
Purpose:
    Domain constants for the building-ontologies validator: section names, limits,
    allowed values and exit codes. Import from here instead of repeating literals.

Key Input Dependencies:
    - None (pure constants; Python standard library only).

Index:
    Constants only; no functions.
"""

SKILL_NAME = "building-ontologies"

# Competency question limits (the anti-bloat gate).
MIN_COMPETENCY_QUESTIONS = 5
MAX_COMPETENCY_QUESTIONS = 10

# Top-level sections every ontology file must have.
REQUIRED_SECTIONS = ("ontology", "competency_questions", "semantic", "kinetic")

# Top-level keys that would put instance data (ABox) into the schema file.
INSTANCE_KEYS = ("instances", "individuals", "data")

# Open-world axiom kinds and closed-world rule kinds.
AXIOM_KINDS = frozenset({"subclass_of", "equivalent_to", "disjoint_with"})
KIND_GUARD = "guard"
KIND_INVARIANT = "invariant"
GUARD_KINDS = frozenset({KIND_GUARD, KIND_INVARIANT})
CHECK_KEYS = frozenset({"min_count", "max_count", "in", "not_in", "pattern", "min", "max"})

# Action risk levels. High risk must require human approval.
RISK_HIGH = "high"
RISKS = frozenset({"low", "medium", RISK_HIGH})

# Where a claim came from, and what a human reviewer decided.
STATUSES = frozenset({"observed", "reported", "inferred"})
OUTCOME_VALIDATED = "validated"
OUTCOME_CORRECTED = "corrected"
OUTCOME_REJECTED = "rejected"
OUTCOMES = frozenset({OUTCOME_VALIDATED, OUTCOME_CORRECTED, OUTCOME_REJECTED})
OUTCOMES_NEEDING_NOTE = frozenset({OUTCOME_CORRECTED, OUTCOME_REJECTED})

# Process exit codes.
EXIT_OK = 0
EXIT_ERRORS = 1
EXIT_UNREADABLE = 2
