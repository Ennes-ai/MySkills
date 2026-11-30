"""Pitch (fundamental frequency, F0) tracking.

librosa's pYIN is used instead of Praat/Parselmouth because Parselmouth is
GPL-3.0, which would conflict with this project's MIT license.
"""

from __future__ import annotations

import numpy as np

from .loudness import HOP_S

# Human speaking voice: deep male ~65 Hz up to excited/shouting ~600 Hz.
FMIN_HZ = 65.0
FMAX_HZ = 600.0


def track_pitch(y: np.ndarray, sr: int) -> tuple[np.ndarray, np.ndarray]:
    """Returns (frame_times_s, f0_hz) with NaN where the frame is unvoiced."""
    import librosa

    hop = int(round(HOP_S * sr))
    # Window must hold >= 2 periods of FMIN (2 / 65 Hz = 31 ms).
    frame = 1024 if sr <= 16_000 else 2048
    f0, _voiced, _prob = librosa.pyin(
        y, fmin=FMIN_HZ, fmax=FMAX_HZ, sr=sr, frame_length=frame, hop_length=hop,
    )
    times = librosa.frames_to_time(np.arange(f0.size), sr=sr, hop_length=hop)
    return times, f0


def semitones(f0_hz: np.ndarray | float, ref_hz: float) -> np.ndarray:
    """Pitch relative to a reference, in semitones (12 per octave).

    Semitones are used because pitch perception is logarithmic: +3 st sounds
    like the same "rise" for a deep voice and a high voice.
    """
    return 12.0 * np.log2(np.asarray(f0_hz, dtype=float) / ref_hz)


def mask_silence(f0: np.ndarray, pitch_times: np.ndarray, frame_times: np.ndarray,
                 active: np.ndarray) -> np.ndarray:
    """Set pitch to NaN where there is no speech.

    pYIN sometimes "hears" a pitch (often stuck at FMIN) in background noise
    during pauses. Only frames the loudness detector marked as speech keep
    their pitch.
    """
    idx = np.clip(np.searchsorted(frame_times, pitch_times), 0, len(active) - 1)
    out = f0.copy()
    out[~active[idx]] = np.nan
    return out


def span_pitch(times: np.ndarray, f0: np.ndarray, start: float, end: float
               ) -> tuple[float | None, float | None]:
    """(median_f0_hz, slope_semitones_over_span) for voiced frames in a span.

    The slope tells rising (question, surprise) from falling (statement)
    intonation. Needs at least 3 voiced frames, otherwise returns None.
    """
    mask = (times >= start) & (times <= end) & np.isfinite(f0)
    if mask.sum() < 3:
        return None, None
    t, f = times[mask], f0[mask]
    median = float(np.median(f))
    st = semitones(f, median)
    slope_per_s = np.polyfit(t, st, 1)[0]
    return median, float(slope_per_s * (end - start))
