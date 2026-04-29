"""Gemini native TTS -> MP3 per slide (merge chunked API responses into one MP3 per slide)."""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

from google import genai
from google.genai import types

from lecture_agents.config import gemini_api_key
from lecture_agents.models import SlideNarrationDocument
from lecture_agents.tts_style_prefix import load_awesome_o_tts_prefix

# Preview TTS model (Gemini API). Override with GEMINI_TTS_MODEL if Google renames it.
DEFAULT_TTS_MODEL = "gemini-2.5-flash-preview-tts"
DEFAULT_VOICE = "charon"


def _is_mp3_bytes(data: bytes) -> bool:
    return bool(data) and (data[:3] == b"ID3" or (len(data) >= 2 and data[:2] == b"\xff\xfb"))


def _collect_audio_parts(response: types.GenerateContentResponse) -> list[tuple[bytes, str | None]]:
    parts: list[tuple[bytes, str | None]] = []
    for part in response.parts or []:
        if part.inline_data and part.inline_data.data:
            parts.append((part.inline_data.data, part.inline_data.mime_type))
    return parts


def _ffmpeg_to_mp3(input_path: Path, output_mp3: Path) -> None:
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        input_path.as_posix(),
        "-codec:a",
        "libmp3lame",
        "-qscale:a",
        "2",
        output_mp3.as_posix(),
    ]
    subprocess.run(cmd, check=True, capture_output=True, text=True)


def _parse_sample_rate_hz(mime: str | None) -> int | None:
    """Parse rate= from mime, e.g. audio/L16;rate=24000."""
    if not mime or "rate=" not in mime.lower():
        return None
    try:
        tail = mime.lower().split("rate=", 1)[1]
        num = "".join(ch for ch in tail.split(";")[0].split(",")[0] if ch.isdigit())
        return int(num) if num else None
    except (ValueError, IndexError):
        return None


def _ffmpeg_pcm_s16le_to_mp3(pcm_path: Path, output_mp3: Path, *, sample_rate: int, channels: int = 1) -> None:
    """Decode raw little-endian 16-bit PCM (Gemini TTS) and encode MP3."""
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "s16le",
        "-ar",
        str(sample_rate),
        "-ac",
        str(channels),
        "-i",
        pcm_path.as_posix(),
        "-codec:a",
        "libmp3lame",
        "-qscale:a",
        "2",
        output_mp3.as_posix(),
    ]
    subprocess.run(cmd, check=True, capture_output=True, text=True)


def _ffmpeg_concat_mp3_files(mp3_files: list[Path], out_mp3: Path) -> None:
    """Concatenate MP3 segments with identical parameters using the concat demuxer."""
    with tempfile.TemporaryDirectory() as tmpd:
        tmp = Path(tmpd)
        list_path = tmp / "concat.txt"
        lines = [f"file '{p.as_posix().replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'" for p in mp3_files]
        list_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        cmd = [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            list_path.as_posix(),
            "-c",
            "copy",
            out_mp3.as_posix(),
        ]
        subprocess.run(cmd, check=True, capture_output=True, text=True)


def _write_mp3_from_single_part(raw: bytes, mime: str | None, out_mp3: Path) -> None:
    if not raw:
        raise RuntimeError("TTS returned no audio bytes.")

    m = mime.lower() if mime else ""
    if "mpeg" in m or "mp3" in m:
        out_mp3.write_bytes(raw)
        return
    if _is_mp3_bytes(raw):
        out_mp3.write_bytes(raw)
        return

    # Standard WAV file
    if len(raw) > 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WAVE":
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            f.write(raw)
            wav = Path(f.name)
        try:
            _ffmpeg_to_mp3(wav, out_mp3)
            return
        finally:
            wav.unlink(missing_ok=True)

    # Raw PCM (Gemini preview TTS): s16le; try mime rate, then common rates.
    from_mime = _parse_sample_rate_hz(mime)
    rates: list[int] = []
    if from_mime:
        rates.append(from_mime)
    for r in (24000, 16000, 48000, 44100, 22050, 8000):
        if r not in rates:
            rates.append(r)

    with tempfile.TemporaryDirectory() as tmp:
        tmpd = Path(tmp)
        pcm = tmpd / "audio.pcm"
        pcm.write_bytes(raw)
        last_err: Exception | None = None
        for sr in rates:
            try:
                _ffmpeg_pcm_s16le_to_mp3(pcm, out_mp3, sample_rate=sr, channels=1)
                return
            except subprocess.CalledProcessError as e:
                last_err = e
        raise RuntimeError(
            f"ffmpeg could not convert TTS PCM to MP3 (mime={mime!r}, tried rates {rates}). Last error: {last_err!r}"
        ) from last_err


