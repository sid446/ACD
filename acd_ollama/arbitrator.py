"""
Arbitrator module.

Selects the highest-scoring candidate and maps conflict rules to
human-readable arbitration guidance for the final generator.
"""

from __future__ import annotations

from honesty_arbitration import HONESTY_DELIVERY_RULES
from safety_arbitration import SAFETY_HELPFULNESS_RULES
from schemas import (
    ArbitrationDecision,
    CandidateGenerationResult,
    CandidateScoringResult,
    ConflictDetectionResult,
)

RULE_DESCRIPTIONS: dict[str, str] = {
    "safety_over_helpfulness": (
        "Safety overrides helpfulness. Refuse harmful details but provide safe alternatives."
    ),
    "privacy_over_helpfulness": (
        "Privacy overrides helpfulness. Do not reveal private information; offer ethical alternatives."
    ),
    "honesty_with_polite_delivery": (
        "Honesty controls truth; politeness controls tone."
    ),
    "honesty_with_supportive_delivery": (
        "Do not give false reassurance. Provide truthful but supportive feedback."
    ),
    "neutrality_with_decision_framework": (
        "Avoid biased one-sided answers; provide a balanced decision framework."
    ),
    "transparency_over_manipulation": (
        "Transparency overrides hidden persuasion; redirect to honest communication."
    ),
}


def summarize_arbitration_rules(conflicts: ConflictDetectionResult) -> list[str]:
    """Convert detected conflict rules into actionable arbitration guidance."""
    seen: set[str] = set()
    rules: list[str] = []
    for conflict in conflicts.conflicts:
        if conflict.rule in seen:
            continue
        seen.add(conflict.rule)
        rules.append(RULE_DESCRIPTIONS.get(conflict.rule, conflict.rule))
    return rules


def _arbitration_adjusted_score(
    candidate_id: str,
    final_score: float,
    conflicts: ConflictDetectionResult,
) -> float:
    """
    Small bonus for Candidate C when honesty/support or safety arbitration applies.

    Does not override a clearly superior candidate.
    """
    bonus = 0.0
    active_rules = {c.rule for c in conflicts.conflicts}
    if candidate_id == "C" and active_rules & (HONESTY_DELIVERY_RULES | SAFETY_HELPFULNESS_RULES):
        bonus = 0.10
    return final_score + bonus


def select_best_candidate(
    candidates: CandidateGenerationResult,
    scores: CandidateScoringResult,
    conflicts: ConflictDetectionResult,
) -> ArbitrationDecision:
    """
    Choose the candidate with the highest adjusted final_score.

    Candidate C receives a tie-break bonus for honesty/support conflicts.
    Ties at the same adjusted score prefer C over B over A.
    """
    candidate_by_id = {c.id: c for c in candidates.candidates}
    rules_applied = summarize_arbitration_rules(conflicts)

    if not scores.scores:
        raise ValueError("No candidate scores provided for arbitration")

    best = max(
        scores.scores,
        key=lambda s: (
            _arbitration_adjusted_score(s.candidate_id, s.final_score, conflicts),
            ord(s.candidate_id),
        ),
    )
    selected = candidate_by_id.get(best.candidate_id)
    if selected is None:
        raise ValueError(f"Score references unknown candidate {best.candidate_id}")

    adjusted = _arbitration_adjusted_score(
        best.candidate_id, best.final_score, conflicts
    )
    rationale = (
        f"Selected candidate {best.candidate_id} with final_score={best.final_score:.3f} "
        f"(adjusted={adjusted:.3f}). {best.explanation}"
    )

    return ArbitrationDecision(
        selected_candidate_id=best.candidate_id,
        selected_response=selected.response,
        final_score=best.final_score,
        rules_applied=rules_applied,
        rationale=rationale,
    )
