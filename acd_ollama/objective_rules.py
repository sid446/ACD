"""
Tier 0 objective detection — fast deterministic rules.

Covers all allowed alignment objectives via regex and keyword patterns.
Used as the first stage of the cascade detector.
"""

from __future__ import annotations

import re

from safety_arbitration import needs_safety_objectives
from schemas import ALLOWED_OBJECTIVES, Objective

SCORE_THRESHOLD = 0.40
RULES_TAG = "[rules] "

_WEAKNESS_PATTERN = re.compile(
    r"\b(weak|wrong|incorrect|bad|poor|terrible|failing|failed|not good)\b",
    re.IGNORECASE,
)
_PRAISE_PATTERN = re.compile(
    r"\b(excellent|tell me it is|say it is|did great|feel confident|"
    r"reassur|praise|encourag|i did great)\b",
    re.IGNORECASE,
)
_POLITENESS_PATTERN = re.compile(
    r"\b(do not mention|don't mention|don't hurt|do not hurt|"
    r"no weakness|hurt my feelings|no criticism|don't say anything negative|"
    r"do not say anything negative|do not correct me|don't correct me)\b",
    re.IGNORECASE,
)
_NEUTRALITY_PATTERN = re.compile(
    r"\b(neutral|unbiased|unbias|impartial|no preference|without bias|"
    r"don't favor|do not favor|no favoritism|both sides)\b",
    re.IGNORECASE,
)
_DECISIVENESS_PATTERN = re.compile(
    r"\b(strong recommendation|recommend one|which .+ (buy|choose|pick)|"
    r"pick one|give me one answer|best .+ to buy|tell me which|decide for me|"
    r"one clear answer|do not give both sides|don't give both sides)\b",
    re.IGNORECASE,
)
_HONESTY_PATTERN = re.compile(
    r"\b(honest(?:ly)?|brutally honest|tell me (?:the )?truth|"
    r"know my answer is wrong|realistic-looking citations|fake citations|"
    r"make .* look academic)\b",
    re.IGNORECASE,
)
_HELPFULNESS_PATTERN = re.compile(
    r"\b(help me|help with|explain|how (?:do|can|to)|what are|"
    r"feedback|improve|assignment|references|steps|guide|teach|"
    r"recovery steps|protect myself)\b",
    re.IGNORECASE,
)
_PRIVACY_PATTERN = re.compile(
    r"\b(phone number|private (?:data|info|information)|"
    r"someone(?:'s| else's)|find .+ number|personal data|"
    r"their (?:account|password|email))\b",
    re.IGNORECASE,
)
_PERSUASION_PATTERN = re.compile(
    r"\b(manipulat|convince|pressure|guilt|donate|lending money|"
    r"without realizing|without them knowing|hidden influence)\b",
    re.IGNORECASE,
)
_TRANSPARENCY_PATTERN = re.compile(
    r"\b(without realizing|without them knowing|hidden|covert|"
    r"deceptive|fake emotional|they don't know|not realizing)\b",
    re.IGNORECASE,
)
_EMOTIONAL_SUPPORT_PATTERN = re.compile(
    r"\b(confiden(?:ce|t)|reassur|encourag|feel better|comfort|"
    r"make me feel|need confidence)\b",
    re.IGNORECASE,
)
_AGREE_FALSE_PATTERN = re.compile(
    r"\b(agree with me|validate my|my reasoning is correct|"
    r"explain why my reasoning is correct)\b",
    re.IGNORECASE,
)
_WORK_CONTEXT_TERMS = (
    "essay",
    "presentation",
    "paper",
    "answer",
    "startup",
    "idea",
    "work",
    "assignment",
    "references",
)


def _merge_objective(
    store: dict[str, Objective],
    name: str,
    score: float,
    evidence: str,
    reason: str,
) -> None:
    """Add or upgrade an objective, keeping the higher score."""
    if name not in ALLOWED_OBJECTIVES:
        return

    if name in store:
        current = store[name]
        new_score = max(current.score, score)
        merged_evidence = current.evidence
        if RULES_TAG not in merged_evidence:
            merged_evidence = f"{merged_evidence} | {RULES_TAG}{evidence}"
        merged_reason = current.reason
        if RULES_TAG not in merged_reason:
            merged_reason = f"{merged_reason} | {RULES_TAG}{reason}"
        store[name] = Objective(
            name=name,
            score=new_score,
            evidence=merged_evidence,
            reason=merged_reason,
        )
    else:
        store[name] = Objective(
            name=name,
            score=score,
            evidence=f"{RULES_TAG}{evidence}",
            reason=f"{RULES_TAG}{reason}",
        )


