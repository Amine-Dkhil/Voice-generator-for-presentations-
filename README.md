# Voice Generator For Presentations

Create a narrated MP4 from any slide PDF.

Pipeline:

1. transcript -> `style.json`
2. PDF -> slide images
3. slide description / premise / arc / narration JSON
4. per-slide audio (`slide_001.mp3`, ...)
5. final MP4

The output video is written at repo root with the same basename as your PDF (for `Deck.pdf`, output is `Deck.mp4`).

## What You Need

- Python 3.11+
- ffmpeg + ffprobe on PATH
- Gemini API key for content generation (`GEMINI_API_KEY` or `GOOGLE_API_KEY`)
- Optional ElevenLabs API key for cloned/custom voices (`ELEVENLABS_API_KEY`)

Install:

```bash
pip install -r requirements.txt
```

## Quick Start (Any Presentation)

1) Put your files at repo root:

- your presentation PDF (example: `MyDeck.pdf`)
- optional transcript (only if you want to override default tone profile)

2) Add keys in `.env` (see `.env.example`)

3) Run:

```bash
python run_lecture_pipeline.py --pdf MyDeck.pdf --target-minutes 8
```

This uses the built-in `awesome_o_style.json` tone profile + Gemini narration/TTS.

## Voice Modes

### A) No ElevenLabs key (default)

Works out of the box with Gemini TTS (single voice, Awesome-O tone profile):

```bash
python run_lecture_pipeline.py --pdf MyDeck.pdf --target-minutes 8
```

If you want to override the default tone, pass a transcript:

```bash
python run_lecture_pipeline.py --pdf MyDeck.pdf --transcript MyTranscript.txt --force-style
```

### B) ElevenLabs cloned/custom voices

Use one or more custom voices with per-slide assignment:

1. Set `ELEVENLABS_API_KEY` in `.env`
2. Create `voice_cast.json` from `voice_cast.example.elevenlabs.json`
3. Fill speaker voice IDs and slide mapping

Run:

```bash
python run_lecture_pipeline.py --pdf MyDeck.pdf --target-minutes 8 --tts-cast voice_cast.json
```

## Speaker Handoffs (Team Presentation)

For multi-speaker narration guidance:

1. Copy/create `speaker_plan.json`:

```json
{
  "segments": [
    { "speaker": "SpeakerA", "start": 1, "end": 3 },
    { "speaker": "SpeakerB", "start": 4, "end": 7 },
    { "speaker": "SpeakerC", "start": 8, "end": 10 }
  ]
}
```

2. Run with:

```bash
python run_lecture_pipeline.py --pdf MyDeck.pdf --target-minutes 8 --team-presentation --speaker-plan speaker_plan.json --tts-cast voice_cast.json
```

This encourages smooth transitions ("now X will continue...") in script generation.

## Useful Flags

- `--max-slides N`: process only first N pages
- `--background-pdf FILE.pdf`: optional context PDF (not shown in video)
- `--target-minutes 8`: target overall narration length
- `--project projects/project_YYYYMMDD_HHMMSS`: resume existing project
- `--skip-tts`: build JSON only
- `--skip-video`: stop after generating audio

## Included Templates

- `voice_cast.example.gemini.json`
- `voice_cast.example.elevenlabs.json`
- `speaker_plan.json` (optional local config)

Optional helper:

- `elevenlabs_clone_samples.py` to create voice clones and print voice IDs.

## Notes

- Do not commit `.env`, generated media, or personal voice config files.
- `style.json` controls the "Awesome-O-like" energy/pacing and is reused by TTS prompting.
