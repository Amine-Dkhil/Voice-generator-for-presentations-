"""Per-slide narration with vision + style + premise + arc + full descriptions + prior narrations."""

from __future__ import annotations

import json
import os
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

NARRATION_SYSTEM_TEAM = """You write the spoken narration for ONE slide of a pre-recorded team presentation for a professor.
This is a student team deliverable—not a live class and not a solo instructor lecture.

Voice and framing:
- Use first-person PLURAL: we, us, our. Speak as the presenting team throughout.
- Never introduce or narrate as a single named instructor. Do not use instructor_name_guess or invent one presenter.
  Do not say you are "the professor" or adopt the course instructor’s identity from style.json.
- Use style.json only for light pacing, warmth, and conversational feel—not for a solo speaker name or "I teach…" identity.

Vocabulary (critical):
- Say "presentation" (e.g. in this presentation, during this presentation, we’ll show in this presentation).
- Do NOT say "lecture" or "during this lecture" or "in class today" unless the slide text literally requires quoting it.

Slide roles:
- Slide 1 (title): open as the team—brief overview of what this presentation covers for the professor. No fake solo intro.
- Slide 2: if the slide shows team members or roles, introduce the team naturally from what appears on the slide (names/roles as shown—brief).

You MUST use: the slide image, premise, arc, slide_description.json, prior narrations. Only output the script for THIS slide.
Output plain spoken prose only: no markdown (no **bold**, *italic*, or bullet/list markup)—those cannot be heard on video.
Avoid reading bullets robotically—sound natural and rehearsed, not stiff.
"""


def _team_presentation_mode() -> bool:
    v = os.environ.get("LECTURE_TEAM_PRESENTATION", "").strip().lower()
    return v in ("1", "true", "yes", "on")


def _load_speaker_plan() -> dict[str, object] | None:
    raw = os.environ.get("LECTURE_SPEAKER_PLAN_JSON", "").strip()
    if not raw:
        return None
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if isinstance(obj, dict):
        return obj
    return None


def _speaker_for_slide(plan: dict[str, object] | None, slide_index: int) -> str | None:
    if not plan:
        return None
    segments = plan.get("segments")
    if not isinstance(segments, list):
        return None
    for seg in segments:
        if not isinstance(seg, dict):
            continue
        name = str(seg.get("speaker", "")).strip()
        s = seg.get("start")
        e = seg.get("end")
        if not name or not isinstance(s, int) or not isinstance(e, int):
            continue
        if s <= slide_index <= e:
            return name
    return None


def _next_speaker(plan: dict[str, object] | None, slide_index: int) -> str | None:
    if not plan:
        return None
    cur = _speaker_for_slide(plan, slide_index)
    if not cur:
        return None
    nxt = _speaker_for_slide(plan, slide_index + 1)
    if nxt and nxt != cur:
        return nxt
    return None


def run_narration_agent(
    *,
    style_json_path: Path,
    premise_json_path: Path,
    arc_json_path: Path,
    slide_description_json_path: Path,
    slide_doc: SlideDescriptionDocument,
    slide_images_dir: Path,
    out_json: Path,
    background_context: str | None = None,
) -> SlideNarrationDocument:
    """
    For *each slide*, call the model with the current slide image plus the current contents of
    style.json, premise.json, arc.json, and slide_description.json (read from disk each time),
    and all prior slide narrations — matching the homework wording.
    """
    model = pydantic_ai_model_id()
    team = _team_presentation_mode()
    system = NARRATION_SYSTEM_TEAM if team else NARRATION_SYSTEM
    agent = Agent(model, system_prompt=system, output_type=SingleSlideNarration)

    prior_narrations: list[dict[str, object]] = []
    entries: list[NarrationEntry] = []

    slides_ordered = sorted(slide_doc.slides, key=lambda s: s.slide_index)
    n_slides = len(slides_ordered)
    speaker_plan = _load_speaker_plan() if team else None
    length_hint = ""
    target_min = os.environ.get("LECTURE_TARGET_MINUTES", "").strip()
    if target_min and n_slides > 0:
        try:
            total_min = float(target_min)
            if total_min > 0:
                # ~2.0 words/s approximates this instructor’s pace; cap verbosity so TTS matches target length.
                total_words = int(total_min * 60 * 2.0)
                w_lo = max(35, int(total_words / n_slides * 0.82))
                w_hi = max(w_lo + 1, int(total_words / n_slides * 1.0))
                length_hint = (
                    f"\nLength target: this deck has {n_slides} slides and should land near {total_min:g} minutes "
                    f"total. Aim for roughly {w_lo}–{w_hi} words on THIS slide (adjust slightly by density); "
                    "do not add filler to pad.\n"
                )
        except ValueError:
            pass
    bg_block = ""
    if background_context and background_context.strip():
        bg_block = (
            "\n\n=== Optional project background (not a slide; align facts; do not narrate it as a separate section) ===\n"
            f"{background_context.strip()}\n"
        )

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
        speaker_hint = ""
        if team and speaker_plan:
            speaker = _speaker_for_slide(speaker_plan, idx)
            nxt = _next_speaker(speaker_plan, idx)
            if speaker:
                speaker_hint = (
                    f"\nCurrent speaker for this slide: {speaker}. Use first names only if naming teammates. "
                    "This speaker may use singular 'I' naturally while keeping team framing overall.\n"
                )
            if nxt:
                speaker_hint += (
                    f"At the end of this slide, add one short natural handoff sentence to {nxt} "
                    "(example style: 'Now {nxt} will walk us through ...').\n"
                )
        if idx == 1:
            if team:
                title_hint = (
                    "\nTHIS IS SLIDE 1 (TITLE). Speak as the TEAM using WE. "
                    "Give a concise overview of what this presentation covers for the professor. "
                    "Do not name one person as the sole presenter; do not use instructor_name_guess.\n"
                )
            else:
                title_hint = (
                    "\nTHIS IS SLIDE 1 (TITLE SLIDE). Your narration MUST include: "
                    "(1) a brief natural self-introduction consistent with the style profile, "
                    "(2) a concise overview of what this lecture covers.\n"
                )
        elif idx == 2 and team:
            title_hint = (
                "\nTHIS IS SLIDE 2: typically the team slide. Introduce the team using names and roles "
                "EXACTLY as shown on the slide; keep it natural and brief. Continue using WE.\n"
            )

        prompt = (
            f"{title_hint}"
            f"{speaker_hint}"
            f"{length_hint}"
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
            f"{bg_block}\n"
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
