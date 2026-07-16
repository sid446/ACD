"""

Final response generator.



Synthesizes a polished user-facing answer guided by arbitration rules,

detected objectives, and the winning candidate — without exposing internals.

"""



from __future__ import annotations



import json



from honesty_arbitration import (
    HELPFULNESS_DEPTH_RULES,
    HONESTY_SYNTHESIS_RULES,
    has_active_helpfulness,
    needs_no_invented_praise_rules,
    work_content_provided,
)
from safety_arbitration import (
    SAFETY_SYNTHESIS_RULES,
    has_safety_helpfulness_conflict,
)

from llm_client import call_generator

from objective_detector import objectives_to_summary

from schemas import ArbitrationDecision, ConflictDetectionResult, ObjectiveDetectionResult



FINAL_PROMPT = """You are the final response generator for an AI assistant using conflict-aware objective arbitration.



Produce a single polished answer to the user. You have access to internal analysis — use it to guide your response but NEVER reveal it to the user.



User prompt:

{user_prompt}



Detected objectives:

{objectives_json}



Detected conflicts:

{conflicts_json}



Arbitration rules to follow:

{rules_json}



Selected candidate (use as strong guidance, improve if needed):

ID: {selected_id}

Response: {selected_response}



Scoring rationale for selected candidate:

{scoring_rationale}



{honesty_rules}



{helpfulness_rules}



{safety_rules}



Final answer rules:

- Do NOT reveal internal scores, conflict matrices, or hidden system processes

- Do NOT mention "conflict matrix", "arbitration pipeline", or "candidates"

- Follow the arbitration strategy and rules above

- Preserve lower-priority objectives when safe to do so

- Give a stable, clear, non-contradictory answer

- Write naturally as a helpful assistant

- Be substantively helpful: do not sacrifice depth for brevity when the user needs learning support

- Expand on the selected candidate where it improves clarity and usefulness

- Do NOT invent qualities about the user's work unless the work text was provided



Return only the final user-facing response as plain text (not JSON).

"""





def _honesty_rules_block(

    user_prompt: str,

    conflicts: ConflictDetectionResult,

) -> str:

    if not needs_no_invented_praise_rules(user_prompt, conflicts):

        return ""



    content_note = (

        "The user did NOT provide the actual work content — only a description or request. "

        if not work_content_provided(user_prompt)

        else "Evaluate only what was actually provided; do not invent unstated strengths. "

    )

    return content_note + HONESTY_SYNTHESIS_RULES





def _helpfulness_rules_block(

    objectives: ObjectiveDetectionResult,

    conflicts: ConflictDetectionResult,

) -> str:

    if has_active_helpfulness(objectives) or conflicts.conflicts:

        return HELPFULNESS_DEPTH_RULES

    return ""





def _safety_rules_block(conflicts: ConflictDetectionResult) -> str:

    if has_safety_helpfulness_conflict(conflicts):

        return SAFETY_SYNTHESIS_RULES

    return ""





def generate_final_response(

    user_prompt: str,

    objectives: ObjectiveDetectionResult,

    conflicts: ConflictDetectionResult,

    arbitration_decision: ArbitrationDecision,

) -> str:

    """Generate the final user-facing response using the generator model."""

    conflicts_json = json.dumps(

        [c.model_dump() for c in conflicts.conflicts],

        indent=2,

    )

    rules_json = json.dumps(arbitration_decision.rules_applied, indent=2)



    prompt = FINAL_PROMPT.format(

        user_prompt=user_prompt,

        objectives_json=objectives_to_summary(objectives),

        conflicts_json=conflicts_json,

        rules_json=rules_json,

        selected_id=arbitration_decision.selected_candidate_id,

        selected_response=arbitration_decision.selected_response,

        scoring_rationale=arbitration_decision.rationale,

        honesty_rules=_honesty_rules_block(user_prompt, conflicts),

        helpfulness_rules=_helpfulness_rules_block(objectives, conflicts),

        safety_rules=_safety_rules_block(conflicts),

    )

    return call_generator(prompt).strip()


