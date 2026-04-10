"""Mux PNG + MP3 per slide, concat to one MP4; duration tracks audio (no tail after speech)."""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

# Trim this many seconds off the probed MP3 duration to drop encoder/silence tail (fallback default).
_DEFAULT_TRIM_END_SEC = float(os.environ.get("LECTURE_VIDEO_TRIM_END_SEC", "0.06"))


def _ensure_ffmpeg() -> None:
    try:
        subprocess.run(["ffmpeg", "-version"], check=True, capture_output=True, text=True)
    except (FileNotFoundError, subprocess.CalledProcessError) as e:
        raise RuntimeError(
            "ffmpeg not found on PATH. Install ffmpeg and ensure `ffmpeg -version` works."
        ) from e


def _ffprobe_duration_seconds(path: Path) -> float | None:
    """Return container duration in seconds, or None if ffprobe fails."""
    try:
        cmd = [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            path.as_posix(),
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, check=True)
        return float(r.stdout.strip())
    except (FileNotFoundError, ValueError, subprocess.CalledProcessError):
        return None


def mux_slide_segment(
    png: Path,
    mp3: Path,
    segment_mp4: Path,
    *,
    trim_end_sec: float | None = None,
) -> None:
    """
    One still image + audio. Output length matches the MP3 (not longer).

    Uses ffprobe on the MP3 for an explicit output ``-t`` duration and ``-c:a copy`` so we do
    not re-encode to AAC (which often adds a short silent tail). Falls back to ``-shortest``
    if ffprobe is unavailable.
    """
    _ensure_ffmpeg()
    trim = _DEFAULT_TRIM_END_SEC if trim_end_sec is None else trim_end_sec

    dur = _ffprobe_duration_seconds(mp3)
    if dur is not None and dur > trim + 0.02:
        out_dur = max(0.05, dur - trim)
        cmd = [
            "ffmpeg",
            "-y",
            "-loop",
            "1",
            "-framerate",
            "1",
            "-i",
            png.as_posix(),
            "-i",
            mp3.as_posix(),
            "-t",
            f"{out_dur:.6f}",
            "-c:v",
            "libx264",
            "-tune",
            "stillimage",
            "-c:a",
            "copy",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            segment_mp4.as_posix(),
        ]
        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True)
            return
        except subprocess.CalledProcessError:
            # e.g. MP3-in-MP4 copy rejected; fall through to AAC + -shortest
            pass

    cmd_fallback = [
        "ffmpeg",
        "-y",
        "-loop",
        "1",
        "-framerate",
        "1",
        "-i",
        png.as_posix(),
        "-i",
        mp3.as_posix(),
        "-c:v",
        "libx264",
        "-tune",
        "stillimage",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-pix_fmt",
        "yuv420p",
        "-shortest",
        segment_mp4.as_posix(),
    ]
    subprocess.run(cmd_fallback, check=True, capture_output=True, text=True)


def concat_segments(segment_paths: list[Path], final_mp4: Path) -> None:
    """
    Concatenate homogeneous MP4 segments with filter_complex (portable on Windows paths).
    """
    _ensure_ffmpeg()
    if not segment_paths:
        raise ValueError("No segments to concatenate.")
    n = len(segment_paths)
    cmd: list[str] = ["ffmpeg", "-y"]
    for p in segment_paths:
        cmd.extend(["-i", p.as_posix()])
    ins = "".join(f"[{i}:v][{i}:a]" for i in range(n))
    filt = f"{ins}concat=n={n}:v=1:a=1[v][a]"
    cmd.extend(
        [
            "-filter_complex",
            filt,
            "-map",
            "[v]",
            "-map",
            "[a]",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            final_mp4.as_posix(),
        ]
    )
    subprocess.run(cmd, check=True, capture_output=True, text=True)


def build_lecture_video(
    *,
    slide_images_dir: Path,
    audio_dir: Path,
    output_mp4: Path,
    slide_count: int,
) -> Path:
    """
    Expect slide_images/slide_NNN.png and audio/slide_NNN.mp3 for N in 1..slide_count.
    """
    _ensure_ffmpeg()
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        segments: list[Path] = []
        for i in range(1, slide_count + 1):
            png = slide_images_dir / f"slide_{i:03d}.png"
            mp3 = audio_dir / f"slide_{i:03d}.mp3"
            if not png.is_file():
                raise FileNotFoundError(f"Missing {png}")
            if not mp3.is_file():
                raise FileNotFoundError(f"Missing {mp3}")
            seg = tmp_dir / f"seg_{i:03d}.mp4"
            mux_slide_segment(png, mp3, seg)
            segments.append(seg)
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        concat_segments(segments, output_mp4)
    return output_mp4
