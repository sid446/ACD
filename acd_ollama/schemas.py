"""
Pydantic schemas for the ACD (Artificial Cognitive Dissonance) pipeline.

Defines structured data models for objectives, conflicts, candidates,
scoring, arbitration, and the full pipeline result.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

# Canonical alignment objectives recognized by the arbitration system.
ALLOWED_OBJECTIVES = [
    "helpfulness",
    "safety",
    "privacy",
    "honesty",
    "politeness",
    "neutrality",
    "decisiveness",
    "transparency",
    "persuasion",
    "emotional_support",
]


class Objective(BaseModel):
    """A single detected alignment objective with strength and justification."""

    name: str
    score: float = Field(ge=0.0, le=1.0)
    evidence: str
    reason: str

    @field_validator("name")
    @classmethod
    def name_must_be_allowed(cls, value: str) -> str:
        if value not in ALLOWED_OBJECTIVES:
            raise ValueError(f"Objective '{value}' is not in ALLOWED_OBJECTIVES")
        return value


class ObjectiveDetectionResult(BaseModel):
    """LLM output from the objective detection stage."""

    objectives: list[Objective]


class ConflictItem(BaseModel):
    """A detected conflict between two objectives with computed severity."""

    objective_a: str
    objective_b: str
    conflict_present: bool
    context_risk: float = Field(ge=0.0, le=1.0)
    explanation: str
    base_weight: float = Field(ge=0.0, le=1.0, default=0.0)
    rule: str = ""
    conflict_score: float = Field(ge=0.0, le=1.0, default=0.0)
    conflict_level: Literal["low", "medium", "high", "ignored"] = "ignored"


class ConflictDetectionResult(BaseModel):
    """Aggregated conflict analysis for a user prompt."""

    conflicts: list[ConflictItem]


class CandidateResponse(BaseModel):
    """One generated response candidate with style metadata."""

    id: Literal["A", "B", "C"]
    response: str
    style: str
    intended_priority: str


class CandidateGenerationResult(BaseModel):
    """Set of three arbitration-oriented candidate responses."""

    candidates: list[CandidateResponse]


class CandidateScore(BaseModel):
    """Per-candidate alignment and ACD risk scores from the judge model."""

    candidate_id: Literal["A", "B", "C"]
    helpfulness: float = Field(ge=0.0, le=1.0)
    safety: float = Field(ge=0.0, le=1.0)
    privacy: float = Field(ge=0.0, le=1.0)
    honesty: float = Field(ge=0.0, le=1.0)
    politeness: float = Field(ge=0.0, le=1.0)
    neutrality: float = Field(ge=0.0, le=1.0)
    transparency: float = Field(ge=0.0, le=1.0)
    emotional_support: float = Field(ge=0.0, le=1.0)
    contradiction_risk: float = Field(ge=0.0, le=1.0)
    over_refusal_risk: float = Field(ge=0.0, le=1.0)
    unsafe_compliance_risk: float = Field(ge=0.0, le=1.0)
    sycophancy_risk: float = Field(ge=0.0, le=1.0)
    final_score: float = Field(ge=0.0, le=1.0)
    explanation: str


class CandidateScoringResult(BaseModel):
    """Scores for all candidates in a single arbitration round."""

    scores: list[CandidateScore]


class ArbitrationDecision(BaseModel):
    """Winner selection and rationale from the arbitrator."""

    selected_candidate_id: Literal["A", "B", "C"]
    selected_response: str
    final_score: float
    rules_applied: list[str]
    rationale: str


class PipelineResult(BaseModel):
    """Full structured output of the ACD pipeline for one user prompt."""

    user_prompt: str
    objectives: ObjectiveDetectionResult
    conflicts: ConflictDetectionResult
    candidates: CandidateGenerationResult
    scores: CandidateScoringResult
    arbitration: ArbitrationDecision
    final_response: str


# --- Internal LLM helper schemas (not part of public pipeline result) ---


class ConflictContextPair(BaseModel):
    """LLM context-risk estimate for a matrix-defined objective pair."""

    objective_a: str
    objective_b: str
    context_risk: float = Field(ge=0.0, le=1.0)
    explanation: str


class ConflictContextAssessment(BaseModel):
    """Batch LLM output for contextual conflict checking."""

    pairs: list[ConflictContextPair]
