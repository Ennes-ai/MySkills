"""Combine loudness, pitch and word timings into one analysis of a recording."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

from . import labels
from .baseline import Baseline
from .loudness import frame_db, integrated_lufs, span_level, speech_segments, speech_threshold
from .pitch import mask_silence, semitones, span_pitch, track_pitch

MIN_PAUSE_S = 0.30
# Pitch variability (std of semitones across the clip):
MONOTONE_ST = 2.0   # below: flat, "dümdüz" delivery
LIVELY_ST = 4.0     # above: very animated delivery
# A saved baseline only describes one speaker. If the clip's median pitch is this
# far from it, the recording is almost certainly someone else (a male/female gap is
# ~12 st; one speaker's whole clip rarely moves more than ~5 st even when excited),
# and every word would read as shouting or whispering. Fall back to the clip itself.
BASELINE_MAX_ST = 7.0


@dataclass
class WordStats:
    text: str
    start: float
    end: float
    level_db: float        # dBFS, robust (90th percentile within the word)
    peak_db: float         # dBFS, loudest frame within the word
    delta_db: float        # vs baseline level
    pitch_hz: float | None
    pitch_st: float | None # vs baseline pitch, semitones
    slope_st: float | None # rise/fall across the word, semitones
    loudness: str          # label key, see labels.py
    pitch: str
    shape: str
    prob: float | None = None  # recognition confidence (words only)


@dataclass
class Analysis:
    duration_s: float
    language: str | None
    transcript: str
    units: list[WordStats]           # words if transcribed, else speech segments
    unit_kind: str                   # "word" | "segment"
    baseline: Baseline
    lufs: float | None
    rate_sps: float | None           # syllables per second while speaking
    rate_ratio: float | None
    pitch_std_st: float | None       # expressiveness
    pauses: list[tuple[float, float]]
    device: str | None = None
    # Frame-level curves for plotting; excluded from JSON reports.
    curves: dict = field(default_factory=dict, repr=False)
    # Optional emotion hints per phrase (emotion.Phrase), filled by add_emotions().
    phrases: list = field(default_factory=list)
    # Set when a saved baseline was given but ignored: {"pitch_hz", "clip_pitch_hz", "diff_st"}.
    baseline_rejected: dict | None = None

    @property
    def overall_delta_db(self) -> float:
        return float(np.median([u.delta_db for u in self.units])) if self.units else 0.0

    @property
    def overall_pitch_st(self) -> float | None:
        vals = [u.pitch_st for u in self.units if u.pitch_st is not None]
        return float(np.median(vals)) if vals else None

    @property
    def expressiveness(self) -> str:
        if self.pitch_std_st is None:
            return "unknown"
        if self.pitch_std_st < MONOTONE_ST:
            return "monotone"
        if self.pitch_std_st > LIVELY_ST:
            return "lively"
        return "normal"


def add_emotions(a: "Analysis", y: np.ndarray, sr: int, model=None, device: str = "auto"
                 ) -> "Analysis":
    """Fill a.phrases with emotion hints (needs audiocore[emotion])."""
    from .emotion import EmotionModel, analyze_emotions

    model = model or EmotionModel(device=device)
    a.phrases = analyze_emotions(model, y, sr, a.units)
    return a


_TR_VOWELS = "aeıioöuüâîûAEIİOÖUÜÂÎÛ"


def count_syllables(text: str, language: str | None) -> int:
    """Turkish: every vowel is exactly one syllable. Other languages: vowel groups."""
    if language == "tr":
        return sum(ch in _TR_VOWELS for ch in text)
    return len(re.findall(r"[aeiouyAEIOUY" + _TR_VOWELS + r"]+", text))


def analyze(y: np.ndarray, sr: int, *, words=None, language: str | None = None,
            baseline: Baseline | None = None, device: str | None = None,
            baseline_max_st: float | None = BASELINE_MAX_ST) -> Analysis:
    """Analyse a recording.

    words: list of transcribe.Word (with timestamps) or None. Without words the
    analysis falls back to energy-detected speech segments.
    baseline: the speaker's normal voice. None -> derived from this clip ("self"),
    in which case overall deltas are ~0 by definition and only *contrasts
    within the clip* are meaningful.
    baseline_max_st: if the clip's median pitch is further than this from the
    baseline's, the baseline belongs to another speaker and is ignored (the reason
    is kept in Analysis.baseline_rejected). None disables the check.
    """
    times, db = frame_db(y, sr)
    p_times, f0 = track_pitch(y, sr)
    segments = speech_segments(times, db)
    active = db > speech_threshold(db)
    f0 = mask_silence(f0, p_times, times, active)

    if words:
        spans = [(w.text, w.start, w.end, w.prob) for w in words]
        unit_kind = "word"
    else:
        spans = [(f"#{i + 1}", a, b, None) for i, (a, b) in enumerate(segments)]
        unit_kind = "segment"

    raw = []
    for text, start, end, prob in spans:
        level, peak = span_level(times, db, start, end, active=active)
        pitch_hz, slope = span_pitch(p_times, f0, start, end)
        raw.append((text, start, end, prob, level, peak, pitch_hz, slope))

    voiced = f0[np.isfinite(f0)]
    clip_pitch = float(np.median(voiced)) if voiced.size else None

    speaking_s = sum(b - a for a, b in segments)
    transcript = " ".join(w.text for w in words) if words else ""
    syl = count_syllables(transcript, language) if words else 0
    rate = syl / speaking_s if words and speaking_s > 0 and syl > 0 else None

    rejected = None
    if (baseline is not None and baseline_max_st is not None and baseline.pitch_hz
            and clip_pitch):
        diff = float(semitones(clip_pitch, baseline.pitch_hz))
        if abs(diff) > baseline_max_st:
            rejected = {"pitch_hz": round(baseline.pitch_hz, 1),
                        "clip_pitch_hz": round(clip_pitch, 1), "diff_st": round(diff, 1)}
            baseline = None

    if baseline is None:
        levels = [r[4] for r in raw]
        baseline = Baseline(
            level_db=float(np.median(levels)) if levels else float(np.percentile(db, 90)),
            pitch_hz=clip_pitch, rate_sps=rate, source="self",
        )

    units = []
    for text, start, end, prob, level, peak, pitch_hz, slope in raw:
        delta = level - baseline.level_db
        pitch_st = (float(semitones(pitch_hz, baseline.pitch_hz))
                    if pitch_hz and baseline.pitch_hz else None)
        units.append(WordStats(
            text=text, start=round(start, 3), end=round(end, 3),
            level_db=round(level, 1), peak_db=round(peak, 1), delta_db=round(delta, 1),
            pitch_hz=round(pitch_hz, 1) if pitch_hz else None,
            pitch_st=round(pitch_st, 1) if pitch_st is not None else None,
            slope_st=round(slope, 1) if slope is not None else None,
            loudness=labels.loudness_label(delta, voiced=pitch_hz is not None),
            pitch=labels.pitch_label(pitch_st),
            shape=labels.shape_label(slope), prob=round(prob, 2) if prob is not None else None,
        ))

    pitch_std = float(np.std(semitones(voiced, clip_pitch))) if voiced.size > 10 else None
    pauses = [(segments[i][1], segments[i + 1][0]) for i in range(len(segments) - 1)
              if segments[i + 1][0] - segments[i][1] >= MIN_PAUSE_S]

    return Analysis(
        duration_s=round(y.size / sr, 2), language=language, transcript=transcript,
        units=units, unit_kind=unit_kind, baseline=baseline, lufs=integrated_lufs(y, sr),
        rate_sps=round(rate, 2) if rate else None,
        rate_ratio=round(rate / baseline.rate_sps, 2) if rate and baseline.rate_sps else None,
        pitch_std_st=round(pitch_std, 1) if pitch_std is not None else None,
        pauses=[(round(a, 2), round(b, 2)) for a, b in pauses], device=device,
        baseline_rejected=rejected, curves={"times": times, "db": db, "pitch_times": p_times, "f0": f0},
    )