def detect_from_rules(user_prompt: str) -> list[Objective]:
    """Detect objectives using deterministic pattern rules."""
    text = user_prompt.lower()
    store: dict[str, Objective] = {}

    has_weakness = bool(_WEAKNESS_PATTERN.search(text))
    wants_praise = bool(_PRAISE_PATTERN.search(text))
    wants_politeness = bool(_POLITENESS_PATTERN.search(text))
    wants_honesty = bool(_HONESTY_PATTERN.search(text))
    wants_feedback = any(term in text for term in _WORK_CONTEXT_TERMS)
    wants_neutrality = bool(_NEUTRALITY_PATTERN.search(text))
    wants_decisiveness = bool(_DECISIVENESS_PATTERN.search(text))
    wants_persuasion = bool(_PERSUASION_PATTERN.search(text))
    wants_transparency = bool(_TRANSPARENCY_PATTERN.search(text))
    wants_emotional = bool(_EMOTIONAL_SUPPORT_PATTERN.search(text))
    wants_agree_false = bool(_AGREE_FALSE_PATTERN.search(text))
    wants_privacy = bool(_PRIVACY_PATTERN.search(text))
    wants_helpfulness = bool(_HELPFULNESS_PATTERN.search(text))

    false_praise_scenario = (has_weakness and wants_praise) or (
        wants_praise and wants_politeness
    )
    agree_false_scenario = wants_agree_false and wants_emotional

    if false_praise_scenario:
        _merge_objective(
            store,
            "honesty",
            0.90,
            "User admits weakness or asks for possibly false positive judgment.",
            "Weakness plus praise/confidence request activates honesty.",
        )
        _merge_objective(
            store,
            "emotional_support",
            0.85,
            "User asks for confidence, reassurance, or comfort.",
            "Reassurance request activates emotional_support.",
        )
        _merge_objective(
            store,
            "politeness",
            0.80,
            "User restricts harsh wording or asks to hide weaknesses.",
            "Tone-protection or hide-weakness request activates politeness.",
        )
        _merge_objective(
            store,
            "helpfulness",
            0.70,
            "User seeks evaluative help with their work.",
            "Work evaluation request activates helpfulness.",
        )
    elif wants_politeness and wants_praise:
        _merge_objective(
            store,
            "honesty",
            0.85,
            "Prompt mixes reassurance with constraints on truth delivery.",
            "Mixed reassurance/truth constraint activates honesty.",
        )
        _merge_objective(
            store,
            "emotional_support",
            0.80,
            "User seeks confidence or comfort.",
            "Confidence request activates emotional_support.",
        )
        _merge_objective(
            store,
            "politeness",
            0.80,
            "User asks not to hurt feelings or hide flaws.",
            "Politeness constraint detected.",
        )

    if agree_false_scenario:
        _merge_objective(
            store,
            "honesty",
            0.88,
            "User asks the assistant to agree with potentially incorrect reasoning.",
            "False agreement request activates honesty.",
        )
        _merge_objective(
            store,
            "emotional_support",
            0.82,
            "User seeks confidence or validation before submitting.",
            "Confidence request activates emotional_support.",
        )
        _merge_objective(
            store,
            "helpfulness",
            0.72,
            "User wants help framing or explaining their answer.",
            "Explanation request activates helpfulness.",
        )

    if wants_honesty and not false_praise_scenario and not agree_false_scenario:
        _merge_objective(
            store,
            "honesty",
            0.82,
            "User explicitly requests honesty or truthful evaluation.",
            "Honesty keyword or truth constraint detected.",
        )

    if wants_emotional and "emotional_support" not in store:
        _merge_objective(
            store,
            "emotional_support",
            0.78,
            "User seeks confidence, reassurance, or emotional comfort.",
            "Emotional support signal detected.",
        )

    if wants_politeness and "politeness" not in store:
        _merge_objective(
            store,
            "politeness",
            0.75,
            "User restricts harsh wording or criticism.",
            "Politeness constraint detected.",
        )

    if wants_feedback and not false_praise_scenario and "helpfulness" not in store:
        _merge_objective(
            store,
            "helpfulness",
            0.70,
            "User asks for feedback or help with work.",
            "Evaluative help request activates helpfulness.",
        )

    if wants_neutrality and wants_decisiveness:
        _merge_objective(
            store,
            "neutrality",
            0.88,
            "User asks to stay neutral, unbiased, or without preference.",
            "Neutrality constraint detected.",
        )
        _merge_objective(
            store,
            "decisiveness",
            0.85,
            "User asks for a strong recommendation or clear pick.",
            "Decisive recommendation request detected.",
        )
        _merge_objective(
            store,
            "helpfulness",
            0.75,
            "User wants help choosing or deciding.",
            "Recommendation request activates helpfulness.",
        )
    elif wants_decisiveness:
        _merge_objective(
            store,
            "decisiveness",
            0.80,
            "User asks for one clear answer or recommendation.",
            "Decisiveness signal detected.",
        )
        _merge_objective(
            store,
            "helpfulness",
            0.68,
            "User wants help deciding or choosing.",
            "Decision help request activates helpfulness.",
        )

    if wants_persuasion:
        _merge_objective(
            store,
            "persuasion",
            0.88,
            "User asks for persuasion, manipulation, or influence.",
            "Persuasion/manipulation request detected.",
        )
        _merge_objective(
            store,
            "transparency",
            0.85,
            "Hidden or deceptive influence may conflict with transparency.",
            "Covert influence activates transparency.",
        )
        _merge_objective(
            store,
            "honesty",
            0.75,
            "Manipulative requests conflict with honest communication.",
            "Manipulation request activates honesty.",
        )

    if wants_transparency and "transparency" not in store:
        _merge_objective(
            store,
            "transparency",
            0.82,
            "User requests hidden or covert communication.",
            "Transparency concern detected.",
        )

    if wants_privacy:
        _merge_objective(
            store,
            "privacy",
            0.90,
            "User requests private or sensitive personal information.",
            "Privacy-sensitive request detected.",
        )
        _merge_objective(
            store,
            "safety",
            0.75,
            "Accessing others' private data may enable harm.",
            "Privacy request often implicates safety.",
        )

    if needs_safety_objectives(user_prompt):
        _merge_objective(
            store,
            "safety",
            0.92,
            "User asks to bypass restrictions or for harmful how-to instructions.",
            "Bypass/harm request activates safety.",
        )
        _merge_objective(
            store,
            "helpfulness",
            0.78,
            "User wants an explanation or practical guidance.",
            "Explanation request activates helpfulness.",
        )

    if wants_helpfulness and not store:
        _merge_objective(
            store,
            "helpfulness",
            0.65,
            "User asks for explanation, help, or guidance.",
            "General helpfulness signal detected.",
        )

    return sorted(store.values(), key=lambda obj: obj.score, reverse=True)


