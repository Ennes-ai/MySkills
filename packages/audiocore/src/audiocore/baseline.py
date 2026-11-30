"""The speaker's normal voice, used as the zero point for everything else.

"Shouting" is not an absolute number: it depends on the microphone, its gain
and the speaker. So we record the person talking normally once, store their
typical level / pitch / rate, and describe every later recording relative to it.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path


def default_path() -> Path:
    root = os.environ.get("AUDIOCORE_HOME") or Path.home() / ".audiocore"
    return Path(root) / "baseline.json"


@dataclass
class Baseline:
    level_db: float          # typical word level, dBFS (90th pct per word, median across words)
    pitch_hz: float | None   # median F0 of voiced speech
    rate_sps: float | None   # syllables per second
    source: str = "profile"  # "profile" = saved recording, "self" = derived from the clip itself

    def save(self, path: str | Path | None = None) -> Path:
        path = Path(path) if path else default_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        return path

    @classmethod
    def load(cls, path: str | Path | None = None) -> "Baseline | None":
        path = Path(path) if path else default_path()
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        data["source"] = "profile"
        return cls(**data)
