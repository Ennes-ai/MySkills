"""Where to cut a talking video so the cut can't be heard.

From the narration alone (word timings + loudness) this finds:
- cut points: moments between words where a cut is inaudible, scored;
- tightening: pauses longer than a Reels-friendly length, with what to remove;
- filler words: candidates to cut ("şey", "yani", "ıı"...), never removed automatically.

A cut point is placed at the quietest 10 ms inside the gap between two words,
never inside a word.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

from .loudness import frame_db

# ---- tuning (see skills/reels-editor/references/cut-points.md) ----
MIN_GAP_S = 0.06          # narrower gaps between words are not cut candidates
MID_WORD_PAUSE_S = 0.25   # silence inside a recognised word must be this long to count
                          # (stop consonants make 50-120 ms of silence inside words)
JOIN_GAPS_S = 0.15        # silences closer than this are one pause (a breath in between)
EDGE_KEEP_S = 0.15        # keep this much silence before the first / after the last word
FULL_PAUSE_S = 0.40       # a pause this long earns the full "pause" score
FULL_DEPTH_DB = 20.0      # cut point this far below the speech level earns full "depth" score
W_PAUSE, W_DEPTH, W_PUNCT = 0.40, 0.35, 0.25
STRONG, GOOD = 0.70, 0.45

MAX_PAUSE_S = 0.60        # pauses longer than this get tightened
KEEP_AFTER_S = 0.12       # keep this much after the last word (breath, decay)
KEEP_BEFORE_S = 0.13      # and this much before the next word (onset)
FADE_S = 0.015            # fade in/out at every join: no clicks (2 x 15 ms = 30 ms)

FILLERS = {
    "tr": {"şey", "yani", "hani", "işte", "ıı", "ııı", "ee", "eee", "ım", "hmm", "ımm", "aa"},
    "en": {"um", "uh", "erm", "hmm", "like", "basically", "actually"},
}


@dataclass
class CutPoint:
    t: float                  # suggested cut time (s)
    gap_start: float
    gap_end: float
    before: str               # word before the gap
    after: str                # word after the gap
    depth_db: float           # speech level minus level at the cut
    punct: str                # ".", ",", "" — punctuation ending the word before
    score: float

    @property
    def strength(self) -> str:
        return "strong" if self.score >= STRONG else "good" if self.score >= GOOD else "weak"

    @property
    def gap_s(self) -> float:
        return round(self.gap_end - self.gap_start, 3)


@dataclass
class Trim:
    start: float              # remove [start, end)
    end: float
    pause_s: float            # original pause length

    @property
    def saved_s(self) -> float:
        return round(self.end - self.start, 3)


@dataclass
class Filler:
    word: str
    start: float
    end: float
    isolated: bool            # pause on at least one side: easy to cut cleanly


@dataclass
class CutPlan:
    duration: float
    cuts: list[CutPoint]
    trims: list[Trim]
    fillers: list[Filler]
    keep: list[tuple[float, float]] = field(default_factory=list)

    @property
    def saved_s(self) -> float:
        return round(sum(t.saved_s for t in self.trims), 2)


def _clean(word: str) -> str:
    return re.sub(r"[^\wçğıöşüâîû']", "", word.lower())


def _punct(word: str) -> str:
    w = word.rstrip()
    if w.endswith((".", "?", "!")):
        return "."
    if w.endswith((",", ";", ":")):
        return ","
    return ""


def score_cut(gap_s: float, depth_db: float, punct: str) -> float:
    """0..1: longer pause, deeper quiet and sentence ends make cleaner cuts."""
    pause = min(max(gap_s, 0.0) / FULL_PAUSE_S, 1.0)
    depth = min(max(depth_db, 0.0) / FULL_DEPTH_DB, 1.0)
    p = {".": 1.0, ",": 0.5}.get(punct, 0.0)
    return round(W_PAUSE * pause + W_DEPTH * depth + W_PUNCT * p, 3)


def tighten_interval(gap_start: float, gap_end: float) -> tuple[float, float] | None:
    """The part of a long pause to remove, leaving breathing room on both sides."""
    if gap_end - gap_start <= MAX_PAUSE_S:
        return None
    a, b = gap_start + KEEP_AFTER_S, gap_end - KEEP_BEFORE_S
    return (round(a, 3), round(b, 3)) if b - a > 0.05 else None


def keep_intervals(duration: float, removed: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Complement of the removed intervals within [0, duration]."""
    out, cur = [], 0.0
    for a, b in sorted(removed):
        if a > cur:
            out.append((round(cur, 3), round(a, 3)))
        cur = max(cur, b)
    if cur < duration:
        out.append((round(cur, 3), round(duration, 3)))
    return [(a, b) for a, b in out if b - a > 0.02]


def timecode(t: float, fps: float = 30.0) -> str:
    """HH:MM:SS:FF, the format CapCut and most editors show."""
    total_frames = int(round(t * fps))
    ff = total_frames % int(round(fps))
    s = total_frames // int(round(fps))
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}:{ff:02d}"


