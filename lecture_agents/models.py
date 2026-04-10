"""Pydantic shapes for style.json, slide JSON, premise, arc, and narration outputs."""

from __future__ import annotations

from pydantic import BaseModel, Field


class StyleProfile(BaseModel):
    """Written to repo root as style.json — informs the narration agent."""

    tone: str = Field(description="Overall emotional tone and energy (e.g., conversational, enthusiastic).")
    pacing: str = Field(description="How fast/slow the speaker moves; pauses, digressions, recap rhythm.")
    fillers_and_hedges: list[str] = Field(
        default_factory=list,
        description="Recurring fillers or hedges (e.g., 'like', 'you know', 'um').",
    )
    framing_devices: str = Field(
        description="How the instructor frames ideas: questions, analogies, 'here's the thing', etc."
    )
    vocabulary_register: str = Field(description="Formal vs casual; jargon level; recurring phrases.")
    audience_interaction: str = Field(
        description="How they address the audience (chat, rhetorical questions, direct advice)."
    )
    rhetorical_moves: list[str] = Field(
        default_factory=list,
        description="Patterns: contrast, rule-of-three, story→lesson, warnings, encouragement.",
    )
    humor_or_asides: str = Field(description="Jokes, self-deprecation, pop-culture or news asides.")
    instructor_name_guess: str | None = Field(
        default=None,
        description="Best-effort name or how they refer to themselves, if inferable from transcript.",
    )
    delivery_notes_for_tts: str = Field(
        description="Short guidance to make spoken narration feel like this instructor (not a character sheet)."
    )


class SlideDescriptionEntry(BaseModel):
    slide_index: int = Field(ge=1)
    image_file: str
    title_guess: str = Field(description="Short title or headline read from the slide.")
    description: str = Field(description="What is on the slide and what it communicates in deck context.")
    key_points: list[str] = Field(default_factory=list)


class SlideDescriptionDocument(BaseModel):
    """slide_description.json"""

    pdf_basename: str
    project_id: str
    slides: list[SlideDescriptionEntry]


class LecturePremise(BaseModel):
    """premise.json — grounded in the whole deck via slide descriptions."""

    lecture_title: str
    thesis: str = Field(description="Central claim or through-line of the session.")
    scope: str = Field(description="What is in/out of scope for this deck.")
    learning_objectives: list[str] = Field(default_factory=list)
    audience: str
    key_takeaways: list[str] = Field(default_factory=list)


class ArcPhase(BaseModel):
    name: str
    slide_start: int = Field(ge=1)
    slide_end: int = Field(ge=1)
    purpose: str


class LectureArc(BaseModel):
    """arc.json — coherent progression across slides."""

    narrative_summary: str
    phases: list[ArcPhase] = Field(default_factory=list)
    progression_notes: str = Field(description="How ideas build and transition; dependencies between sections.")
    bridge_points: list[str] = Field(
        default_factory=list,
        description="Where the deck pivots or deepens (optional).",
    )


class NarrationEntry(BaseModel):
    slide_index: int = Field(ge=1)
    image_file: str
    description: str
    narration: str = Field(description="Spoken script for this slide only; no stage directions unless essential.")


class SlideNarrationDocument(BaseModel):
    """slide_description_narration.json — descriptions paired with narrations."""

    pdf_basename: str
    project_id: str
    slides: list[NarrationEntry]


class SingleSlideDescription(BaseModel):
    """One step of the slide-description agent (per slide)."""

    title_guess: str
    description: str
    key_points: list[str] = Field(default_factory=list)


class SingleSlideNarration(BaseModel):
    """One step of the narration agent (per slide)."""

    narration: str
