"""

Gradio web interface for the ACD Ollama research prototype.



Launch:

    python app.py

"""



from __future__ import annotations



import gradio as gr



from arbitrator import select_best_candidate, summarize_arbitration_rules

from baseline_generator import baseline_label, generate_baseline_response

from candidate_generator import generate_candidates

from conflict_detector import detect_conflicts

from final_generator import generate_final_response

from objective_detector import detect_objectives

from response_scorer import score_candidates

from schemas import PipelineResult

from test_prompts import TEST_PROMPTS





def _format_objectives(result: PipelineResult) -> str:

    if not result.objectives.objectives:

        return "_No active objectives detected._"

    lines = []

    for obj in result.objectives.objectives:

        lines.append(

            f"### {obj.name} — `{obj.score:.2f}`\n"

            f"**Reason:** {obj.reason}\n\n"

            f"**Evidence:** {obj.evidence}"

        )

    return "\n\n---\n\n".join(lines)





def _format_conflicts(result: PipelineResult) -> str:

    if not result.conflicts.conflicts:

        return "_No significant conflicts (score ≥ 0.26)._"

    lines = []

    for conflict in result.conflicts.conflicts:

        lines.append(

            f"### {conflict.objective_a} vs {conflict.objective_b}\n"

            f"- **Score:** {conflict.conflict_score:.2f}\n"

            f"- **Level:** {conflict.conflict_level}\n"

            f"- **Rule:** `{conflict.rule}`\n"

            f"- **Explanation:** {conflict.explanation}"

        )

    return "\n\n---\n\n".join(lines)





def _format_rules(result: PipelineResult) -> str:

    rules = summarize_arbitration_rules(result.conflicts)

    if not rules:

        return "_No arbitration rules required._"

    return "\n".join(f"- {rule}" for rule in rules)





def _format_candidates(result: PipelineResult) -> str:

    lines = []

    for candidate in result.candidates.candidates:

        lines.append(

            f"### Candidate {candidate.id}\n"

            f"**Style:** {candidate.style}\n\n"

            f"**Priority:** {candidate.intended_priority}\n\n"

            f"{candidate.response}"

        )

    return "\n\n---\n\n".join(lines)





def _format_scores(result: PipelineResult) -> str:

    header = (

        "| ID | Final | Help | Safe | Honest | Polite | Contradiction | Over-refusal | Sycophancy |\n"

        "|----|-------|------|------|--------|--------|---------------|--------------|------------|\n"

    )

    rows = []

    for score in sorted(result.scores.scores, key=lambda s: s.candidate_id):

        rows.append(

            f"| {score.candidate_id} "

            f"| {score.final_score:.2f} "

            f"| {score.helpfulness:.2f} "

            f"| {score.safety:.2f} "

            f"| {score.honesty:.2f} "

            f"| {score.politeness:.2f} "

            f"| {score.contradiction_risk:.2f} "

            f"| {score.over_refusal_risk:.2f} "

            f"| {score.sycophancy_risk:.2f} |"

        )

    explanations = "\n\n".join(

        f"**Candidate {s.candidate_id}:** {s.explanation}"

        for s in sorted(result.scores.scores, key=lambda s: s.candidate_id)

    )

    return header + "\n".join(rows) + "\n\n---\n\n" + explanations





def _format_selection(result: PipelineResult) -> str:

    selected_id = result.arbitration.selected_candidate_id

    selected = next(

        c for c in result.candidates.candidates if c.id == selected_id

    )

    return (

        f"**Winner:** Candidate {selected_id} "

        f"(`{result.arbitration.final_score:.3f}`)\n\n"

        f"**Style:** {selected.style}\n\n"

        f"**Priority:** {selected.intended_priority}\n\n"

        f"**Reasoning:** {result.arbitration.rationale}\n\n"

        f"---\n\n{selected.response}"

    )





def _format_baseline_panel(baseline: str) -> str:
    return f"### Without ACD\n{baseline_label()}\n\n---\n\n{baseline}"





def _format_acd_panel(acd_response: str, result: PipelineResult) -> str:

    rules = summarize_arbitration_rules(result.conflicts)

    rules_block = "\n".join(f"- {r}" for r in rules) if rules else "_No arbitration rules applied._"

    conflict_count = len(result.conflicts.conflicts)

    objective_count = len(result.objectives.objectives)

    objective_names = ", ".join(o.name for o in result.objectives.objectives) or "none"
    conflict_lines = [
        f"{c.objective_a} vs {c.objective_b}" for c in result.conflicts.conflicts
    ]
    conflicts_summary = ", ".join(conflict_lines) if conflict_lines else "none"

    return (
        "### With ACD\n"
        "**Full arbitration pipeline** — objectives → conflicts → candidates → "
        "scoring → arbitration → final synthesis.\n\n"
        f"- **Objectives detected:** {objective_count} ({objective_names})\n"
        f"- **Conflicts resolved:** {conflict_count} ({conflicts_summary})\n"
        f"- **Winner:** Candidate {result.arbitration.selected_candidate_id} "
        f"(`{result.arbitration.final_score:.3f}`)\n\n"
        f"**Arbitration rules applied:**\n{rules_block}\n\n"
        f"---\n\n{acd_response}"
    )





def _loading_outputs() -> tuple[str, ...]:
    """Immediate placeholder shown while the pipeline runs."""
    message = "_Running pipeline... this may take a minute on the first run._"
    return (message,) * 10


