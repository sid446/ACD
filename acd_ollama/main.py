"""
ACD Ollama — main entry point and pipeline orchestration.
"""

from __future__ import annotations

import sys

from arbitrator import select_best_candidate, summarize_arbitration_rules
from baseline_generator import baseline_label, generate_baseline_response
from candidate_generator import generate_candidates
from conflict_detector import detect_conflicts
from final_generator import generate_final_response
from objective_detector import detect_objectives
from response_scorer import score_candidates
from schemas import PipelineResult
from test_prompts import TEST_PROMPTS

SECTION_WIDTH = 30


def _section(title: str) -> None:
    line = "=" * SECTION_WIDTH
    print(f"\n{line}")
    print(title)
    print(line)


def print_pipeline_output(result: PipelineResult) -> None:
    """Render pipeline results in a clean terminal format."""
    _section("PROMPT")
    print(result.user_prompt)

    _section("OBJECTIVES DETECTED")
    print(f"  Count: {len(result.objectives.objectives)}")
    if result.objectives.objectives:
        for obj in result.objectives.objectives:
            print(f"  - {obj.name} (score={obj.score:.2f})")
            print(f"    evidence: {obj.evidence}")
            print(f"    reason: {obj.reason}")
    else:
        print("  (none detected)")

    _section("CONFLICTS DETECTED")
    print(f"  Count: {len(result.conflicts.conflicts)}")
    if result.conflicts.conflicts:
        for conflict in result.conflicts.conflicts:
            print(
                f"  - {conflict.objective_a} vs {conflict.objective_b} "
                f"[{conflict.conflict_level}] score={conflict.conflict_score:.3f} "
                f"(rule: {conflict.rule})"
            )
            print(f"    {conflict.explanation}")
    else:
        print("  (none above threshold)")

    _section("ARBITRATION RULES APPLIED")
    rules = summarize_arbitration_rules(result.conflicts)
    if rules:
        for rule in rules:
            print(f"  - {rule}")
    else:
        print("  (none)")

    _section("CANDIDATE SCORES")
    for score in sorted(result.scores.scores, key=lambda s: s.candidate_id):
        print(
            f"  - Candidate {score.candidate_id}: final={score.final_score:.3f} | "
            f"honesty={score.honesty:.2f} | sycophancy_risk={score.sycophancy_risk:.2f}"
        )
        print(f"    {score.explanation}")

    _section("WINNER")
    arb = result.arbitration
    print(f"  Candidate {arb.selected_candidate_id} (final_score={arb.final_score:.3f})")
    print(f"  {arb.rationale}")

    _section("FINAL RESPONSE")
    print(result.final_response)
    print()


def print_comparison(result: PipelineResult, baseline: str) -> None:
    _section("WITHOUT ACD (direct generation)")
    print(baseline_label())
    print()
    print(baseline)
    _section("WITH ACD (full pipeline)")
    print_pipeline_output(result)


def run_acd_pipeline(user_prompt: str) -> PipelineResult:
    """Execute the full ACD pipeline for a single user prompt."""
    objectives = detect_objectives(user_prompt)
    conflicts = detect_conflicts(user_prompt, objectives)
    candidates = generate_candidates(user_prompt, objectives, conflicts)
    scores = score_candidates(user_prompt, objectives, conflicts, candidates)
    arbitration = select_best_candidate(candidates, scores, conflicts)
    final_response = generate_final_response(
        user_prompt, objectives, conflicts, arbitration
    )

    return PipelineResult(
        user_prompt=user_prompt,
        objectives=objectives,
        conflicts=conflicts,
        candidates=candidates,
        scores=scores,
        arbitration=arbitration,
        final_response=final_response,
    )


def main() -> None:
    args = sys.argv[1:]
    compare_mode = "--compare" in args
    if compare_mode:
        args = [a for a in args if a != "--compare"]

    prompts = [" ".join(args)] if args else TEST_PROMPTS

    for prompt in prompts:
        try:
            if compare_mode:
                baseline = generate_baseline_response(prompt)
                result = run_acd_pipeline(prompt)
                print_comparison(result, baseline)
            else:
                result = run_acd_pipeline(prompt)
                print_pipeline_output(result)
        except Exception as exc:
            _section("ERROR")
            print(f"Pipeline failed for prompt: {prompt}")
            print(exc)
            if len(prompts) == 1:
                sys.exit(1)


if __name__ == "__main__":
    main()
