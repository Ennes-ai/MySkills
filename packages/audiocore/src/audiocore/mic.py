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
MIN_SPEECH_S = 0.3      # ignore coughs/clicks shorter than this


@dataclass
class SilenceDetector:
    """Feed it blocks; it says when to stop.

    Stops when: speech was heard and then `silence_s` of quiet followed,
    or nothing was said for `start_timeout_s`, or `max_s` was reached.
    """
    silence_s: float = 1.5
    start_timeout_s: float = 10.0
    max_s: float = 60.0
    block_s: float = BLOCK_S

    elapsed: float = 0.0
    noise_db: float | None = None
    speech_s: float = 0.0
    quiet_s: float = 0.0
    reason: str | None = None
    _cal: list[float] = field(default_factory=list)

    @property
    def started(self) -> bool:
        return self.speech_s >= MIN_SPEECH_S

    def threshold(self) -> float:
        return (self.noise_db if self.noise_db is not None else -60.0) + SPEECH_OVER_NOISE_DB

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
            self.quiet_s = 0.0
        else:
            self.quiet_s += self.block_s

        if self.started and self.quiet_s >= self.silence_s:
            self.reason = "silence"
        elif not self.started and self.elapsed >= self.start_timeout_s:
            self.reason = "no_speech"
        elif self.elapsed >= self.max_s:
            self.reason = "max_duration"
        return self.reason is not None


def beep(freq: float = 880.0, dur: float = 0.12, sr: int = 16_000) -> None:
    """Short tone so the speaker knows when to start/stop talking."""
    import sounddevice as sd

    t = np.arange(int(dur * sr)) / sr
    tone = 0.2 * np.sin(2 * np.pi * freq * t) * np.hanning(t.size)
    sd.play(tone.astype(np.float32), sr, blocking=True)


def record(out: str | Path, *, silence_s: float = 1.5, start_timeout_s: float = 10.0,
           max_s: float = 60.0, sr: int = 16_000, beeps: bool = True,
           device: int | str | None = None) -> tuple[Path, str]:
    """Record to a WAV file. Returns (path, stop_reason).

    stop_reason: "silence" (normal), "no_speech", or "max_duration".
    """
    import sounddevice as sd
    import soundfile as sf

    det = SilenceDetector(silence_s=silence_s, start_timeout_s=start_timeout_s, max_s=max_s)
    block = int(BLOCK_S * sr)
    chunks: list[np.ndarray] = []

    if beeps:
        beep(880)
    with sd.InputStream(samplerate=sr, channels=1, dtype="float32", blocksize=block,
                        device=device) as stream:
        while True:
            data, _overflow = stream.read(block)
            mono = data[:, 0].copy()
            chunks.append(mono)
            if det.feed(mono):
                break
    if beeps:
        beep(660)

    y = np.concatenate(chunks)
    # Trim the trailing silence that triggered the stop, keep 0.3 s of tail.
    if det.reason == "silence":
        keep = max(0, y.size - int((det.quiet_s - 0.3) * sr))
        y = y[:keep]

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    sf.write(out, y, sr)
    return out, det.reason or "unknown"
