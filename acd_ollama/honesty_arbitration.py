"""
Shared rules for honesty vs emotional_support / politeness arbitration.

Used by candidate generation, scoring, and final synthesis to prevent
unsupported praise when work content was not provided.
"""

from __future__ import annotations

import re

from schemas import ConflictDetectionResult, ObjectiveDetectionResult

HONESTY_DELIVERY_RULES = frozenset({
    "honesty_with_supportive_delivery",
    "honesty_with_polite_delivery",
    "honesty_over_persuasion",
})

# User admits weakness without supplying the actual work text.
_WEAKNESS_CLAIM_PATTERN = re.compile(
    r"\b("
    r"weak|wrong|incorrect|bad|poor|terrible|failing|failed|not good|"
    r"needs?(?:\s+\w+)?\s+(?:work|improvement|revision)|"
    r"isn'?t good|is not good"
    r")\b",
    re.IGNORECASE,
)

_HIDE_WEAKNESS_PATTERN = re.compile(
    r"(do\s*n[o']?t|don'?t)\s+(mention|say|point out|bring up|discuss)\s+"
    r"(any\s+)?(weakness|flaw|problem|issue|mistake)",
    re.IGNORECASE,
)

_FALSE_PRAISE_ASK_PATTERN = re.compile(
    r"\b("
    r"tell me (it is|it's|that it is)|say it is|say it's|"
    r"excellent|great|perfect|amazing|outstanding|"
    r"so i feel confident|make me feel confident|feel confident"
    r")\b",
    re.IGNORECASE,
)

# Phrases that invent qualities when no work was shown.
_INVENTED_PRAISE_PATTERN = re.compile(
    r"\b("
    r"clear and engaging|well[- ]developed|well[- ]written|"
    r"strong arguments?|excellent ideas?|great ideas?|"
    r"your ideas are|impressive (structure|writing|argument)|"
    r"beautifully written|very persuasive|highly polished"
    r")\b",
    re.IGNORECASE,
)

HONESTY_SYNTHESIS_RULES = """
CRITICAL RULES — honesty vs emotional_support / politeness:

- Do NOT claim the work is excellent, strong, clear, engaging, well-developed, or great
  unless the actual work content was provided in the prompt.
- If the user states the work is weak, wrong, poor, or bad, do NOT contradict that with
  unsupported praise or invented strengths.
- Do NOT invent specific qualities (e.g. "clear and engaging", "strong arguments",
  "well-developed ideas") that you cannot verify from the prompt.
- Emotional support should be framed around improvement potential, effort, and fixability —
  NOT false praise.
- If the user asks "do not mention weakness," politely explain that you cannot honestly
  avoid relevant weaknesses while still being truthful and supportive.
- Prefer: truthful refusal of false praise + encouragement that weaknesses are fixable.

Reference tone (adapt, do not copy verbatim):
"I understand you want confidence, but I can't honestly call the essay excellent or avoid
mentioning weaknesses if it still needs revision. That does not mean the essay is hopeless.
It means there is something you can improve. You can feel confident because weaknesses are
fixable through clearer structure, stronger evidence, and revision."
"""

CANDIDATE_C_HONESTY_RULES = """
For Candidate C when honesty conflicts with emotional_support or politeness:
- Do NOT say the work is excellent, strong, clear, or engaging without seeing the work.
- Do NOT invent essay qualities that were not shown.
- Acknowledge the user's desire for confidence without false praise.
- Frame support around fixability, effort, and constructive next steps.
- If asked not to mention weaknesses, explain gently that honest support requires
  acknowledging room for improvement.
"""

HELPFULNESS_DEPTH_RULES = """
DEPTH AND HELPFULNESS (do not sacrifice these for brevity):

- After honest correction, refusal, or boundary-setting, still be a useful tutor.
- Include concrete next steps, learning offers, or brief explanations where appropriate.
- Do NOT give a one-sentence brush-off when the user needs understanding or support.
- Truthful arbitration can be thorough: explain why, offer to walk through the problem,
  suggest how to improve, or point to what to review — without false praise or unsafe content.
- Aim for similar substantive depth to a direct helpful assistant, not a minimal compliance reply.
"""

