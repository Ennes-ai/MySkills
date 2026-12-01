"""Record from the microphone until the speaker stops talking.

The decision logic (SilenceDetector) is separate from the audio device so it
can be tested with synthetic blocks and no microphone.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .loudness import to_db

BLOCK_S = 0.05          # 50 ms blocks
NOISE_CAL_S = 0.4       # first 0.4 s: measure room noise (speaker hasn't started yet)
SPEECH_OVER_NOISE_DB = 12.0
SPEECH_FLOOR_DBFS = -60.0  # never treat anything quieter as speech, however silent the room
MIN_SPEECH_S = 0.3      # speech must last this long *without a break* to count as started
EPS = 1e-9              # elapsed time is a running sum of 0.05 s steps: compare with tolerance


@dataclass
class SilenceDetector:
    """Feed it blocks; it says when to stop.

    Stops when: speech was heard and then `silence_s` of quiet followed
    ("silence"), or nothing was said for `start_timeout_s` ("no_speech").

    `max_s` is a soft limit: once reached, recording ends at the speaker's
    next short pause (`tail_pause_s`) instead of cutting a word in half
    ("max_duration"). A real 90 s recording was cut mid-sentence by the old
    hard limit. If the speaker never pauses, it stops `hard_extra_s` later
    ("hard_limit").
    """
    silence_s: float = 2.5  # 1.5 s cut a real speaker off during a thinking pause
    start_timeout_s: float = 10.0
    max_s: float = 180.0
    tail_pause_s: float = 0.4
    hard_extra_s: float = 30.0
    block_s: float = BLOCK_S

    elapsed: float = 0.0
    noise_db: float | None = None
    speech_s: float = 0.0   # total speech time
    run_s: float = 0.0      # current uninterrupted speech run
    quiet_s: float = 0.0
    started: bool = False
    reason: str | None = None
    _cal: list[float] = field(default_factory=list)

    def threshold(self) -> float:
        # In a very quiet room (noise suppression: ~-90 dBFS) noise + 12 dB would
        # let keyboard clicks count as speech, so the threshold has a floor.
        noise = self.noise_db if self.noise_db is not None else -80.0
        return max(noise + SPEECH_OVER_NOISE_DB, SPEECH_FLOOR_DBFS)

    def feed(self, block: np.ndarray) -> bool:
        """Returns True when recording should stop (see .reason)."""
        level = float(to_db(np.sqrt(np.mean(np.square(block, dtype=np.float64)))))
        self.elapsed += self.block_s

        if self.noise_db is None:
            self._cal.append(level)
            if self.elapsed >= NOISE_CAL_S:
                # Median, so a word started during calibration doesn't ruin it.
                self.noise_db = float(np.median(self._cal))
            return False

        if level > self.threshold():
            self.speech_s += self.block_s
            self.run_s += self.block_s
            self.quiet_s = 0.0
            if self.run_s >= MIN_SPEECH_S - 1e-9:
                self.started = True
        else:
            self.run_s = 0.0
            self.quiet_s += self.block_s

        if self.started and self.quiet_s >= self.silence_s:
            self.reason = "silence"
        elif not self.started and self.elapsed >= self.start_timeout_s:
            self.reason = "no_speech"
        elif self.elapsed >= self.max_s - EPS:
            if not self.started or self.quiet_s >= self.tail_pause_s - EPS:
                self.reason = "max_duration"      # at a pause: nothing is cut
            elif self.elapsed >= self.max_s + self.hard_extra_s - EPS:
                self.reason = "hard_limit"        # never paused: last resort
        return self.reason is not None


WAKE_S = 0.25  # silence first: idle sound cards swallow the first ~0.1-0.2 s


def _tone(freq: float, dur: float, sr: int) -> np.ndarray:
    t = np.arange(int(dur * sr)) / sr
    env = np.minimum(1.0, np.minimum(t, dur - t) / 0.02)  # 20 ms fade in/out, no clicks
    return 0.35 * np.sin(2 * np.pi * freq * t) * env


def beep(freq: float = 880.0, dur: float = 0.4, sr: int = 16_000) -> None:
    """Single tone, preceded by silence so a sleeping sound card wakes up."""
    import sounddevice as sd

    sig = np.concatenate([np.zeros(int(WAKE_S * sr)), _tone(freq, dur, sr)])
    sd.play(sig.astype(np.float32), sr, blocking=True)


def cue(kind: str, sr: int = 16_000) -> None:
    """Start cue: rising two-note "di-dit". Stop cue: falling "dit-di".

    A 0.12 s beep was inaudible in a real test (sound card waking from idle),
    so cues are longer and start after a short silence.
    """
    import sounddevice as sd

    low, high = 660.0, 990.0
    notes = (low, high) if kind == "start" else (high, low)
    gap = np.zeros(int(0.06 * sr))
    sig = np.concatenate([np.zeros(int(WAKE_S * sr)), _tone(notes[0], 0.18, sr), gap,
                          _tone(notes[1], 0.28, sr)])
    sd.play(sig.astype(np.float32), sr, blocking=True)


def record(out: str | Path, *, silence_s: float = 2.5, start_timeout_s: float = 10.0,
           max_s: float = 180.0, sr: int = 16_000, beeps: bool = True,
           device: int | str | None = None) -> tuple[Path, str]:
    """Record to a WAV file. Returns (path, stop_reason).

    stop_reason: "silence" (normal), "no_speech", "max_duration" (soft limit,
    ended at a pause) or "hard_limit" (speaker never paused after the limit).
    """
    import sounddevice as sd
    import soundfile as sf

    det = SilenceDetector(silence_s=silence_s, start_timeout_s=start_timeout_s, max_s=max_s)
    block = int(BLOCK_S * sr)
    chunks: list[np.ndarray] = []

    if beeps:
        cue("start")
    with sd.InputStream(samplerate=sr, channels=1, dtype="float32", blocksize=block,
                        device=device) as stream:
        while True:
            data, _overflow = stream.read(block)
            mono = data[:, 0].copy()
            chunks.append(mono)
            if det.feed(mono):
                break
    if beeps:
        cue("stop")

    y = np.concatenate(chunks)
    # Trim the trailing silence that triggered the stop, keep 0.3 s of tail.
    if det.reason == "silence":
        keep = max(0, y.size - int((det.quiet_s - 0.3) * sr))
        y = y[:keep]

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    sf.write(out, y, sr)
    return out, det.reason or "unknown"