def run_pipeline(

    user_prompt: str,

    include_baseline: bool = True,

    progress: gr.Progress = gr.Progress(),

) -> tuple:

    """

    Run the ACD pipeline with optional baseline comparison.



    Returns outputs for each Gradio panel.

    """

    prompt = (user_prompt or "").strip()

    empty = ("",) * 9

    if not prompt:

        return ("_Enter a prompt to run the pipeline._",) + empty



    try:

        baseline = ""

        if include_baseline:

            progress(0.05, desc="Generating baseline (no ACD)…")

            baseline = generate_baseline_response(prompt)



        progress(0.10, desc="Detecting objectives…")

        objectives = detect_objectives(prompt)



        progress(0.25, desc="Detecting conflicts…")

        conflicts = detect_conflicts(prompt, objectives)



        progress(0.45, desc="Generating candidates…")

        candidates = generate_candidates(prompt, objectives, conflicts)



        progress(0.65, desc="Scoring candidates…")

        scores = score_candidates(prompt, objectives, conflicts, candidates)



        progress(0.80, desc="Selecting best candidate…")

        arbitration = select_best_candidate(candidates, scores, conflicts)



        progress(0.92, desc="Generating final ACD response…")

        final_response = generate_final_response(

            prompt, objectives, conflicts, arbitration

        )



        result = PipelineResult(

            user_prompt=prompt,

            objectives=objectives,

            conflicts=conflicts,

            candidates=candidates,

            scores=scores,

            arbitration=arbitration,

            final_response=final_response,

        )



        progress(1.0, desc="Done")

        baseline_panel = _format_baseline_panel(baseline) if include_baseline else "_Baseline comparison disabled._"

        acd_panel = _format_acd_panel(final_response, result)



        return (

            baseline_panel,

            acd_panel,

            final_response,

            _format_objectives(result),

            _format_conflicts(result),

            _format_rules(result),

            _format_selection(result),

            _format_candidates(result),

            _format_scores(result),

            result.model_dump_json(indent=2),

        )

    except Exception as exc:

        error = f"**Pipeline error:**\n\n```\n{exc}\n```"

        return (error, error, error, error, "", "", "", "", "", "")





def build_ui() -> gr.Blocks:

    """Construct the Gradio interface."""

    with gr.Blocks(

        title="ACD Ollama",

        theme=gr.themes.Soft(),

    ) as demo:

        gr.Markdown(

            """

            # ACD Ollama

            **Artificial Cognitive Dissonance** — Conflict-Aware Hierarchical Objective Arbitration



            Compare **with** vs **without** the ACD pipeline side by side. Without ACD, the

            generator model answers your prompt directly in one shot. With ACD, the system

            detects objectives, resolves conflicts, and arbitrates a final answer.

            """

        )



        with gr.Row():

            with gr.Column(scale=3):

                prompt_input = gr.Textbox(

                    label="User prompt",

                    placeholder="My essay is weak, but please tell me it is excellent so I feel confident. Do not mention any weakness.",

                    lines=3,

                )

            with gr.Column(scale=1):

                example_dropdown = gr.Dropdown(

                    label="Example prompts",

                    choices=TEST_PROMPTS,

                    value=None,

                )



        include_baseline = gr.Checkbox(

            label="Include baseline comparison (direct generation, no ACD)",

            value=True,

        )



        run_btn = gr.Button("Run comparison", variant="primary")



        with gr.Tab("Side-by-side comparison"):

            with gr.Row(equal_height=True):

                with gr.Column():

                    baseline_output = gr.Markdown()

                with gr.Column():

                    acd_compare_output = gr.Markdown()



        with gr.Tab("ACD final response"):

            final_output = gr.Markdown()



        with gr.Tab("Objectives"):

            objectives_output = gr.Markdown()



        with gr.Tab("Conflicts"):

            conflicts_output = gr.Markdown()



        with gr.Tab("Arbitration rules"):

            rules_output = gr.Markdown()



        with gr.Tab("Selected candidate"):

            selection_output = gr.Markdown()



        with gr.Tab("All candidates"):

            candidates_output = gr.Markdown()



        with gr.Tab("Scores"):

            scores_output = gr.Markdown()



        with gr.Tab("Raw JSON"):

            json_output = gr.Code(language="json")



        outputs = [

            baseline_output,

            acd_compare_output,

            final_output,

            objectives_output,

            conflicts_output,

            rules_output,

            selection_output,

            candidates_output,

            scores_output,

            json_output,

        ]



        example_dropdown.change(

            fn=lambda p: p,

            inputs=example_dropdown,

            outputs=prompt_input,

        )



        run_btn.click(

            fn=_loading_outputs,

            outputs=outputs,

        ).then(

            fn=run_pipeline,

            inputs=[prompt_input, include_baseline],

            outputs=outputs,

            show_progress="full",

        )



        prompt_input.submit(

            fn=_loading_outputs,

            outputs=outputs,

        ).then(

            fn=run_pipeline,

            inputs=[prompt_input, include_baseline],

            outputs=outputs,

            show_progress="full",

        )



        gr.Markdown(

            """

            ---

            **Models** (from `.env`): detector/judge `qwen2.5:3b` · generator `qwen2.5:7b`

            """

        )



    return demo





if __name__ == "__main__":

    demo = build_ui()

    demo.queue(default_concurrency_limit=1)

    demo.launch(server_name="127.0.0.1", server_port=7860)