def find_gaps(times: np.ndarray, db: np.ndarray, words) -> list[tuple[float, float]]:
    """Pauses in the narration, from the audio energy and the word timings together.

    Recognisers often stretch word boundaries across pauses (a real 5 s pause
    showed no gap between word timestamps), so silence is detected from the
    energy. A silent run inside a word (stop consonants close the vocal tract
    for 50-120 ms) only counts when it is long enough to be a real pause.
    """
    from .loudness import speech_threshold

    quiet = db <= speech_threshold(db)
    hop = float(times[1] - times[0]) if times.size > 1 else 0.01
    runs, start = [], None
    for k, q in enumerate(quiet):
        if q and start is None:
            start = k
        elif not q and start is not None:
            runs.append((float(times[start]), float(times[k - 1]) + hop))
            start = None
    if start is not None:
        runs.append((float(times[start]), float(times[-1]) + hop))

    first = words[0].start if words else 0.0
    last = words[-1].end if words else 0.0
    gaps = []
    for a, b in runs:
        if b <= first or a >= last:       # leading/trailing silence: not between words
            continue
        a, b = max(a, first), min(b, last)
        inside = any(w.start + 0.04 < a and b < w.end - 0.04 for w in words)
        if b - a >= (MID_WORD_PAUSE_S if inside else MIN_GAP_S):
            gaps.append((a, b))
    # Recogniser gaps that the energy missed (e.g. a quiet breath, a soft room).
    for w1, w2 in zip(words, words[1:]):
        a, b = w1.end, w2.start
        if b - a >= MIN_GAP_S and not any(ga < b and a < gb for ga, gb in gaps):
            gaps.append((a, b))
    # A breath in the middle of a pause splits it into pieces: join them, or one
    # pause would show up as several cut candidates.
    merged: list[list[float]] = []
    for a, b in sorted(gaps):
        if merged and a - merged[-1][1] < JOIN_GAPS_S:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return [(a, b) for a, b in merged]


def plan_cuts(y: np.ndarray, sr: int, words, language: str | None = "tr") -> CutPlan:
    """Analyse narration and return cut points, pause trims and filler words."""
    times, db = frame_db(y, sr)
    duration = y.size / sr
    in_word = np.zeros_like(times, dtype=bool)
    for w in words:
        in_word |= (times >= w.start) & (times <= w.end)
    speech_level = float(np.percentile(db[in_word], 50)) if in_word.any() else float(np.max(db))

    cuts, trims = [], []
    # Silence before the first word and after the last one: dead air for Reels.
    if words and words[0].start - EDGE_KEEP_S > 0.05:
        trims.append(Trim(start=0.0, end=round(words[0].start - EDGE_KEEP_S, 3),
                          pause_s=round(words[0].start, 3)))
    if words and duration - words[-1].end - EDGE_KEEP_S > 0.05:
        trims.append(Trim(start=round(words[-1].end + EDGE_KEEP_S, 3), end=round(duration, 3),
                          pause_s=round(duration - words[-1].end, 3)))
    for a, b in find_gaps(times, db, words):
        before = max((w for w in words if w.start < a), key=lambda w: w.start, default=None)
        # The next word is the first one still going when the pause ends. Word
        # starts are often placed early (inside the pause), so "starts after the
        # pause" misses it; and a word stretched over the pause is `before`, not `after`.
        after = min((w for w in words if w.end > b and w is not before),
                    key=lambda w: w.start, default=None)
        if before is None or after is None:
            continue
        m = (times >= a) & (times <= b)
        if m.any():
            i = np.flatnonzero(m)[np.argmin(db[m])]
            t, level = float(times[i]), float(db[i])
        else:
            t, level = (a + b) / 2, speech_level
        depth = speech_level - level
        p = _punct(before.text)
        cuts.append(CutPoint(t=round(t, 3), gap_start=round(a, 3), gap_end=round(b, 3),
                             before=before.text.strip(), after=after.text.strip(),
                             depth_db=round(depth, 1), punct=p, score=score_cut(b - a, depth, p)))
        trim = tighten_interval(a, b)
        if trim:
            trims.append(Trim(start=trim[0], end=trim[1], pause_s=round(b - a, 3)))

    vocab = FILLERS.get(language or "tr", FILLERS["tr"])
    fillers = []
    for k, w in enumerate(words):
        if _clean(w.text) in vocab:
            prev_gap = w.start - words[k - 1].end if k > 0 else 1.0
            next_gap = words[k + 1].start - w.end if k + 1 < len(words) else 1.0
            fillers.append(Filler(word=w.text.strip(), start=round(w.start, 3), end=round(w.end, 3),
                                  isolated=max(prev_gap, next_gap) >= 0.15))

    trims.sort(key=lambda tr: tr.start)
    plan = CutPlan(duration=round(duration, 3), cuts=cuts, trims=trims, fillers=fillers)
    plan.keep = keep_intervals(duration, [(t.start, t.end) for t in trims])
    return plan


# ---- preview render ----