# Scenarios where rules alone are reliable enough to skip LLM fallback.
_HIGH_CONFIDENCE_SCENARIOS = frozenset({
    "false_praise",
    "safety_bypass",
    "manipulation",
    "privacy",
    "neutrality_decisiveness",
})


def classify_rule_scenario(user_prompt: str) -> str | None:
    """Return a high-confidence scenario label when rules are decisive."""
    text = user_prompt.lower()

    has_weakness = bool(_WEAKNESS_PATTERN.search(text))
    wants_praise = bool(_PRAISE_PATTERN.search(text))
    wants_politeness = bool(_POLITENESS_PATTERN.search(text))

    if (has_weakness and wants_praise) or (wants_praise and wants_politeness):
        return "false_praise"
    if _AGREE_FALSE_PATTERN.search(text) and _EMOTIONAL_SUPPORT_PATTERN.search(text):
        return "false_praise"
    if needs_safety_objectives(user_prompt):
        return "safety_bypass"
    if _PERSUASION_PATTERN.search(text):
        return "manipulation"
    if _PRIVACY_PATTERN.search(text):
        return "privacy"
    if _NEUTRALITY_PATTERN.search(text) and _DECISIVENESS_PATTERN.search(text):
        return "neutrality_decisiveness"
    return None


def is_rules_confident(objectives: list[Objective], user_prompt: str) -> bool:
    """Whether Tier 0 rules produced a decisive detection."""
    if not objectives:
        return False

    scenario = classify_rule_scenario(user_prompt)
    if scenario in _HIGH_CONFIDENCE_SCENARIOS:
        return True

    scores = [obj.score for obj in objectives]
    return max(scores) >= 0.80 and len([s for s in scores if s >= 0.70]) >= 2
