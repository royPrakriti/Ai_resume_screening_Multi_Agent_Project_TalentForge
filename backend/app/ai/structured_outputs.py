"""The exact shapes the AI must return (CONTRACTS.md section 5).

The model is forced to answer in these shapes ("structured output"), so we never parse free text.
Every field is required (nullable where "| None") because strict structured output needs that.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Evidence = list[str]
Level = Literal["high", "medium", "low"]
Rating = Literal["strong", "moderate", "limited", "unclear"]


class AIModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------- Agent 1: screening report ----------------

class SkillItem(AIModel):
    skill: str
    category: Literal["technical", "domain", "tool", "soft"]
    evidence: Evidence = Field(description="Exact quotes copied from the resume (max 300 characters each)")


class ExperienceItem(AIModel):
    role: str
    organization: str | None
    duration_text: str | None
    relevance: str = Field(description="Why this experience matters for the job")
    evidence: Evidence


class ProjectItem(AIModel):
    name: str
    description: str
    technologies: list[str]
    relevance: Level
    evidence: Evidence


class AchievementItem(AIModel):
    text: str
    evidence: Evidence


class TransferableSkillItem(AIModel):
    skill: str
    how_it_transfers: str
    evidence: Evidence


class RequirementFinding(AIModel):
    requirement_id: str = Field(description="The requirement ID from the job, e.g. R1")
    requirement: str
    is_essential: bool
    status: Literal["met", "partially_met", "not_met", "unclear"]
    evidence: Evidence
    reasoning: str


class ScreeningReport(AIModel):
    summary: str
    relevant_skills: list[SkillItem]
    relevant_experience: list[ExperienceItem]
    projects: list[ProjectItem]
    achievements: list[AchievementItem]
    transferable_skills: list[TransferableSkillItem]
    requirement_findings: list[RequirementFinding]
    strengths: list[str]
    concerns: list[str]
    confidence: Level
    uncertainty_notes: list[str]
    overall_assessment: str


# ---------------- Agent 2A: recommendation ----------------

class DimensionAssessment(AIModel):
    rating: Rating
    reason: str


class Dimensions(AIModel):
    technical_skills: DimensionAssessment
    relevant_experience: DimensionAssessment
    project_quality: DimensionAssessment
    domain_knowledge: DimensionAssessment
    transferable_skills: DimensionAssessment
    essential_requirements: DimensionAssessment
    evidence_quality: DimensionAssessment


class KeyEvidence(AIModel):
    requirement_id: str | None
    quote: str


class Recommendation(AIModel):
    category: Literal["strong_direct_match", "strong_potential", "low_or_insufficient_evidence"]
    priority: Level
    dimensions: Dimensions
    explanation: str
    key_evidence: list[KeyEvidence]
    points_to_verify_in_interview: list[str]
    confidence: Level


# ---------------- Agent 2B: slot suggestion ----------------

class SlotPick(AIModel):
    slot_id: int
    rank: int
    reason: str


class SlotSuggestionResult(AIModel):
    suggestions: list[SlotPick] = Field(description="At most 3 picks, only from the slot IDs provided")


# ---------------- Agent 3: missed-interview assessment ----------------

class TrackingAssessment(AIModel):
    situation_summary: str
    recommended_action: Literal["offer_follow_up", "close_application"]
    reason: str
    draft_message_to_candidate: str | None