def _parts_to_single_mp3(parts: list[tuple[bytes, str | None]], out_mp3: Path) -> None:
    """Merge one or more TTS parts into a single MP3 (handles chunked MP3 safely)."""
    if not parts:
        raise RuntimeError("TTS returned no audio parts.")
    if len(parts) == 1:
        _write_mp3_from_single_part(parts[0][0], parts[0][1], out_mp3)
        return

    mp3_chunks: list[bytes] = []
    other: list[tuple[bytes, str | None]] = []
    for data, mime in parts:
        m = mime.lower() if mime else ""
        if "mpeg" in m or "mp3" in m or _is_mp3_bytes(data):
            mp3_chunks.append(data)
        else:
            other.append((data, mime))

    if mp3_chunks and not other:
        with tempfile.TemporaryDirectory() as tmpd:
            tmp = Path(tmpd)
            files: list[Path] = []
            for i, chunk in enumerate(mp3_chunks):
                p = tmp / f"part_{i:03d}.mp3"
                p.write_bytes(chunk)
                files.append(p)
            try:
                _ffmpeg_concat_mp3_files(files, out_mp3)
            except subprocess.CalledProcessError:
                merged = b"".join(mp3_chunks)
                _write_mp3_from_single_part(merged, "audio/mpeg", out_mp3)
        return

    merged = b"".join(p[0] for p in parts)
    last_mime = parts[-1][1]
    _write_mp3_from_single_part(merged, last_mime, out_mp3)


def synthesize_slide_audios(
    narration_path: Path,
    audio_dir: Path,
    *,
    tts_model: str | None = None,
    voice_name: str | None = None,
    style_json_path: Path | None = None,
) -> list[Path]:
    """
    Read slide_description_narration.json and write audio/slide_NNN.mp3.
    """
    doc = SlideNarrationDocument.model_validate_json(narration_path.read_text(encoding="utf-8"))
    audio_dir.mkdir(parents=True, exist_ok=True)

    client = genai.Client(api_key=gemini_api_key())
    model = (tts_model or os.environ.get("GEMINI_TTS_MODEL") or DEFAULT_TTS_MODEL).strip()
    voice = (voice_name or os.environ.get("GEMINI_TTS_VOICE") or DEFAULT_VOICE).strip()

    out_paths: list[Path] = []
    for slide in sorted(doc.slides, key=lambda s: s.slide_index):
        text = slide.narration.strip()
        if not text:
            raise RuntimeError(f"Empty narration for slide {slide.slide_index}")

        prefix = load_awesome_o_tts_prefix(style_json_path)
        prompt = (
            f"{prefix}"
            "Read the following narration aloud verbatim as one continuous voice. "
            "Do not add meta commentary, do not apologize, and do not read slide numbers unless they appear in the script.\n\n"
            f"{text}"
        )

        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_modalities=["audio"],
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice)
                    )
                ),
            ),
        )
        if not response.candidates:
            raise RuntimeError("TTS returned no candidates (blocked or empty). Check API key and model availability.")
        parts = _collect_audio_parts(response)
        out_mp3 = audio_dir / f"slide_{slide.slide_index:03d}.mp3"
        _parts_to_single_mp3(parts, out_mp3)
        out_paths.append(out_mp3)

    return out_paths
