"""Music-led editing: the music's beat grid and the picture's hits.

A music-led edit (satisfying, montage, no narration) cuts on the beat and
puts each sound effect where the picture moves hardest (a hit, a stroke),
so both the cuts and the sounds feel locked to the track.
"""

from __future__ import annotations

import subprocess

import numpy as np


def beat_grid(path: str, sr: int = 22050) -> dict:
    """Tempo, beat times and the drop (first big step up in level) of a track."""
    import librosa
    y, sr = librosa.load(str(path), sr=sr, mono=True)
    tempo, beats = librosa.beat.beat_track(y=y, sr=sr, units="time")
    hop = sr // 4  # level every 0.25 s
    rms = librosa.feature.rms(y=y, frame_length=hop * 2, hop_length=hop)[0]
    db = 20 * np.log10(rms + 1e-9)
    return {"bpm": float(np.atleast_1d(tempo)[0]), "beats": [float(b) for b in beats],
            "drop": find_drop(db, 0.25), "duration": len(y) / sr}


def find_drop(db: np.ndarray, step: float, within_db: float = 2.0, hold_s: float = 4.0) -> float:
    """Where the track first reaches its main (loud) level and stays there for `hold_s`.

    Main level = 75th percentile of the level; a short swell in the intro is
    not the drop because it does not hold.
    """
    w = max(1, int(hold_s / step))
    if len(db) <= w:
        return 0.0
    target = float(np.percentile(db, 75)) - within_db
    for i in range(len(db) - w):
        if np.median(db[i:i + w]) >= target and db[i] >= target - 3:
            return i * step
    return 0.0


def cut_times(beats: list[float], start: float, counts: list[int]) -> tuple[float, list[float]]:
    """Music offset (the first beat at `start`) and timeline cut times after each shot of `counts` beats."""
    b = np.asarray(beats)
    i = int(np.searchsorted(b, start - 0.12))  # first beat at (or just before) start
    i = min(i, len(b) - 1)
    m0 = float(b[i])
    cuts = [0.0]
    for n in counts:
        i += n
        if i >= len(b):  # past the last tracked beat: continue the median spacing
            step = float(np.median(np.diff(b)))
            cuts.append(round(cuts[-1] + n * step, 3))
        else:
            cuts.append(round(float(b[i]) - m0, 3))
    return m0, cuts


def motion(path: str, start: float, dur: float, w: int = 160, h: int = 90) -> np.ndarray:
    """Mean frame difference per frame (smoothed), sampled at the video's own frame rate."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(path),
                          "-vf", f"scale={w}:{h},format=gray", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    f = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)
    if len(f) < 3:
        return np.zeros(0)
    m = np.abs(np.diff(f, axis=0)).mean(axis=(1, 2))
    return np.convolve(m, np.ones(3) / 3, mode="same")


def peaks(m: np.ndarray, fps: float, gap: float = 0.42, k: float = 1.35) -> list[float]:
    """Times (s from the start) of motion peaks above k x median, at least `gap` apart."""
    if len(m) < 3:
        return []
    thr = float(np.median(m)) * k
    out: list[tuple[float, float]] = []
    for i in range(1, len(m) - 1):
        if m[i] >= thr and m[i] >= m[i - 1] and m[i] >= m[i + 1]:
            t = (i + 1) / fps
            if out and t - out[-1][0] < gap:
                if m[i] > out[-1][1]:
                    out[-1] = (t, float(m[i]))
                continue
            out.append((t, float(m[i])))
    return [round(t, 3) for t, _ in out]


def hits(path: str, start: float, dur: float, fps: float = 30.0, gap: float = 0.42) -> list[float]:
    """Clip-relative times of the hardest movements (hits, strokes) in a source window."""
    return [t for t in peaks(motion(path, start, dur), fps, gap) if t < dur - 0.1]
