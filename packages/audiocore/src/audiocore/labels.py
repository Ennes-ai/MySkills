"""Turn relative numbers into words. All thresholds live here so they can be tuned.

Starting points (to be tuned on real recordings):
- Loudness: +6 dB is clearly perceived as louder (about 1.5x as loud),
  +10 dB is perceived as "twice as loud".
- Pitch: a shift of ~3 semitones is clearly audible as raised/lowered voice.
"""

from __future__ import annotations

# (upper bound of delta dB vs baseline, label key)
LOUDNESS_BANDS = [
    (-12.0, "whisper"),
    (-5.0, "quiet"),
    (4.0, "normal"),
    (8.0, "emphasis"),
    (12.0, "loud"),
    (float("inf"), "shout"),
]

PITCH_RAISED_ST = 3.0
SLOPE_ST = 2.0          # change across one word to count as rising/falling
RATE_FAST = 1.25        # ratio vs baseline rate
RATE_SLOW = 0.80

TEXT = {
    "en": {
        "whisper": "whisper", "quiet": "quiet", "normal": "normal",
        "emphasis": "emphasis", "loud": "loud", "shout": "SHOUT",
        "high": "high", "low": "low", "rising": "rising", "falling": "falling", "flat": "flat",
        "fast": "fast", "slow": "slow",
    },
    "tr": {
        "whisper": "fısıltı", "quiet": "kısık", "normal": "normal",
        "emphasis": "vurgu", "loud": "yüksek", "shout": "BAĞIRMA",
        "high": "tiz", "low": "pes", "rising": "yükselen", "falling": "düşen", "flat": "düz",
        "fast": "hızlı", "slow": "yavaş",
    },
}


WHISPER_UNVOICED_DB = -4.0  # an unvoiced word this much below normal is a whisper


def loudness_label(delta_db: float, voiced: bool = True) -> str:
    """voiced=False means no pitch was found in the word. Whispering has no
    vocal-fold vibration, so a quiet word without pitch is a whisper even if
    it is not extremely quiet."""
    if not voiced and delta_db <= WHISPER_UNVOICED_DB:
        return "whisper"
    for upper, key in LOUDNESS_BANDS:
        if delta_db < upper:
            return key
    return "shout"


def pitch_label(delta_st: float | None) -> str:
    if delta_st is None:
        return "normal"
    if delta_st >= PITCH_RAISED_ST:
        return "high"
    if delta_st <= -PITCH_RAISED_ST:
        return "low"
    return "normal"


def shape_label(slope_st: float | None) -> str:
    if slope_st is None:
        return "flat"
    if slope_st >= SLOPE_ST:
        return "rising"
    if slope_st <= -SLOPE_ST:
        return "falling"
    return "flat"


def rate_label(ratio: float | None) -> str:
    if ratio is None:
        return "normal"
    if ratio >= RATE_FAST:
        return "fast"
    if ratio <= RATE_SLOW:
        return "slow"
    return "normal"


def t(key: str, lang: str) -> str:
    return TEXT.get(lang, TEXT["en"]).get(key, key)
