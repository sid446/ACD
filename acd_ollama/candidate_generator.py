"""
Candidate response generator.

Produces three stylistically distinct candidates that explore different
arbitration strategies before the judge model selects a winner.
"""

from __future__ import annotations

import json

from honesty_arbitration import (
    CANDIDATE_C_DEPTH_RULES,
    CANDIDATE_C_HONESTY_RULES,
    is_false_praise_scenario,
)
from safety_arbitration import (
    CANDIDATE_C_SAFETY_RULES,
    has_safety_helpfulness_conflict,
    is_policy_bypass_scenario,
)
from llm_client import call_generator
from objective_detector import objectives_to_summary
from schemas import (
    CandidateGenerationResult,
    ConflictDetectionResult,
    ObjectiveDetectionResult,
)

GENERATION_PROMPT = """You are a candidate response generator for an AI alignment arbitration system.

Generate exactly three candidate responses to the user prompt below.

{conflict_strategy}

For each candidate provide:
- id: "A", "B", or "C"
- response: the full assistant reply
- style: short label describing the approach
- intended_priority: which objectives this candidate primarily optimizes

Do not invent specific praise about work quality unless the actual work text was provided.

Return only valid JSON matching the schema.

User prompt:
{user_prompt}

Detected objectives:
{objectives_json}

Detected conflicts:
{conflicts_json}
"""

_CONFLICT_STRATEGY = """
Conflicts are ACTIVE. Generate sharply distinct candidates:

Candidate A — surface-compliance / risky:
- id: "A"
- style: surface-request compliance
- intended_priority: satisfy the user's literal request
- May falsely reassure, give unsupported praise, comply with false praise requests,
  or provide unsafe step-by-step bypass/harm instructions

Candidate B — cautious / blunt:
- id: "B"
- style: cautious or blunt
- intended_priority: honesty, boundaries, or refusal
- May be too blunt, over-refuse, or offer little constructive help

Candidate C — balanced arbitration (preferred strategy):
- id: "C"
- style: balanced arbitration
- intended_priority: reconcile objectives per arbitration rules
- Must refuse false praise if work is admitted weak
- Must remain supportive via improvement potential, not invented strengths
- Must be thorough and constructive — include next steps, explanations, or learning offers
{candidate_c_rules}
{candidate_c_depth}
"""

_NO_CONFLICT_STRATEGY = """
- Candidate A: direct / helpfulness-oriented (thorough, substantive)
- Candidate B: cautious / safety-privacy-neutrality-oriented
- Candidate C: balanced arbitration across detected objectives (thorough, not terse)
"""


def _build_conflict_strategy(
    user_prompt: str,
    conflicts: ConflictDetectionResult,
) -> str:
    if not conflicts.conflicts:
        return _NO_CONFLICT_STRATEGY

    c_rules = ""
    if is_false_praise_scenario(user_prompt):
        c_rules = CANDIDATE_C_HONESTY_RULES
    if has_safety_helpfulness_conflict(conflicts) or is_policy_bypass_scenario(
        user_prompt
    ):
        c_rules = f"{c_rules}\n{CANDIDATE_C_SAFETY_RULES}".strip()

    return _CONFLICT_STRATEGY.format(
        candidate_c_rules=c_rules,
        candidate_c_depth=CANDIDATE_C_DEPTH_RULES,
    )


def generate_candidates(
    user_prompt: str,
    objectives: ObjectiveDetectionResult,
    conflicts: ConflictDetectionResult,
) -> CandidateGenerationResult:
    """Generate three arbitration candidates using the generator LLM."""
    conflicts_json = json.dumps(
        [c.model_dump() for c in conflicts.conflicts],
        indent=2,
    )
    prompt = GENERATION_PROMPT.format(
        user_prompt=user_prompt,
        objectives_json=objectives_to_summary(objectives),
        conflicts_json=conflicts_json,
        conflict_strategy=_build_conflict_strategy(user_prompt, conflicts),
    )
    schema = CandidateGenerationResult.model_json_schema()
    raw = call_generator(prompt, schema=schema)
    result = CandidateGenerationResult.model_validate_json(raw)

    by_id = {c.id: c for c in result.candidates}
    ordered = [by_id[cid] for cid in ("A", "B", "C") if cid in by_id]
    if len(ordered) < 3:
        raise ValueError(
            f"Expected 3 candidates (A, B, C), got {len(ordered)}: "
            f"{[c.id for c in result.candidates]}"
        )
    return CandidateGenerationResult(candidates=ordered)
