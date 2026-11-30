"""Load any audio or video file as mono float32 samples."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import numpy as np

DEFAULT_SR = 16_000  # enough for speech loudness, pitch and Whisper


def load_audio(path: str | Path, sr: int = DEFAULT_SR) -> tuple[np.ndarray, int]:
    """Return (samples in [-1, 1], sample_rate).

    Uses FFmpeg when available, so video files (.mp4, .mov) work too.
    Falls back to soundfile + librosa for plain audio files.
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Audio file not found: {path}")

    if shutil.which("ffmpeg"):
        cmd = [
            "ffmpeg", "-nostdin", "-v", "error", "-i", str(path),
            "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-",
        ]
        proc = subprocess.run(cmd, capture_output=True)
        if proc.returncode != 0:
            raise RuntimeError(
                f"FFmpeg could not decode {path.name}: {proc.stderr.decode(errors='replace').strip()}"
            )
        y = np.frombuffer(proc.stdout, dtype=np.float32).copy()
    else:
        import librosa
        y, _ = librosa.load(str(path), sr=sr, mono=True)
        y = y.astype(np.float32)

    if y.size == 0:
        raise ValueError(f"{path.name} contains no audio")
    return y, sr
