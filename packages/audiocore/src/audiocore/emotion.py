"""Speech emotion hints from emotion2vec+ (optional; `pip install audiocore[emotion]`).

Model: emotion2vec+ large, FunASR Model Open Source License v1.1 (Alibaba Group).
Free to use, modify and share with attribution; weights are downloaded at
runtime and never bundled.

Read the output as a *hint*. On a real Turkish recording the model was right
about energy but often wrong about the category, and confidently so: a shouted
name came out "angry 1.00", a happy sentence "disgusted 0.87". Categories must
be combined with the words and the acoustic energy before drawing conclusions.
"""

from __future__ import annotations

import contextlib
import io
import logging
from dataclasses import dataclass

import numpy as np

MODEL_ID = "emotion2vec/emotion2vec_plus_large"

# Phrase chunking: the model works best on 1-6 s of speech.
MIN_PHRASE_S = 1.0
MAX_PHRASE_S = 6.0
PHRASE_BREAK_S = 0.30   # a pause this long ends a phrase
MIN_MODEL_INPUT_S = 0.5

LABELS_TR = {
    "angry": "sinirli", "disgusted": "iğrenme", "fearful": "korku", "happy": "mutlu",
    "neutral": "nötr", "other": "diğer", "sad": "üzgün", "surprised": "şaşkın",
    "unknown": "?",
}


@dataclass
class Phrase:
    start: float
    end: float
    text: str
    top: str                  # English label, e.g. "happy"
    scores: dict[str, float]  # label -> probability, top 3
    delta_db: float | None = None   # acoustic energy of the phrase vs baseline
    pitch_st: float | None = None

    @property
    def energy(self) -> str:
        """Acoustic arousal of the phrase: 'high' / 'normal' / 'low'."""
        if self.delta_db is None:
            return "normal"
        if self.delta_db >= 6.0 or (self.pitch_st or 0) >= 4.0:
            return "high"
        if self.delta_db <= -5.0:
            return "low"
        return "normal"


def phrases_from_units(units, total_s: float) -> list[tuple[float, float, list]]:
    """Group words (or segments) into phrases of ~1-6 s, split at pauses/punctuation."""
    groups: list[list] = []
    for u in units:
        if not groups:
            groups.append([u])
            continue
        cur = groups[-1]
        gap = u.start - cur[-1].end
        length = u.end - cur[0].start
        ends_sentence = cur[-1].text.endswith((".", "?", "!"))
        natural_break = (gap >= PHRASE_BREAK_S or ends_sentence) \
            and cur[-1].end - cur[0].start >= MIN_PHRASE_S
        if natural_break or length > MAX_PHRASE_S:
            groups.append([u])
        else:
            cur.append(u)
    # Merge a too-short last phrase into the previous one.
    if len(groups) > 1 and groups[-1][-1].end - groups[-1][0].start < MIN_PHRASE_S:
        groups[-2].extend(groups.pop())
    return [(g[0].start, min(g[-1].end, total_s), g) for g in groups]


class EmotionModel:
    """Loads once, classifies many clips. Loading takes ~10-50 s (first run downloads ~1 GB)."""

    def __init__(self, device: str = "auto"):
        import torch
        from funasr import AutoModel

        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = device
        logging.getLogger().setLevel(logging.ERROR)  # FunASR logs every weight at INFO
        with contextlib.redirect_stdout(io.StringIO()):
            self.model = AutoModel(model=MODEL_ID, hub="hf", disable_update=True,
                                   device=device, log_level="ERROR")

    def classify(self, y: np.ndarray, sr: int) -> dict[str, float]:
        """Probabilities per English label for one clip (16 kHz mono)."""
        with contextlib.redirect_stdout(io.StringIO()):
            res = self.model.generate(y.astype(np.float32), granularity="utterance",
                                      extract_embedding=False, disable_pbar=True)
        r = res[0]
        out = {}
        for label, score in zip(r["labels"], r["scores"]):
            name = label.split("/")[-1].strip("<>")
            name = "unknown" if name == "unk" else name
            out[name] = float(score)
        return out


def analyze_emotions(model: EmotionModel, y: np.ndarray, sr: int, units) -> list[Phrase]:
    """Classify each phrase of a recording. `units` are WordStats from analysis."""
    phrases = []
    for start, end, group in phrases_from_units(units, y.size / sr):
        seg = y[int(start * sr):int(end * sr)]
        if seg.size < MIN_MODEL_INPUT_S * sr:
            continue
        scores = model.classify(seg, sr)
        top3 = dict(sorted(scores.items(), key=lambda kv: -kv[1])[:3])
        deltas = [u.delta_db for u in group]
        pitches = [u.pitch_st for u in group if u.pitch_st is not None]
        phrases.append(Phrase(
            start=round(start, 2), end=round(end, 2),
            text=" ".join(u.text for u in group),
            top=next(iter(top3)), scores={k: round(v, 2) for k, v in top3.items()},
            delta_db=round(float(np.median(deltas)), 1) if deltas else None,
            pitch_st=round(float(np.median(pitches)), 1) if pitches else None,
        ))
    return phrases