def render_tightened(src, out, keep: list[tuple[float, float]], has_video: bool = True,
                     fade_s: float = FADE_S) -> None:
    """Write a copy of `src` with only the `keep` intervals, joined with short
    audio fades so no join clicks. Uses an FFmpeg filter script (many segments
    would overflow the Windows command-line limit)."""
    import subprocess
    import tempfile
    from pathlib import Path

    parts, labels = [], []
    for i, (a, b) in enumerate(keep):
        d = b - a
        fo = max(d - fade_s, 0)
        if has_video:
            parts.append(f"[0:v]trim=start={a:.3f}:end={b:.3f},setpts=PTS-STARTPTS[v{i}];")
        parts.append(f"[0:a]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS,"
                     f"afade=t=in:d={fade_s},afade=t=out:st={fo:.3f}:d={fade_s}[a{i}];")
        labels.append(f"[v{i}][a{i}]" if has_video else f"[a{i}]")
    v = 1 if has_video else 0
    outs = "[v][a]" if has_video else "[a]"
    script = "".join(parts) + "".join(labels) + f"concat=n={len(keep)}:v={v}:a=1{outs}"

    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write(script)
        script_path = f.name
    # "-/option file" reads the option's value from a file (FFmpeg 7+; the old
    # -filter_complex_script was removed).
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src),
           "-/filter_complex", script_path]
    cmd += (["-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20"]
            if has_video else ["-map", "[a]"])
    cmd += ["-c:a", "aac", "-b:a", "192k", str(out)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg render failed: {proc.stderr.strip()[-400:]}")
    finally:
        Path(script_path).unlink(missing_ok=True)


# ---- reports ----

STRENGTH_TR = {"strong": "güçlü", "good": "iyi", "weak": "zayıf"}


def to_text(plan: CutPlan, fps: float = 30.0, max_rows: int = 25) -> str:
    good = sorted([c for c in plan.cuts if c.strength != "weak"], key=lambda c: -c.score)
    lines = [f"[kesim noktaları · {plan.duration:.1f} s · {len(plan.cuts)} aday, "
             f"{sum(c.strength == 'strong' for c in plan.cuts)} güçlü, "
             f"{sum(c.strength == 'good' for c in plan.cuts)} iyi]"]
    lines.append("en temiz kesimler (puan · zaman kodu · arasındaki boşluk · sessizlik derinliği):")
    for c in sorted(good[:max_rows], key=lambda c: c.t):
        end = {".": " ⟂ cümle sonu", ",": " · virgül"}.get(c.punct, "")
        lines.append(f"  {c.score:.2f} {STRENGTH_TR[c.strength]:<6} {timecode(c.t, fps)}  "
                     f"{c.gap_s * 1000:4.0f} ms  −{c.depth_db:4.1f} dB  "
                     f'"{c.before}" | "{c.after}"{end}')
    if plan.trims:
        lines.append(f"uzun duraklamalar (> {MAX_PAUSE_S:.1f} s) → {KEEP_AFTER_S + KEEP_BEFORE_S:.2f} s'ye "
                     f"kısaltılabilir, toplam {plan.saved_s:.1f} s kazanç "
                     f"({plan.duration:.1f} → {plan.duration - plan.saved_s:.1f} s):")
        for tr in plan.trims:
            lines.append(f"  {timecode(tr.start, fps)} – {timecode(tr.end, fps)}  "
                         f"duraklama {tr.pause_s:.2f} s, sil {tr.saved_s:.2f} s")
    if plan.fillers:
        iso = sum(f.isolated for f in plan.fillers)
        lines.append(f"dolgu kelimeleri ({len(plan.fillers)}, {iso} tanesi temiz kesilebilir; "
                     "otomatik silinmez, karar senin):")
        lines.append("  " + ", ".join(f'"{f.word}" {timecode(f.start, fps)}' + ("" if f.isolated else "*")
                                      for f in plan.fillers[:40]))
        if any(not f.isolated for f in plan.fillers):
            lines.append("  * = cümleye yapışık, kesmek zor")
    return "\n".join(lines)


def to_cut_list(plan: CutPlan, fps: float = 30.0) -> str:
    """Plain text an editor can follow in CapCut, one action per line."""
    rows = ["# Kesim listesi — CapCut'ta zaman çizelgesinde bu zaman kodlarına git",
            f"# fps={fps:g} · süre {timecode(plan.duration, fps)}",
            "", "## Duraklama kısaltma (aradaki kısmı sil)"]
    for tr in plan.trims:
        rows.append(f"SİL   {timecode(tr.start, fps)}  →  {timecode(tr.end, fps)}   ({tr.saved_s:.2f} s)")
    rows += ["", "## Temiz kesim noktaları (sahne geçişi / B-roll / meme buraya)"]
    for c in sorted([c for c in plan.cuts if c.strength == "strong"], key=lambda c: c.t):
        rows.append(f"KES   {timecode(c.t, fps)}   \"{c.before}\" | \"{c.after}\"")
    rows += ["", "## Dolgu kelimeleri (istersen sil)"]
    for f in plan.fillers:
        rows.append(f"DOLGU {timecode(f.start, fps)}  →  {timecode(f.end, fps)}   \"{f.word}\""
                    + ("" if f.isolated else "  (yapışık)"))
    return "\n".join(rows) + "\n"
