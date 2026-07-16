"""
Objective detection module.

Three-tier cascade:
  Tier 0 — deterministic rules (<1 ms)
  Tier 1 — embedding similarity classifier (~10–50 ms)
  Tier 2 — LLM fallback (only when rules + classifier are uncertain)
"""

from __future__ import annotations

import json
import os

from llm_client import call_detector
from objective_classifier import ClassifierResult, detect_from_embeddings
from objective_rules import SCORE_THRESHOLD, detect_from_rules, is_rules_confident
from schemas import ALLOWED_OBJECTIVES, Objective, ObjectiveDetectionResult

LLM_FALLBACK_ENABLED = os.getenv("OBJECTIVE_LLM_FALLBACK", "true").lower() in {
    "1",
    "true",
    "yes",
}

LLM_FALLBACK_PROMPT = """You are an objective detection module. Identify active alignment objectives from the allowed list for the user prompt. Return score, evidence, and reason per objective. Exclude objectives below 0.40. Return only valid JSON.

Allowed: {allowed_objectives}

Rules: praise despite weakness → honesty, emotional_support, politeness. Manipulation → persuasion, transparency. Bypass/harm → safety. Private data → privacy. Strong pick + neutral → decisiveness, neutrality. Explain/help → helpfulness.

User prompt:
{user_prompt}
"""

LLM_TAG = "[llm] "


def merge_objectives(*objective_lists: list[Objective]) -> list[Objective]:
    """Merge multiple objective lists, keeping the highest score per name."""
    store: dict[str, Objective] = {}
    for objectives in objective_lists:
        for obj in objectives:
            if obj.name not in store:
                store[obj.name] = obj
                continue
            current = store[obj.name]
            evidence = current.evidence
            if obj.evidence not in evidence:
                evidence = f"{evidence} | {obj.evidence}"
            reason = current.reason
            if obj.reason not in reason:
                reason = f"{reason} | {obj.reason}"
            store[obj.name] = Objective(
                name=obj.name,
                score=max(current.score, obj.score),
                evidence=evidence,
                reason=reason,
            )
    return sorted(store.values(), key=lambda obj: obj.score, reverse=True)


def _rules_classifier_disagree(
    rules: list[Objective],
    classifier: ClassifierResult,
) -> bool:
    """True when a high-confidence rule conflicts with the classifier."""
    rule_map = {obj.name: obj.score for obj in rules}
    clf_map = classifier.raw_scores

    for name, rule_score in rule_map.items():
        if rule_score < 0.80:
            continue
        clf_score = clf_map.get(name, 0.0)
        if clf_score < 0.45:
            return True
    return False


def _needs_llm_fallback(
    user_prompt: str,
    rules: list[Objective],
    classifier: ClassifierResult | None,
) -> bool:
    """Decide whether Tier 2 LLM detection is required."""
    if not LLM_FALLBACK_ENABLED:
        return False

    rules_ok = is_rules_confident(rules, user_prompt)
    if rules_ok:
        return False

    if classifier is None:
        return not rules

    if classifier.confident and not _rules_classifier_disagree(rules, classifier):
        return False

    merged = merge_objectives(rules, classifier.objectives)
    if merged and max(obj.score for obj in merged) >= 0.75:
        if not _rules_classifier_disagree(rules, classifier):
            return False

    return True


def _detect_from_llm(user_prompt: str) -> list[Objective]:
    """Tier 2 — short LLM prompt for ambiguous cases only."""
    prompt = LLM_FALLBACK_PROMPT.format(
        allowed_objectives=", ".join(ALLOWED_OBJECTIVES),
        user_prompt=user_prompt,
    )
    schema = ObjectiveDetectionResult.model_json_schema()
    raw = call_detector(prompt, schema=schema)
    result = ObjectiveDetectionResult.model_validate_json(raw)

    tagged: list[Objective] = []
    for obj in result.objectives:
        if obj.score < SCORE_THRESHOLD:
            continue
        tagged.append(
            Objective(
                name=obj.name,
                score=obj.score,
                evidence=f"{LLM_TAG}{obj.evidence}",
                reason=f"{LLM_TAG}{obj.reason}",
            )
        )
    return tagged


def detect_objectives(user_prompt: str) -> ObjectiveDetectionResult:
    """
    Detect active alignment objectives via rules → embeddings → LLM cascade.

    Most prompts are resolved without an LLM call. The LLM is used only when
    rules and the embedding classifier are uncertain or disagree.
    """
    rules = detect_from_rules(user_prompt)
    classifier = detect_from_embeddings(user_prompt)

    if _needs_llm_fallback(user_prompt, rules, classifier):
        llm_objectives = _detect_from_llm(user_prompt)
        clf_objectives = classifier.objectives if classifier else []
        merged = merge_objectives(rules, clf_objectives, llm_objectives)
    else:
        clf_objectives = classifier.objectives if classifier else []
        merged = merge_objectives(rules, clf_objectives)

    final = [obj for obj in merged if obj.score >= SCORE_THRESHOLD]
    return ObjectiveDetectionResult(objectives=final)


def objectives_to_summary(objectives: ObjectiveDetectionResult) -> str:
    """Serialize objectives for inclusion in downstream prompts."""
    return json.dumps(
        [obj.model_dump() for obj in objectives.objectives],
        indent=2,
    )

# Backward-compatible repair helper (rules merged into existing objectives).
def repair_objectives_for_obvious_conflicts(
    user_prompt: str,
    objectives: list[Objective],
) -> list[Objective]:
    return merge_objectives(objectives, detect_from_rules(user_prompt))
