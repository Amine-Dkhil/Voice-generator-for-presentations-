"""Per-slide narration with vision + style + premise + arc + full descriptions + prior narrations."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic_ai import Agent
from pydantic_ai.messages import BinaryContent

from lecture_agents.config import pydantic_ai_model_id
from lecture_agents.models import (
    SlideDescriptionDocument,
    SlideNarrationDocument,
    NarrationEntry,
    SingleSlideNarration,
)

NARRATION_SYSTEM = """You write the spoken narration for ONE slide of a lecture video.
Sound like the instructor described in style.json: match tone, pacing, fillers (lightly), and framing - not a new persona.
You MUST use: the slide image, the global premise, the arc, the full slide_description.json (for deck alignment),
and all prior slide narrations (for continuity). Only output the script for THIS slide.

Rules:
- Speak in first person as the instructor ("you" to students, "I" for self) consistent with the style profile.
- Do not read bullet points robotically; teach like a live class.
- Slide 1 (title slide): introduce yourself naturally (use instructor_name_guess from style if present) and give a short overview of the lecture topic.
- Later slides: do not re-introduce yourself; connect forward/backward per the arc.
- No markdown, no slide numbers in the script unless pedagogically necessary.
"""


def run_narration_agent(
    *,
    style_json_path: Path,
    premise_json_path: Path,
    arc_json_path: Path,
    slide_description_json_path: Path,
    slide_doc: SlideDescriptionDocument,
    slide_images_dir: Path,
    out_json: Path,
) -> SlideNarrationDocument:
    """
    For *each slide*, call the model with the current slide image plus the current contents of
    style.json, premise.json, arc.json, and slide_description.json (read from disk each time),
    and all prior slide narrations — matching the homework wording.
    """
    model = pydantic_ai_model_id()
    agent = Agent(model, system_prompt=NARRATION_SYSTEM, output_type=SingleSlideNarration)

    prior_narrations: list[dict[str, object]] = []
    entries: list[NarrationEntry] = []

    slides_ordered = sorted(slide_doc.slides, key=lambda s: s.slide_index)

    for slide in slides_ordered:
        idx = slide.slide_index
        style_txt = style_json_path.read_text(encoding="utf-8")
        premise_txt = premise_json_path.read_text(encoding="utf-8")
        arc_txt = arc_json_path.read_text(encoding="utf-8")
        slide_desc_txt = slide_description_json_path.read_text(encoding="utf-8")

        png = slide_images_dir / slide.image_file
        image_bytes = png.read_bytes()
        prev_narr = json.dumps(prior_narrations, indent=2, ensure_ascii=False)

        title_hint = ""
        if idx == 1:
            title_hint = (
                "\nTHIS IS SLIDE 1 (TITLE SLIDE). Your narration MUST include: "
                "(1) a brief natural self-introduction consistent with the style profile, "
                "(2) a concise overview of what this lecture covers.\n"
            )

        prompt = (
            f"{title_hint}"
            f"Current slide index: {idx} of {len(slides_ordered)}.\n"
            f"Current slide description entry (focus here, but stay aligned with the full deck):\n"
            f"{json.dumps(slide.model_dump(), indent=2, ensure_ascii=False)}\n\n"
            "=== style.json (full file) ===\n"
            f"{style_txt}\n\n"
            "=== premise.json (full file) ===\n"
            f"{premise_txt}\n\n"
            "=== arc.json (full file) ===\n"
            f"{arc_txt}\n\n"
            "=== slide_description.json (full file) ===\n"
            f"{slide_desc_txt}\n\n"
            "=== Prior slide narrations (empty on slide 1; real chaining after) ===\n"
            f"{prev_narr}\n\n"
            "Write narration for the CURRENT slide only, matching the slide image shown next."
        )

        result = agent.run_sync([prompt, BinaryContent(data=image_bytes, media_type="image/png")])
        narration_text = result.output.narration.strip()
        entry = NarrationEntry(
            slide_index=idx,
            image_file=slide.image_file,
            description=slide.description,
            narration=narration_text,
        )
        entries.append(entry)
        prior_narrations.append({"slide_index": idx, "narration": narration_text})

        doc = SlideNarrationDocument(
            pdf_basename=slide_doc.pdf_basename,
            project_id=slide_doc.project_id,
            slides=sorted(entries, key=lambda e: e.slide_index),
        )
        out_json.write_text(
            json.dumps(doc.model_dump(), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    return doc
