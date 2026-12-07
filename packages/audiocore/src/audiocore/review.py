"""Review an edited short video (Reels/TikTok/Shorts): measure what makes the
sound feel seamless or not, and prepare frames for an agent to judge whether
the picture matches what is being said.

Measured here (numbers): loudness vs platform target, level jumps and clicks at
cuts, cuts in the middle of words, loudness differences between shots, voice vs
background balance, cut timing vs music beats.
Judged by the agent (frames + transcript): does the picture match the voice,
caption readability, style.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .loudness import frame_db, speech_threshold
from .video import (STANDARD_SIZES, VideoInfo, contact_sheet, content_layout, detect_cuts,
                    frame_at, gray_frames, loudness, probe)

# ---- thresholds (see skills/reels-editor/references/review-criteria.md) ----
TARGET_LUFS = -14.0       # common target for Reels/TikTok/Shorts (not an official Meta spec)
LUFS_TOLERANCE = 1.0
MAX_TRUE_PEAK = -1.0      # dBTP; re-encoding can push higher peaks into clipping
CUT_WINDOW_S = 1.5        # level compared over 1.5 s each side: long enough to
                          # average out syllables, short enough to stay in one shot
CUT_GUARD_S = 0.03        # skip the frames right at the cut
JUMP_MILD_DB = 3.0        # background (music, game sound) changing at a cut
JUMP_STRONG_DB = 6.0
SPEECH_JUMP_MILD_DB = 5.0     # narration naturally varies ±3-4 dB between phrases
SPEECH_JUMP_STRONG_DB = 8.0
MIN_BG_FRAMES = 100           # need >= 1 s of background to compare voice vs background
SHOT_DEVIATION_DB = 6.0   # a shot this much louder/quieter than the typical shot
MID_WORD_MARGIN_S = 0.04  # cut inside a word by more than this = word is chopped
CLICK_RATIO_DB = 20.0     # sharpest sample step vs typical step in the same ±10 ms.
                          # Measured: a hard edit 23.5 dB; 98 real cuts in 4 edited
                          # Reels (continuous audio) at most 16.3 dB.
GAP_GUARD_S = 0.08
VOICE_MARGIN_GOOD_DB = 10.0
VOICE_MARGIN_WEAK_DB = 6.0
ON_BEAT_S = 0.07          # ~2 frames at 30 fps
MAX_SHEET_FRAMES = 16


@dataclass
class CutCheck:
    """Sound across one picture cut.

    Voice-over videos usually keep one continuous narration while the picture
    cuts underneath, so a picture cut inside a word is harmless. What breaks
    the flow is the *sound* changing at the cut: narration getting louder or
    quieter, the background (music, game audio, meme clip) jumping, or a click.
    """
    t: float
    speech_jump_db: float | None   # narration level, 1.5 s after vs before
    bg_jump_db: float | None       # level between words, after vs before
    mid_word: str | None           # word the picture cut falls inside
    click: bool
    beat_offset_s: float | None = None

    @property
    def jump_db(self) -> float:
        vals = [v for v in (self.speech_jump_db, self.bg_jump_db) if v is not None]
        return max(vals, key=abs) if vals else 0.0

    @property
    def audio_edited(self) -> bool:
        """Evidence that the sound itself was cut here, not just the picture."""
        return self.click or (self.bg_jump_db is not None and abs(self.bg_jump_db) >= JUMP_MILD_DB)

    def _severity(self) -> int:
        """0 none, 1 mild, 2 strong; speech and background have different tolerances."""
        sev = 0
        if self.speech_jump_db is not None:
            v = abs(self.speech_jump_db)
            sev = max(sev, 2 if v >= SPEECH_JUMP_STRONG_DB else 1 if v >= SPEECH_JUMP_MILD_DB else 0)
        if self.bg_jump_db is not None:
            v = abs(self.bg_jump_db)
            sev = max(sev, 2 if v >= JUMP_STRONG_DB else 1 if v >= JUMP_MILD_DB else 0)
        return sev

    @property
    def issues(self) -> list[str]:
        out = []
        sev = self._severity()
        if sev == 2:
            out.append("jump_strong")
        elif sev == 1:
            out.append("jump_mild")
        if self.mid_word and self.audio_edited:
            out.append("mid_word")
        if self.click:
            out.append("click")
        return out


@dataclass
class Shot:
    start: float
    end: float
    level_db: float
    deviation_db: float


@dataclass
class Review:
    path: str
    info: VideoInfo
    loud: dict
    transcript: str
    words: list
    speech_ratio: float
    voice_margin_db: float | None
    tempo_bpm: float | None
    on_beat_ratio: float | None
    cuts: list[CutCheck]
    shots: list[Shot]
    phrases: list[tuple[float, float, str]] = field(default_factory=list)
    sheet: str | None = None
    layout: dict = field(default_factory=dict)

    @property
    def standard_size(self) -> bool:
        i = self.info
        return (i.width, i.height) in STANDARD_SIZES or (i.height, i.width) in STANDARD_SIZES

    @property
    def screen_recording(self) -> bool:
        """The file shows the video inside an app, not the video itself."""
        return self.layout.get("kind") == "framed"


def _level(times, db, a, b, active=None):
    m = (times >= a) & (times <= b)
    if active is not None and (m & active).sum() >= 2:
        m &= active
    return float(np.median(db[m])) if m.any() else float("nan")


INAUDIBLE_DBFS = -55.0  # background below this on both sides of a cut is ignored
MIN_SIDE_FRAMES = 15  # 150 ms of frames needed on each side for a fair comparison


def _masked_level(times, db, a, b, mask):
    m = (times >= a) & (times <= b) & mask
    return float(np.median(db[m])) if m.sum() >= MIN_SIDE_FRAMES else None


def click_at(y, sr, t) -> bool:
    """A click is a one-sample discontinuity far sharper than the audio right next to it.

    Compared with the 75th percentile of sample-to-sample changes in the same
    ±10 ms, not with a wider context: against a wider window that contains
    silence, every ordinary speech onset looked like a click (verified on real
    edits). The 75th percentile keeps a half-silent window from lowering the
    reference.
    """
    i = int(t * sr)
    near = y[max(0, i - int(0.01 * sr)): i + int(0.01 * sr)]
    if near.size < 8:
        return False
    d = np.abs(np.diff(near))
    peak = d.max()
    ref = np.percentile(d, 75) + 1e-6
    return bool(20 * np.log10(peak / ref) >= CLICK_RATIO_DB and peak > 0.05)


def review(path: str | Path, *, language: str | None = None, vocab: list[str] | None = None,
           frames_dir: str | Path | None = None, transcribe_speech: bool = True) -> Review:
    import librosa

    from .emotion import phrases_from_units
    from .io import load_audio

    path = Path(path)
    info = probe(path)
    loud = loudness(path) if info.has_audio else {}
    y, sr = load_audio(path) if info.has_audio else (np.zeros(16000, np.float32), 16000)
    times, db = frame_db(y, sr)
    active = db > speech_threshold(db)

    words = []
    if transcribe_speech and info.has_audio:
        from .transcribe import transcribe
        words, language, _ = transcribe(y, sr, language=language, vocab=vocab)
    transcript = " ".join(w.text for w in words)
    speech_s = sum(w.end - w.start for w in words)

    # Voice vs background: level inside words vs non-silent gaps between words.
    # Gaps exclude GAP_GUARD_S around every word: recogniser boundaries are
    # loose, and a word's decaying tail would otherwise count as "background".
    in_word = np.zeros_like(times, dtype=bool)
    near_word = np.zeros_like(times, dtype=bool)
    for w in words:
        in_word |= (times >= w.start) & (times <= w.end)
        near_word |= (times >= w.start - GAP_GUARD_S) & (times <= w.end + GAP_GUARD_S)
    span = (times >= words[0].start) & (times <= words[-1].end) if words else in_word
    gaps = span & ~near_word & active
    voice_margin = (float(np.median(db[in_word & active]) - np.median(db[gaps]))
                    if words and gaps.sum() >= MIN_BG_FRAMES and (in_word & active).any() else None)

    # Music beats (meaningful mainly when music is present).
    tempo, beats = None, np.array([])
    if info.has_audio:
        t_est, beat_frames = librosa.beat.beat_track(y=y, sr=sr, units="time")
        tempo = float(np.atleast_1d(t_est)[0]) if np.size(t_est) else None
        beats = np.asarray(beat_frames)

    speech_frames = in_word & active
    bg_frames = ~near_word if words else active

    def side_jump(mask):
        # Each side stays inside its own shot: never reach past a neighbouring cut.
        lo = max(t - CUT_WINDOW_S, prev_cut + CUT_GUARD_S)
        hi = min(t + CUT_WINDOW_S, next_cut - CUT_GUARD_S)
        b = _masked_level(times, db, lo, t - CUT_GUARD_S, mask)
        a = _masked_level(times, db, t + CUT_GUARD_S, hi, mask)
        if b is None or a is None:
            return None
        if max(a, b) < INAUDIBLE_DBFS:  # both sides near silence: difference is inaudible
            return 0.0
        return round(a - max(b, INAUDIBLE_DBFS - 10), 1)

    cuts = []
    cut_times = detect_cuts(path)
    for k, t in enumerate(cut_times):
        prev_cut = cut_times[k - 1] if k > 0 else -1e9
        next_cut = cut_times[k + 1] if k + 1 < len(cut_times) else 1e9
        chopped = next((w.text for w in words
                        if w.start + MID_WORD_MARGIN_S < t < w.end - MID_WORD_MARGIN_S), None)
        offset = float(beats[np.argmin(np.abs(beats - t))] - t) if beats.size else None
        cuts.append(CutCheck(t=t, speech_jump_db=side_jump(speech_frames) if words else None,
                             bg_jump_db=side_jump(bg_frames), mid_word=chopped,
                             click=click_at(y, sr, t) if info.has_audio else False,
                             beat_offset_s=round(offset, 3) if offset is not None else None))
    on_beat = (sum(abs(c.beat_offset_s) <= ON_BEAT_S for c in cuts) / len(cuts)
               if cuts and beats.size else None)

    bounds = [0.0] + [c.t for c in cuts] + [info.duration]
    raw_shots = [(a, b, _level(times, db, a, b, active)) for a, b in zip(bounds, bounds[1:]) if b - a > 0.3]
    med = float(np.nanmedian([s[2] for s in raw_shots])) if raw_shots else 0.0
    shots = [Shot(round(a, 2), round(b, 2), round(lv, 1), round(lv - med, 1)) for a, b, lv in raw_shots]

    phrases = [(round(a, 2), round(b, 2), " ".join(w.text for w in g))
               for a, b, g in phrases_from_units(words, info.duration)] if words else []

    r = Review(path=str(path), info=info, loud=loud, transcript=transcript, words=words,
               speech_ratio=round(speech_s / info.duration, 2) if info.duration else 0.0,
               voice_margin_db=round(voice_margin, 1) if voice_margin is not None else None,
               tempo_bpm=round(tempo, 1) if tempo else None,
               on_beat_ratio=round(on_beat, 2) if on_beat is not None else None,
               cuts=cuts, shots=shots, phrases=phrases)
    try:
        r.layout = content_layout(gray_frames(path, info.duration))
    except RuntimeError:
        r.layout = {}

    if frames_dir:
        r.sheet = str(_make_sheet(r, Path(frames_dir)))
    return r


ISSUE_TR = {"jump_strong": "belirgin ses sıçraması", "jump_mild": "hafif ses sıçraması",
            "mid_word": "kelime ortasında kesim", "click": "sert ses kesimi / tık (fade yok)"}


def to_text(r: Review, max_cuts: int = 40) -> str:
    """Compact Turkish report for the agent."""
    i = r.info
    lines = [f"[reels inceleme · {Path(r.path).name} · {i.duration:.1f} s · "
             f"{i.width}x{i.height} {i.fps:.0f} fps]"]
    lay = r.layout
    if r.screen_recording:
        lines.append(
            f"⚠ EKRAN KAYDI gibi: karenin video boyunca hiç değişmeyen kısmı %{lay['frozen'] * 100:.0f} "
            "(uygulama arayüzü; bitmiş videolarda %0-2). Bu dosya bitmiş video değil, editörün "
            "kaydı: ses seviyesi, çözünürlük ve güvenli alan ölçümleri son videoyu anlatmaz. "
            "İçerik, kurgu ve seslendirme yorumlanabilir; kesin ölçüm için gerçek dışa aktarımı "
            "(1080x1920) iste. Kareye bakıp doğrula.")
    elif lay.get("kind") == "letterbox":
        lines.append(f"⚠ siyah bant: karenin siyah şerit kısmı %{lay['bars'] * 100:.0f}; "
                     "dikey 9:16'yı doldurmuyor.")
    if not r.standard_size:
        lines.append(f"⚠ standart dışı boyut {i.width}x{i.height} (Reels için 1080x1920): "
                     + ("ekran kaydının boyutu." if r.screen_recording else
                        "düşük çözünürlüklü dışa aktarım ya da ekran kaydı olabilir."))

    if r.loud:
        lufs, tp = r.loud["lufs"], r.loud["true_peak_dbtp"]
        lufs_ok = abs(lufs - TARGET_LUFS) <= LUFS_TOLERANCE
        tp_ok = tp <= MAX_TRUE_PEAK
        lines.append(
            f"ses seviyesi: {lufs:.1f} LUFS ({'✓' if lufs_ok else '✗'} hedef {TARGET_LUFS:.0f}±"
            f"{LUFS_TOLERANCE:.0f}, fark {lufs - TARGET_LUFS:+.1f}) · true peak {tp:.1f} dBTP "
            f"({'✓' if tp_ok else '✗'} ≤ {MAX_TRUE_PEAK:.0f}) · dinamik aralık {r.loud['lra_lu']:.1f} LU")
    else:
        lines.append("ses: yok")

    if r.words:
        lines.append(f'konuşma: videonun %{r.speech_ratio * 100:.0f}\'i · metin: "{r.transcript}"')
    else:
        lines.append("konuşma: yok (müzik/efekt videosu)")
    if r.voice_margin_db is not None:
        verdict = ("iyi" if r.voice_margin_db >= VOICE_MARGIN_GOOD_DB else
                   "sınırda" if r.voice_margin_db >= VOICE_MARGIN_WEAK_DB else "müzik/efekt konuşmayla yarışıyor")
        lines.append(f"konuşma-arka plan farkı: {r.voice_margin_db:+.1f} dB ({verdict}; ≥ "
                     f"{VOICE_MARGIN_GOOD_DB:.0f} iyi)")

    if r.tempo_bpm:
        beat = (f" · kesimlerin %{r.on_beat_ratio * 100:.0f}'i vuruşta (±{ON_BEAT_S * 1000:.0f} ms)"
                if r.on_beat_ratio is not None else "")
        note = " (konuşma ağırlıklı: ritim ölçümü zayıf)" if r.speech_ratio > 0.5 else ""
        lines.append(f"ritim: ~{r.tempo_bpm:.0f} BPM{beat}{note}")

    flagged = [c for c in r.cuts if c.issues]
    harmless = sum(1 for c in r.cuts if c.mid_word and not c.audio_edited)
    lines.append(f"geçişler: {len(r.cuts)} görüntü kesimi, {len(flagged)} tanesinde ses sorunu"
                 + (f" · {harmless} kesim kelime ortasında ama ses kesintisiz (sorun değil)"
                    if harmless else ""))
    for c in flagged[:max_cuts]:
        parts = [ISSUE_TR[k] for k in c.issues]
        if "mid_word" in c.issues:
            parts[parts.index(ISSUE_TR["mid_word"])] = f'kelime ortasında kesim ("{c.mid_word}")'
        detail = []
        if c.speech_jump_db is not None:
            detail.append(f"konuşma {c.speech_jump_db:+.1f} dB")
        if c.bg_jump_db is not None:
            detail.append(f"arka plan {c.bg_jump_db:+.1f} dB")
        beat = f" · vuruşa {c.beat_offset_s * 1000:+.0f} ms" if c.beat_offset_s is not None else ""
        detail_txt = f" ({', '.join(detail)})" if detail else ""
        lines.append(f"  {c.t:6.2f}s  {', '.join(parts)}{detail_txt}{beat}")

    loud_shots = [s for s in r.shots if abs(s.deviation_db) >= SHOT_DEVIATION_DB]
    if loud_shots:
        lines.append(f"sahne seviyeleri (tipik sahneden ≥{SHOT_DEVIATION_DB:.0f} dB farklı):")
        for s in loud_shots:
            word = "yüksek" if s.deviation_db > 0 else "kısık"
            lines.append(f"  {s.start:6.2f}-{s.end:6.2f}s  {s.deviation_db:+.1f} dB ({word})")
    if r.sheet:
        lines.append(f"görsel kontrol: {r.sheet} (her cümlenin ortasından bir kare)")
    return "\n".join(lines)


def _make_sheet(r: Review, out_dir: Path) -> Path:
    """One frame per spoken phrase (midpoint), or evenly spaced frames if silent."""
    if r.phrases:
        items = r.phrases
        if len(items) > MAX_SHEET_FRAMES:
            idx = np.linspace(0, len(items) - 1, MAX_SHEET_FRAMES).round().astype(int)
            items = [items[i] for i in idx]
        points = [((a + b) / 2, f"{a:.1f}s: {text}") for a, b, text in items]
    else:
        ts = np.linspace(0.5, max(0.5, r.info.duration - 0.5), 12)
        points = [(float(t), f"{t:.1f}s") for t in ts]
    frames = [(frame_at(r.path, t, out_dir / f"f{i:02d}_{t:05.1f}s.jpg"), cap)
              for i, (t, cap) in enumerate(points)]
    return contact_sheet(frames, out_dir / "sheet.png")
