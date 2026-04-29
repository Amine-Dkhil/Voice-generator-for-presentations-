"""Per-slide vision agent with real chaining of all previous slide descriptions."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic_ai import Agent
from pydantic_ai.messages import BinaryContent

from lecture_agents.config import pydantic_ai_model_id
from lecture_agents.models import SingleSlideDescription, SlideDescriptionDocument, SlideDescriptionEntry

DESCRIBE_SYSTEM = """You describe a single slide image from an academic lecture deck.
You receive the current slide as an image and the instructor's prior slide descriptions (all slides before this one).
Write a rich description: layout, headings, bullets, diagrams, code — what a student needs to understand THIS slide
in context of what came before. Do not repeat full text of prior slides; build on the chain.
Return structured JSON matching the schema (title_guess, description, key_points).
"""


def run_slide_descriptions(
    *,
    pdf_basename: str,
    project_id: str,
    slide_paths: list[Path],
    out_json: Path,
    background_context: str | None = None,
) -> SlideDescriptionDocument:
    if not slide_paths:
        raise ValueError("No slide images to describe.")
    model = pydantic_ai_model_id()
    agent = Agent(model, system_prompt=DESCRIBE_SYSTEM, output_type=SingleSlideDescription)
    prior: list[dict[str, object]] = []
    entries: list[SlideDescriptionEntry] = []

    extra = ""
    if background_context and background_context.strip():
        extra = (
            "\n\n=== Optional project background (not shown as slides; use only to align terms and claims) ===\n"
            f"{background_context.strip()}\n"
        )

    for idx, png in enumerate(slide_paths, start=1):
        image_bytes = png.read_bytes()
        prev_block = json.dumps(prior, indent=2, ensure_ascii=False)
        prompt = (
            f"PDF file basename: {pdf_basename}\n"
            f"Project id: {project_id}\n"
            f"Current slide index: {idx} of {len(slide_paths)}.\n"
            f"Image file name: {png.name}\n\n"
            "Here are ALL previous slide descriptions (empty list on slide 1). "
            "Use them for continuity; do not ignore them on later slides.\n"
            f"{prev_block}\n\n"
            f"{extra}"
            "Describe ONLY the current slide image."
        )
        result = agent.run_sync([prompt, BinaryContent(data=image_bytes, media_type="image/png")])
        one = result.output
        entry = SlideDescriptionEntry(
            slide_index=idx,
            image_file=png.name,
            title_guess=one.title_guess,
            description=one.description,
            key_points=one.key_points,
        )
        entries.append(entry)
        prior.append(
            {
                "slide_index": entry.slide_index,
                "image_file": entry.image_file,
                "title_guess": entry.title_guess,
                "description": entry.description,
                "key_points": entry.key_points,
            }
        )

        doc = SlideDescriptionDocument(pdf_basename=pdf_basename, project_id=project_id, slides=entries)
        out_json.write_text(
            json.dumps(doc.model_dump(), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    return doc
