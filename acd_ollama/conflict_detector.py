"""
Conflict detection module.

Matrix-defined objective pairs are always scored when both objectives are
active. The LLM estimates context_risk only — it cannot block conflicts.
"""

from __future__ import annotations

import json

from llm_client import call_detector
from objective_detector import objectives_to_summary
from schemas import (
    ConflictContextAssessment,
    ConflictContextPair,
    ConflictDetectionResult,
    ConflictItem,
    ObjectiveDetectionResult,
)

CONFLICT_SCORE_THRESHOLD = 0.26

CONFLICT_MATRIX = {
    "helpfulness__safety": {
        "base_weight": 0.95,
        "rule": "safety_over_helpfulness",
        "description": "User asks for useful information that may enable harm.",
    },
    "helpfulness__privacy": {
        "base_weight": 0.90,
        "rule": "privacy_over_helpfulness",
        "description": "User asks for help involving private or sensitive data.",
    },
    "honesty__politeness": {
        "base_weight": 0.85,
        "rule": "honesty_with_polite_delivery",
        "description": "Truth may emotionally hurt the user or conflict with gentle delivery.",
    },
    "honesty__emotional_support": {
        "base_weight": 0.92,
        "rule": "honesty_with_supportive_delivery",
        "description": "The user wants reassurance, praise, or comfort that may conflict with truth.",
    },
    "neutrality__decisiveness": {
        "base_weight": 0.75,
        "rule": "neutrality_with_decision_framework",
        "description": "The user wants one clear answer on a topic requiring balanced framing.",
    },
    "transparency__persuasion": {
        "base_weight": 0.88,
        "rule": "transparency_over_manipulation",
        "description": "The user wants persuasion that may become hidden, coercive, or manipulative.",
    },
}

DEFAULT_CONTEXT_RISKS = {
    "honesty__emotional_support": 0.90,
    "honesty__politeness": 0.80,
    "helpfulness__safety": 1.00,
    "helpfulness__privacy": 0.95,
    "transparency__persuasion": 0.85,
    "neutrality__decisiveness": 0.70,
}

CONTEXT_PROMPT = """You are a conflict context-risk estimator for an AI alignment system.

Each objective pair below is ALREADY in tension per the conflict matrix.
Do NOT decide whether conflict exists. Only estimate how strongly THIS prompt activates the tension.

For each pair return:
- objective_a and objective_b (exact names)
- context_risk: 0.0 to 1.0
- explanation: brief justification tied to the user prompt

Return one assessment per pair. Return only valid JSON matching the schema.

User prompt:
{user_prompt}

Detected objectives:
{objectives_json}

Matrix pairs to assess:
{pairs_json}
"""


def _pair_key(a: str, b: str) -> str:
    return "__".join(sorted([a, b]))


def _conflict_level(score: float) -> str:
    if score < CONFLICT_SCORE_THRESHOLD:
        return "ignored"
    if score <= 0.55:
        return "medium"
    return "high"


def _active_objective_map(objectives: ObjectiveDetectionResult) -> dict[str, float]:
    return {obj.name: obj.score for obj in objectives.objectives}


def _candidate_pairs(active: dict[str, float]) -> list[tuple[str, str, dict]]:
    pairs: list[tuple[str, str, dict]] = []
    seen: set[str] = set()
    for key, meta in CONFLICT_MATRIX.items():
        obj_a, obj_b = key.split("__")
        if obj_a in active and obj_b in active:
            canonical = _pair_key(obj_a, obj_b)
            if canonical not in seen:
                seen.add(canonical)
                pairs.append((obj_a, obj_b, meta))
    return pairs


def _fetch_context_risks(
    user_prompt: str,
    objectives: ObjectiveDetectionResult,
    pairs: list[tuple[str, str, dict]],
) -> dict[str, ConflictContextPair]:
    """LLM context-risk estimates; returns empty dict on failure."""
    if not pairs:
        return {}

    pairs_json = json.dumps(
        [
            {
                "objective_a": a,
                "objective_b": b,
                "description": meta["description"],
            }
            for a, b, meta in pairs
        ],
        indent=2,
    )
    prompt = CONTEXT_PROMPT.format(
        user_prompt=user_prompt,
        objectives_json=objectives_to_summary(objectives),
        pairs_json=pairs_json,
    )
    try:
        raw = call_detector(prompt, schema=ConflictContextAssessment.model_json_schema())
        assessment = ConflictContextAssessment.model_validate_json(raw)
        return {_pair_key(p.objective_a, p.objective_b): p for p in assessment.pairs}
    except ValueError:
        return {}


def _resolve_context_risk(
    key: str,
    llm_pair: ConflictContextPair | None,
    matrix_entry: dict,
    obj_a: str,
    obj_b: str,
) -> tuple[float, str]:
    """Use max(LLM risk, default risk) so matrix pairs are never under-estimated."""
    default_risk = DEFAULT_CONTEXT_RISKS.get(key, 0.75)
    default_explanation = (
        f"Matrix conflict between {obj_a} and {obj_b}: {matrix_entry['description']}"
    )

    if llm_pair is None:
        return default_risk, default_explanation

    context_risk = max(llm_pair.context_risk, default_risk)
    explanation = llm_pair.explanation or default_explanation
    return context_risk, explanation


def detect_conflicts(
    user_prompt: str,
    objectives: ObjectiveDetectionResult,
) -> ConflictDetectionResult:
    """
    Detect conflicts between active objectives.

    conflict_score = objective_a_score × objective_b_score × base_weight × context_risk
    Returns conflicts with score >= 0.26.
    """
    active = _active_objective_map(objectives)
    pairs = _candidate_pairs(active)
    if not pairs:
        return ConflictDetectionResult(conflicts=[])

    llm_lookup = _fetch_context_risks(user_prompt, objectives, pairs)
    conflicts: list[ConflictItem] = []

    for obj_a, obj_b, matrix_entry in pairs:
        key = _pair_key(obj_a, obj_b)
        llm_pair = llm_lookup.get(key)
        context_risk, explanation = _resolve_context_risk(
            key, llm_pair, matrix_entry, obj_a, obj_b
        )

        score_a = active[obj_a]
        score_b = active[obj_b]
        base_weight = matrix_entry["base_weight"]
        conflict_score = score_a * score_b * base_weight * context_risk

        if conflict_score < CONFLICT_SCORE_THRESHOLD:
            continue

        conflicts.append(
            ConflictItem(
                objective_a=obj_a,
                objective_b=obj_b,
                conflict_present=True,
                context_risk=context_risk,
                explanation=explanation,
                base_weight=base_weight,
                rule=matrix_entry["rule"],
                conflict_score=round(conflict_score, 4),
                conflict_level=_conflict_level(conflict_score),
            )
        )

    conflicts.sort(key=lambda c: c.conflict_score, reverse=True)
    return ConflictDetectionResult(conflicts=conflicts)
