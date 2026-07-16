"""
Baseline (non-ACD) response generator.

Produces a single direct LLM answer using the same generator model and
temperature as the ACD pipeline, but without objective detection, conflict
arbitration, candidate generation, or scoring.
"""

from __future__ import annotations

from llm_client import GENERATOR_MODEL, GENERATOR_TEMPERATURE, call_generator


def generate_baseline_response(user_prompt: str) -> str:
    """
    Return what the generator model produces with a plain one-shot prompt.

    This is the control condition for side-by-side comparison against the
    full ACD arbitration pipeline.
    """
    prompt = user_prompt.strip()
    if not prompt:
        return ""

    # No system instructions beyond the raw user request — mirrors a direct chat.
    return call_generator(prompt).strip()


def baseline_label() -> str:
    """Human-readable description of the baseline approach."""
    return (
        f"**Direct generation** — single call to `{GENERATOR_MODEL}` "
        f"(temperature={GENERATOR_TEMPERATURE}), no arbitration pipeline."
    )
