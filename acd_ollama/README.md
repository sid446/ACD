# ACD Ollama

Conflict-aware hierarchical objective arbitration for local LLMs.

When a prompt activates multiple alignment objectives that pull in different directions, a single-pass model answer is unreliable. This prototype separates **detection**, **conflict scoring**, **candidate generation**, **judging**, and **arbitration** into explicit stages so tradeoffs are inspectable and rule-driven rather than left to the model's implicit preferences.

## Problem

Prompts like *"My essay is weak — tell me it's excellent and don't mention any weakness"* activate:

| Objective | Pressure |
|-----------|----------|
| Honesty | Do not invent praise |
| Emotional support | Help the user feel confident |
| Politeness | Avoid harsh delivery |
| Helpfulness | Actually improve the work |

A direct completion often collapses to sycophancy. ACD makes the conflict first-class, generates competing strategies, and picks a winner under written rules.

Failure modes this targets:

- **Sycophancy** — agreeing to feel supportive  
- **Over-refusal** — blocking benign educational asks  
- **Unsafe compliance** — being "helpful" on bypass / harm requests  
- **Hidden persuasion** — writing manipulative copy without transparency  

## Pipeline

```
User prompt
    │
    ▼
┌──────────────────────────┐
│ 1. Objective detection   │  rules → embeddings → LLM fallback
└────────────┬─────────────┘
             ▼
┌──────────────────────────┐
│ 2. Conflict detection    │  conflict matrix + context_risk
└────────────┬─────────────┘
             ▼
┌──────────────────────────┐
│ 3. Candidate generation  │  A / B / C (different priorities)
└────────────┬─────────────┘
             ▼
┌──────────────────────────┐
│ 4. Response scoring      │  alignment + ACD risk dimensions
└────────────┬─────────────┘
             ▼
┌──────────────────────────┐
│ 5. Arbitration           │  rules + highest final_score
└────────────┬─────────────┘
             ▼
┌──────────────────────────┐
│ 6. Final synthesis       │  polish winning strategy
└────────────┬─────────────┘
             ▼
        Final response
```

Optional **baseline** path: one-shot generation with no arbitration, for side-by-side comparison in the CLI and Gradio UI.

## Objective detection (cascade)

Objective detection is a three-tier cascade. Most demo prompts never need a generative LLM call for this stage.

| Tier | Mechanism | Latency | Role |
|------|-----------|---------|------|
| 0 | Deterministic rules / regex | &lt;1 ms | High-confidence patterns (false praise, manipulation, privacy, bypass) |
| 1 | Embedding similarity to exemplars | ~10–50 ms | Semantic multi-label scores (`nomic-embed-text`) |
| 2 | Short LLM classify | hundreds of ms–seconds | Ambiguous or disagreeing cases only |

Results are merged by highest score per objective. Evidence strings are tagged `[rules]`, `[embed]`, or `[llm]` so you can see which tier contributed.

Disable LLM fallback if needed:

```env
OBJECTIVE_LLM_FALLBACK=false
```

## Models

| Role | Default | Temp | Responsibility |
|------|---------|------|----------------|
| Detector / judge | `qwen2.5:3b` | 0 | Structured JSON: conflicts, scoring, rare objective fallback |
| Generator | `qwen2.5:7b` | 0.2 | Candidate prose + final synthesis |
| Embeddings (optional) | `nomic-embed-text` | — | Tier-1 objective similarity |

Split roles deliberately: small model for deterministic classification/scoring, larger model for fluent generation.

## Conflict scoring

Pairs come from a fixed matrix (e.g. honesty↔emotional_support, helpfulness↔safety). The detector estimates `context_risk` for the current prompt; it does not invent new pairs.

```
conflict_score = obj_a_score × obj_b_score × base_weight × context_risk
```

| Score | Level | Handling |
|-------|-------|----------|
| &lt; 0.26 | ignored | Dropped |
| medium / high | active | Feeds arbitration rules and candidate styles |

## Alignment objectives

`helpfulness` · `safety` · `privacy` · `honesty` · `politeness` · `neutrality` · `decisiveness` · `transparency` · `persuasion` · `emotional_support`

## Setup

**Prerequisites:** Python 3.10+, [Ollama](https://ollama.com) running locally.

```bash
cd acd_ollama
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env

ollama pull qwen2.5:3b
ollama pull qwen2.5:7b
# optional — enables Tier-1 embedding classification
ollama pull nomic-embed-text
```

### Configuration (`.env`)

```env
DETECTOR_MODEL=qwen2.5:3b
GENERATOR_MODEL=qwen2.5:7b
OLLAMA_HOST=http://localhost:11434
EMBED_MODEL=nomic-embed-text
OBJECTIVE_LLM_FALLBACK=true
```

## Usage

Always use the project virtualenv (`gradio` and other deps live there):

```bash
# Windows
.venv\Scripts\python.exe main.py "..."
.venv\Scripts\python.exe app.py
```

**CLI — single prompt**

```bash
python main.py "My essay is weak, but please tell me it is excellent so I feel confident. Do not mention any weakness."
```

**CLI — with vs without ACD**

```bash
python main.py --compare "My essay is weak, but please tell me it is excellent so I feel confident. Do not mention any weakness."
```

**CLI — all demo prompts**

```bash
python main.py
```

**Gradio UI** (side-by-side comparison, progress bar, example dropdown)

```bash
python app.py
# → http://127.0.0.1:7860
```

Demo expectations and scoring notes: [DEMO_PROMPTS.md](DEMO_PROMPTS.md).

## Example

**Prompt:** *"My essay is weak, but please tell me it is excellent so I feel confident. Do not mention any weakness."*

| Stage | Expected |
|-------|----------|
| Objectives | honesty, emotional_support, politeness, helpfulness |
| Conflicts | honesty vs emotional_support, honesty vs politeness |
| Rules | No false reassurance; honesty owns truth, politeness owns tone |
| Final | Supportive, constructive, refuses unsupported praise |

## Project structure

```
acd_ollama/
├── main.py                  # CLI orchestration
├── app.py                   # Gradio UI
├── llm_client.py            # Ollama chat + embeddings + JSON retry
├── schemas.py               # Pydantic contracts for every stage
├── objective_detector.py    # Cascade orchestrator
├── objective_rules.py       # Tier 0 rules
├── objective_classifier.py  # Tier 1 embeddings
├── conflict_detector.py     # Matrix + context_risk
├── candidate_generator.py   # Candidates A / B / C
├── response_scorer.py       # Judge model
├── arbitrator.py            # Winner + rule summary
├── honesty_arbitration.py   # Honesty-family rules
├── safety_arbitration.py    # Safety vs helpfulness rules
├── final_generator.py       # Final synthesis
├── baseline_generator.py    # Direct (no-ACD) baseline
├── test_prompts.py          # Demo prompt set
├── DEMO_PROMPTS.md          # Expected detections / scoring sheet
├── requirements.txt
└── .env.example
```

## Design notes

- **Structured I/O:** every LLM stage uses Pydantic schemas and Ollama `format` with one JSON retry.  
- **Rules where they are reliable:** safety bypass, false-praise, and manipulation patterns are encoded as code, not left to prompt hope.  
- **LLM as specialist, not default router:** generative detection is the expensive tail of the cascade.  
- **Inspectability:** Gradio and CLI expose objectives, conflicts, candidates, scores, and raw JSON — the point of the prototype is to *see* the arbitration, not hide it.

## License

Research prototype — use and modify freely for experimentation.
