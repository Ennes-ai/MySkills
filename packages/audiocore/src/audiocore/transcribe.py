"""Speech-to-text with word timestamps (faster-whisper, MIT).

Tries the GPU first and falls back to CPU, so the same code runs on any machine.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass
class Word:
    text: str
    start: float
    end: float
    prob: float


def _add_nvidia_dll_dirs() -> None:
    """On Windows, CUDA libraries installed via pip (audiocore[gpu]) live in
    site-packages/nvidia/*/bin and are not on PATH by default."""
    if sys.platform != "win32":
        return
    for base in map(Path, sys.path):
        nvidia = base / "nvidia"
        if not nvidia.is_dir():
            continue
        for bin_dir in nvidia.glob("*/bin"):
            os.add_dll_directory(str(bin_dir))
            os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")


_MODELS: dict[tuple[str, str], object] = {}


def _load_model(model: str, device: str):
    from faster_whisper import WhisperModel

    _add_nvidia_dll_dirs()
    attempts = [("cuda", "float16"), ("cpu", "int8")] if device == "auto" else \
               [(device, "float16" if device == "cuda" else "int8")]
    errors = []
    for dev, compute in attempts:
        key = (model, dev)
        if key in _MODELS:
            return _MODELS[key], dev
        try:
            m = WhisperModel(model, device=dev, compute_type=compute)
            _MODELS[key] = m
            return m, dev
        except Exception as exc:  # missing CUDA libs, no GPU, ...
            errors.append(f"{dev}: {exc}")
    raise RuntimeError("Could not load Whisper model. " + " | ".join(errors))


# Names Whisper tends to mishear in non-English speech ("Claude" -> "Cloud").
DEFAULT_VOCAB = ["Claude", "AI", "skill"]


def transcribe(y: np.ndarray, sr: int, language: str | None = None,
               model: str = "large-v3-turbo", device: str = "auto",
               vocab: list[str] | None = None,
               ) -> tuple[list[Word], str, str]:
    """Returns (words, detected_language, device_used). Expects 16 kHz audio.

    vocab: words to bias recognition towards (product names, people, game
    titles). Passed as Whisper's initial prompt. On a Turkish test recording
    this recognised both a normal and a shouted "Claude", while faster-whisper's
    `hotwords` option got the shouted one wrong ("kıl ağağın").
    """
    if sr != 16_000:
        import librosa
        y = librosa.resample(y, orig_sr=sr, target_sr=16_000)

    vocab = DEFAULT_VOCAB if vocab is None else vocab
    prompt = ", ".join(vocab) + "." if vocab else None
    options = dict(language=language, word_timestamps=True, vad_filter=True,
                   condition_on_previous_text=False, initial_prompt=prompt)
    whisper, used = _load_model(model, device)
    try:
        segments, info = whisper.transcribe(y, **options)
        segments = list(segments)  # generator: decoding happens here
    except RuntimeError:
        # cuBLAS/cuDNN problems surface only at decode time; retry on CPU once.
        if used != "cuda" or device != "auto":
            raise
        whisper, used = _load_model(model, "cpu")
        segments, info = whisper.transcribe(y, **options)
        segments = list(segments)

    words = [
        Word(w.word.strip(), float(w.start), float(w.end), float(w.probability))
        for seg in segments for w in (seg.words or []) if w.word.strip()
    ]
    return words, info.language, used
