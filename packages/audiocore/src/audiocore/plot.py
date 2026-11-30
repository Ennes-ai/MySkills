"""Draw loudness and pitch over time, with words marked. Agents can read PNGs."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .analysis import Analysis
from .labels import LOUDNESS_BANDS
from .pitch import semitones

BAND_COLORS = {"emphasis": "#f2c94c", "loud": "#f2994a", "shout": "#eb5757"}


def plot(a: Analysis, out: str | Path, title: str | None = None) -> Path:
    import matplotlib
    matplotlib.use("Agg")  # no window, file output only
    import matplotlib.pyplot as plt

    c = a.curves
    base = a.baseline.level_db
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 6), sharex=True,
                                   gridspec_kw={"height_ratios": [3, 2]})

    # Loudness relative to baseline, with the label bands as horizontal lines.
    rel = c["db"] - base
    ax1.plot(c["times"], rel, color="#2d6cdf", lw=1)
    ax1.axhline(0, color="black", lw=0.8, ls="--")
    lower = -5.0
    for upper, key in LOUDNESS_BANDS:
        if key in BAND_COLORS:
            ax1.axhspan(lower, min(upper, 30), color=BAND_COLORS[key], alpha=0.15)
        lower = upper
    for u in a.units:
        ax1.axvspan(u.start, u.end, color="grey", alpha=0.08)
        ax1.text((u.start + u.end) / 2, u.delta_db + 1.5, u.text, ha="center",
                 fontsize=8, rotation=0 if len(a.units) < 25 else 90)
    ax1.set_ylim(max(-30, float(np.nanmin(rel)) - 2), max(18, float(np.nanmax(rel)) + 5))
    ax1.set_ylabel("dB vs baseline")
    ax1.set_title(title or f"Loudness & pitch · baseline {base:.1f} dBFS ({a.baseline.source})")

    # Pitch in semitones relative to baseline pitch.
    ref = a.baseline.pitch_hz
    if ref:
        ax2.plot(c["pitch_times"], semitones(c["f0"], ref), ".", ms=2, color="#9b51e0")
        ax2.axhline(0, color="black", lw=0.8, ls="--")
    ax2.set_ylabel("pitch (st vs baseline)")
    ax2.set_xlabel("time (s)")
    for s, e in a.pauses:
        ax2.axvspan(s, e, color="#bdbdbd", alpha=0.3)

    fig.tight_layout()
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=110)
    plt.close(fig)
    return out
