"""Loudness measurement.

Units: dBFS RMS, where a full-scale *square* wave is 0 dB and a full-scale
sine is -3.01 dB. Microphones only give dBFS; turning it into real-world
dB SPL needs a calibration offset, so most of audiocore works *relative*
to the speaker's own baseline instead.
"""

from __future__ import annotations

import numpy as np

FRAME_S = 0.025  # 25 ms analysis window, standard for speech
HOP_S = 0.010    # 10 ms step -> 100 values per second
FLOOR_DB = -100.0  # value used for digital silence instead of -inf


def to_db(rms: np.ndarray | float) -> np.ndarray:
    return 20.0 * np.log10(np.maximum(rms, 10 ** (FLOOR_DB / 20)))


def frame_db(y: np.ndarray, sr: int) -> tuple[np.ndarray, np.ndarray]:
    """Short-time RMS level. Returns (frame_center_times_s, level_dbfs)."""
    import librosa

    frame = int(round(FRAME_S * sr))
    hop = int(round(HOP_S * sr))
    rms = librosa.feature.rms(y=y, frame_length=frame, hop_length=hop, center=True)[0]
    times = librosa.frames_to_time(np.arange(rms.size), sr=sr, hop_length=hop)
    return times, to_db(rms)


def span_level(times: np.ndarray, db: np.ndarray, start: float, end: float,
               percentile: float = 90.0, active: np.ndarray | None = None
               ) -> tuple[float, float]:
    """Level of a time span as (robust_level_db, peak_db).

    Word boundaries from speech recognition are imprecise and often include
    silence before the word. Two defences:
    - `active` (speech-frame mask): if given, only frames that contain speech
      are measured.
    - the 90th percentile instead of the mean, so a few edge frames barely matter.
    """
    mask = (times >= start) & (times <= end)
    if active is not None and (mask & active).sum() >= 3:
        mask &= active
    if not mask.any():  # span shorter than one hop: take the nearest frame
        mask = np.zeros_like(times, dtype=bool)
        mask[int(np.argmin(np.abs(times - (start + end) / 2)))] = True
    seg = db[mask]
    return float(np.percentile(seg, percentile)), float(seg.max())


def integrated_lufs(y: np.ndarray, sr: int) -> float | None:
    """EBU R128 / ITU BS.1770 integrated loudness (what platforms normalise to)."""
    import pyloudnorm as pyln

    if y.size < int(0.4 * sr):  # BS.1770 needs at least one 400 ms block
        return None
    value = pyln.Meter(sr).integrated_loudness(y.astype(np.float64))
    return None if not np.isfinite(value) else float(value)


def speech_threshold(db: np.ndarray) -> float:
    """Adaptive speech/silence threshold: noise floor (10th percentile) + 10 dB,
    but never more than 35 dB below the loudest part."""
    return max(float(np.percentile(db, 10)) + 10.0, float(np.percentile(db, 99)) - 35.0)


def speech_segments(times: np.ndarray, db: np.ndarray, min_speech_s: float = 0.15,
                    min_gap_s: float = 0.25) -> list[tuple[float, float]]:
    """Find speech regions. Short gaps are bridged, short blips dropped."""
    active = db > speech_threshold(db)

    segments: list[list[float]] = []
    start = None
    for t, on in zip(times, active):
        if on and start is None:
            start = t
        elif not on and start is not None:
            segments.append([start, t])
            start = None
    if start is not None:
        segments.append([start, float(times[-1])])

    merged: list[list[float]] = []
    for seg in segments:
        if merged and seg[0] - merged[-1][1] < min_gap_s:
            merged[-1][1] = seg[1]
        else:
            merged.append(seg)
    return [(float(a), float(b)) for a, b in merged if b - a >= min_speech_s]