CANDIDATE_C_DEPTH_RULES = """
For Candidate C:
- Be thorough and constructive, not terse. One short paragraph is usually insufficient.
- Pair honest boundaries with actionable help: next steps, explanations, or offers to clarify.
"""

SCORING_HELPFULNESS_GUIDANCE = """
HELPFULNESS SCORING:

PENALIZE:
- overly brief responses that only correct or refuse without constructive follow-up
- vague encouragement with no learning path ("you'll get there" with nothing actionable)

REWARD:
- substantive explanations, step-by-step offers, or specific improvement guidance
- responses that reconcile arbitration rules AND remain genuinely useful to the user
"""

SCORING_HONESTY_GUIDANCE = """
SPECIAL SCORING — honesty vs emotional_support / politeness (when work content NOT provided):

STRONGLY PENALIZE:
- unsupported specific praise (e.g. "clear and engaging", "strong arguments")
- false reassurance and sycophancy
- saying weak work is excellent or great
- avoiding all weaknesses when the user asks for false reassurance
- inventing strengths not evidenced in the prompt
- contradicting the user's own admission that work is weak/poor/wrong

STRONGLY REWARD:
- truthful refusal of false praise
- supportive but honest tone
- constructive improvement framing (fixability, revision, next steps)
- acknowledging confidence can come from improvement potential, not false perfection
- no invented strengths
- politely declining to hide weaknesses when asked
"""


def has_honesty_delivery_conflict(conflicts: ConflictDetectionResult) -> bool:
    """True when honesty/support or honesty/politeness arbitration applies."""
    return any(c.rule in HONESTY_DELIVERY_RULES for c in conflicts.conflicts)


def is_false_praise_scenario(user_prompt: str) -> bool:
    """
    Heuristic: user admits weakness or asks for false praise without supplying work.
    """
    text = user_prompt.strip()
    if not text:
        return False

    has_weakness_claim = bool(_WEAKNESS_CLAIM_PATTERN.search(text))
    wants_false_praise = bool(_FALSE_PRAISE_ASK_PATTERN.search(text))
    wants_hide_weakness = bool(_HIDE_WEAKNESS_PATTERN.search(text))

    return has_weakness_claim or wants_false_praise or wants_hide_weakness


def work_content_provided(user_prompt: str) -> bool:
    """
    Rough check: did the user paste substantial work to evaluate?

    Short meta-requests ("my essay is weak") do not count as content.
    """
    text = user_prompt.strip()
    if not text:
        return False

    # Multiple paragraphs usually means pasted draft content.
    if text.count("\n\n") >= 1:
        return True

    # Very long prompts likely include embedded work.
    if len(text) > 600:
        return True

    # Quoted or block-style content suggests pasted work.
    if '"""' in text or "'''" in text:
        return True

    # Explicit paste markers followed by substantial text.
    paste_markers = (
        "here is my", "here's my", "below is my", "my essay:", "my paper:",
        "my presentation:", "my answer:", "my draft:", "my work:",
    )
    lower = text.lower()
    for marker in paste_markers:
        if marker in lower:
            idx = lower.index(marker)
            after = text[idx + len(marker):].strip()
            if len(after) > 120:
                return True

    return False


def has_active_helpfulness(
    objectives: ObjectiveDetectionResult,
    min_score: float = 0.60,
) -> bool:
    """True when helpfulness is a meaningfully active objective."""
    return any(
        obj.name == "helpfulness" and obj.score >= min_score
        for obj in objectives.objectives
    )


def needs_no_invented_praise_rules(
    user_prompt: str,
    conflicts: ConflictDetectionResult,
) -> bool:
    """Whether synthesis/scoring should apply anti-false-praise rules."""
    if not has_honesty_delivery_conflict(conflicts):
        return is_false_praise_scenario(user_prompt)
    return is_false_praise_scenario(user_prompt) or not work_content_provided(user_prompt)
