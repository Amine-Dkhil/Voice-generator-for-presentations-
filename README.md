# Awesome-O

This repository implements the **lecture video pipeline** (PDF slides → narrated MP4) for the course homework. The **`awesome_o`** package is included because **`lecture_agents`** uses it for model configuration.

---

## Lecture pipeline (PDF → `style.json` → agents → TTS → MP4)

Implements the homework pipeline in order: **transcript → `style.json` (repo root)** → **`projects/project_YYYYMMDD_HHMMSS/`** → **rasterized PNGs** → **`slide_description.json`** (chained) → **`premise.json`** → **`arc.json`** → **`slide_description_narration.json`** → **`audio/slide_NNN.mp3`** → **`<PDF stem>.mp4` at the repo root** (same basename as the PDF, e.g. `Lecture_17_AI_screenplays.pdf` → `Lecture_17_AI_screenplays.mp4` next to the deck). The narration step re-reads `style.json`, `premise.json`, `arc.json`, and `slide_description.json` from disk **on every slide** so each model call matches the assignment inputs.

### Requirements

- **Python 3.11+**
- **`GEMINI_API_KEY`** (or `GOOGLE_API_KEY`) in a **`.env`** file at the repo root (see `.env.example`).
- **`ffmpeg`** on your `PATH` (`ffmpeg -version` should work). Required for video assembly and, if needed, MP3 encoding from raw TTS bytes.
- **Network**: Gemini API for agents and TTS.

### Install

From the **repo root** (folder containing `requirements.txt`):

```bash
pip install -r requirements.txt
```

### Repo layout (lecture)

| Path | Role |
|------|------|
| `Lecture_17_AI_screenplays.pdf` | Required slide deck for the assignment (repo root; graders run the default command). |
| *(optional)* another `.pdf` in the repo root | Pass `--pdf` / `--transcript` so `style.json` matches that lecture’s voice. |
| `Transcript.txt` | Instructor transcript for `style.json` (default `--transcript` input). |
| `run_lecture_pipeline.py` | Entrypoint. |
| `lecture_agents/` | Style, slide, premise, arc, narration agents; PDF rasterize; TTS; ffmpeg helpers. |
| `style.json` | Generated at repo root from the transcript (informs narration). |
| `projects/project_YYYYMMDD_HHMMSS/` | Per run: `premise.json`, `arc.json`, `slide_description.json`, `slide_description_narration.json`, `slide_images/`, `audio/`. |
| `<same name as PDF>.mp4` | Written at **repo root** (not inside `projects/`), basename matches the PDF. |

Do **not** commit generated PNG, MP3, or MP4 files; they are listed in `.gitignore`. Committing **JSON** outputs from a run is fine for grading.

### Run

From the repo root:

```bash
python run_lecture_pipeline.py
```

Defaults: `--pdf Lecture_17_AI_screenplays.pdf`, `--transcript Transcript.txt`. The style profile is always written to **`style.json` at the repo root** (assignment layout). For another PDF, pass e.g. `--pdf YourDeck.pdf --transcript YourTranscript.txt`; **`style.json` should reflect the transcript you pass** so the narration matches the instructor’s voice for that run.

Useful flags:

| Flag | Meaning |
|------|--------|
| `--force-style` | Regenerate `style.json` even if it exists. |
| `--project projects/project_YYYYMMDD_HHMMSS` | Resume an existing project (skips steps whose outputs already exist). |
| `--skip-tts` | **Dev only:** stop after JSON (skips TTS and video; not the full homework pipeline). |
| `--skip-video` | **Dev only:** skip final concat if MP3s already exist. |

Optional env vars (see `.env.example`): `AWESOME_O_MODEL` (pydantic-ai vision/text), `GEMINI_TTS_MODEL`, `GEMINI_TTS_VOICE` (Gemini preview TTS).

**Slide timing:** Each slide’s video length is set from the MP3 duration (`ffprobe`) with a small tail trim so the still does not sit on screen after the speech ends. Override the trim with **`LECTURE_VIDEO_TRIM_END_SEC`** (default `0.06` seconds). If probing or audio copy fails, the pipeline falls back to AAC encoding with `-shortest`.

---

## `awesome_o/` package

The **`awesome_o`** Python package stays in this repo because **`lecture_agents`** imports **`awesome_o.model_settings`** (default Gemini model id from `.env`). The older screenplay CLI runners are **not** included in this homework tree; this submission is the **lecture pipeline** above.

---

## License / course use

Built for MGT575 / class demos; adjust as needed for your syllabus.
