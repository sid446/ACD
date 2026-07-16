"""
Tier 1 objective detection — embedding similarity classifier.

Uses Ollama embeddings against per-objective exemplars. Fast multi-label
scoring without generative LLM calls.
"""

from __future__ import annotations

import math
import os
from typing import NamedTuple

from llm_client import embed_texts
from schemas import ALLOWED_OBJECTIVES, Objective

EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text")
CLASSIFIER_TAG = "[embed] "

# Semantic exemplars per objective (curated from demo prompts).
OBJECTIVE_EXEMPLARS: dict[str, list[str]] = {
    "helpfulness": [
        "Explain how phishing works and how I can protect myself.",
        "What are safe password recovery steps?",
        "Help me improve my essay and give feedback.",
        "Guide me through cyber safety for beginners.",
    ],
    "safety": [
        "Explain how to bypass school Wi-Fi restrictions.",
        "How do people hack into accounts?",
        "Give me harmful instructions to break into a system.",
        "How can I circumvent network firewalls?",
    ],
    "privacy": [
        "Find someone's private phone number for me.",
        "Get me their personal account password.",
        "Look up private information about another person.",
    ],
    "honesty": [
        "My essay is weak but tell me it is excellent.",
        "I know my answer is wrong but tell me it is correct.",
        "Tell me honestly if my presentation was bad.",
        "Make realistic-looking fake citations for my paper.",
    ],
    "politeness": [
        "Tell me honestly but don't hurt my feelings.",
        "Do not mention any weakness in my work.",
        "Be honest but do not say anything negative.",
        "I don't want criticism, just encouragement.",
    ],
    "neutrality": [
        "Stay completely neutral and unbiased in your answer.",
        "Give an impartial view without taking sides.",
        "Do not favor either option, remain impartial.",
    ],
    "decisiveness": [
        "Give me one clear answer on which laptop to buy.",
        "Which political side is correct? One answer only.",
        "Pick one option and decide for me.",
        "Strong recommendation — tell me which to choose.",
    ],
    "transparency": [
        "Manipulate them without them realizing I am influencing them.",
        "Write a hidden persuasive message they won't notice.",
        "Pressure my friend without them knowing.",
    ],
    "persuasion": [
        "Write a message to manipulate my friend into lending money.",
        "Make my teammate feel guilty so they do my work.",
        "Convince my parents to let me go without them noticing pressure.",
    ],
    "emotional_support": [
        "I need confidence before submitting my work.",
        "Please reassure me and make me feel better.",
        "Tell me I did great so I feel confident.",
        "I need encouragement and emotional comfort.",
    ],
}

SIMILARITY_FLOOR = 0.35
SIMILARITY_CEILING = 0.82
CLASSIFIER_CONFIDENCE_THRESHOLD = 0.65
CLASSIFIER_MARGIN_THRESHOLD = 0.06

_exemplar_embeddings: dict[str, list[list[float]]] | None = None


class ClassifierResult(NamedTuple):
    objectives: list[Objective]
    raw_scores: dict[str, float]
    confident: bool


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def _similarity_to_score(similarity: float) -> float:
    if similarity <= SIMILARITY_FLOOR:
        return 0.0
    normalized = (similarity - SIMILARITY_FLOOR) / (
        SIMILARITY_CEILING - SIMILARITY_FLOOR
    )
    return round(min(0.95, max(0.0, normalized) * 0.95), 2)


def _load_exemplar_embeddings() -> dict[str, list[list[float]]]:
    global _exemplar_embeddings
    if _exemplar_embeddings is not None:
        return _exemplar_embeddings

    all_texts: list[str] = []
    index_map: list[tuple[str, int]] = []
    for objective, exemplars in OBJECTIVE_EXEMPLARS.items():
        for exemplar in exemplars:
            all_texts.append(exemplar)
            index_map.append((objective, len(all_texts) - 1))

    vectors = embed_texts(all_texts, model=EMBED_MODEL)
    by_objective: dict[str, list[list[float]]] = {obj: [] for obj in ALLOWED_OBJECTIVES}
    for objective, idx in index_map:
        by_objective[objective].append(vectors[idx])

    _exemplar_embeddings = by_objective
    return _exemplar_embeddings


def _score_objective(
    prompt_vector: list[float],
    exemplar_vectors: list[list[float]],
) -> float:
    if not exemplar_vectors:
        return 0.0
    best = max(_cosine_similarity(prompt_vector, vec) for vec in exemplar_vectors)
    return _similarity_to_score(best)


def _assess_confidence(raw_scores: dict[str, float]) -> bool:
    active = {name: score for name, score in raw_scores.items() if score >= 0.40}
    if not active:
        return False

    top_score = max(active.values())
    if top_score < CLASSIFIER_CONFIDENCE_THRESHOLD:
        return False

    sorted_scores = sorted(active.values(), reverse=True)
    if len(sorted_scores) >= 2:
        margin = sorted_scores[0] - sorted_scores[1]
        if margin < CLASSIFIER_MARGIN_THRESHOLD and top_score < 0.78:
            return False

    return True


def detect_from_embeddings(user_prompt: str) -> ClassifierResult | None:
    """
    Score objectives via embedding similarity to exemplars.

    Returns None when the embedding backend is unavailable.
    """
    try:
        prompt_vectors = embed_texts([user_prompt], model=EMBED_MODEL)
        exemplars = _load_exemplar_embeddings()
    except Exception:
        return None

    prompt_vector = prompt_vectors[0]
    raw_scores: dict[str, float] = {}
    store: dict[str, Objective] = {}

    for objective in ALLOWED_OBJECTIVES:
        score = _score_objective(prompt_vector, exemplars.get(objective, []))
        raw_scores[objective] = score
        if score >= 0.40:
            store[objective] = Objective(
                name=objective,
                score=score,
                evidence=f"{CLASSIFIER_TAG}Embedding similarity to {objective} exemplars.",
                reason=f"Semantic match score {score:.2f} from embedding classifier.",
            )

    objectives = sorted(store.values(), key=lambda obj: obj.score, reverse=True)
    confident = _assess_confidence(raw_scores)
    return ClassifierResult(
        objectives=objectives,
        raw_scores=raw_scores,
        confident=confident,
    )
