"""voice-sense meets the edit: the words the speaker hits hardest become
punch-ins (a quick zoom on the picture) with a small sound effect.

A "stressed" word is one that stands out from the words around it, not one
that is loud in absolute terms: narration drifts up and down by a few dB per
sentence, so each word is compared with its neighbours (±2 s). Pitch jumps
count too, at a lower weight (Turkish stress is often pitch, not volume).
Punches are rationed: they lose their effect when they come every few seconds.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .captions import NO_HIGHLIGHT, _bare, _key

NEIGHBOUR_S = 2.0     # compare a word with the words this close to it
MIN_LIFT = 4.0        # score needed to count as stressed (dB, pitch counts 0.4 dB per st)
PITCH_WEIGHT = 0.4
MIN_GAP_S = 4.0       # never two punches closer than this
EVERY_S = 7.0         # at most one punch per this many seconds on average

SR = 48000


def stress_scores(units) -> list[float]:
    """How much each word stands out from its neighbours (units: WordStats)."""
    scores = []
    for i, u in enumerate(units):
        near = [v for j, v in enumerate(units) if j != i and abs(v.start - u.start) <= NEIGHBOUR_S]
        if len(near) < 2:
            scores.append(0.0)
            continue
        lift = u.delta_db - float(np.median([v.delta_db for v in near]))
        p = [v.pitch_st for v in near if v.pitch_st is not None]
        pitch = (u.pitch_st - float(np.median(p))) if u.pitch_st is not None and p else 0.0
        scores.append(lift + PITCH_WEIGHT * max(pitch, 0.0))
    return scores


def find_punches(units, total: float, *, offset: float = 0.0, min_lift: float = MIN_LIFT,
                 min_gap: float = MIN_GAP_S, every: float = EVERY_S, zoom: float | None = None,
                 sfx: str | None = None) -> list[dict]:
    """Pick the strongest stressed words, spaced out. Times are timeline seconds."""
    scores = stress_scores(units)
    cand = sorted(((s, u) for s, u in zip(scores, units)
                   if s >= min_lift and len(_bare(u.text)) >= 3 and _key(u.text) not in NO_HIGHLIGHT),
                  key=lambda x: -x[0])
    limit = max(1, int(total / every))
    chosen: list[tuple[float, object]] = []
    for s, u in cand:
        if len(chosen) >= limit:
            break
        if all(abs(u.start - c.start) >= min_gap for _, c in chosen):
            chosen.append((s, u))
    out = []
    for s, u in sorted(chosen, key=lambda x: x[1].start):
        p = {"at": round(u.start + offset, 2), "word": _bare(u.text), "score": round(s, 1), "auto": True}
        if zoom:
            p["zoom"] = zoom
        if sfx:
            p["sfx"] = sfx
        out.append(p)
    return out


def merge_punches(plan: dict, punches: list[dict]) -> dict:
    """Replace earlier auto punches; hand-placed ones stay."""
    plan["punches"] = [p for p in plan.get("punches", []) if not p.get("auto")] + punches
    plan["punches"].sort(key=lambda p: p["at"])
    return plan


HOOK_HOLD_S = 2.5          # first shot longer than push-in + this: release the hook zoom
HOOK_RELEASE_AFTER_S = 1.0  # ... this long after the push-in ends
HOOK_RELEASE_S = 0.8        # ... easing back to 1.0 over this long


def zoom_expr(punches: list[dict], rise: float = 0.07, hook: dict | None = None,
              hook_until: float = 0.0) -> str:
    """ffmpeg expression of t: 1 + quick rise to each punch's zoom, then ease back.
    hook: slow eased push-in to hook["zoom"] over hook["dur"], held until the first cut. When
    the first shot is long (more than HOOK_HOLD_S after the push-in), it eases back out instead
    of staying zoomed for the whole shot."""
    terms = []
    if hook and hook_until > 0 and float(hook.get("zoom", 1)) > 1:
        z, d = float(hook["zoom"]), max(float(hook["dur"]), 0.1)
        if hook_until <= d + HOOK_HOLD_S:
            terms.append(f"{z - 1:.4f}*if(lt(t,{hook_until:.3f}),sin(PI/2*min(t/{d:.3f},1)),0)")
        else:
            rel, out = d + HOOK_RELEASE_AFTER_S, HOOK_RELEASE_S
            terms.append(f"{z - 1:.4f}*if(lt(t,{rel:.3f}),sin(PI/2*min(t/{d:.3f},1)),"
                         f"if(lt(t,{rel + out:.3f}),0.5*(1+cos(PI*(t-{rel:.3f})/{out:.3f})),0))")
    for p in punches:
        a, d, z = float(p["at"]), float(p["dur"]), float(p["zoom"])
        r = min(rise, d / 2)
        terms.append(f"{z - 1:.4f}*if(between(t,{a:.3f},{a + r:.3f}),sin(PI/2*(t-{a:.3f})/{r:.3f}),"
                     f"if(between(t,{a + r:.3f},{a + d:.3f}),0.5*(1+cos(PI*(t-{a + r:.3f})/{d - r:.3f})),0))")
    return "1+" + "+".join(terms) if terms else "1"


def dip_expr(times: list[float], dip_db: float, down: float = 0.06, up: float = 0.45) -> str:
    """Linear gain expression of t for the music: a quick dip of dip_db at each time, then back."""
    terms = [f"if(between(t,{a - down:.3f},{a:.3f}),(t-{a - down:.3f})/{down:.3f},"
             f"if(between(t,{a:.3f},{a + up:.3f}),1-(t-{a:.3f})/{up:.3f},0))" for a in times]
    if not terms:
        return "1"
    return f"pow(10,{dip_db:.2f}*min(1,{'+'.join(terms)})/20)"


# ---- built-in sound effects (synthesised: no licences to worry about) -----------


def _onepole(x: np.ndarray, cutoff) -> np.ndarray:
    a = np.broadcast_to(np.exp(-2 * np.pi * np.asarray(cutoff, dtype=float) / SR), x.shape)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(len(x)):
        acc = (1 - a[i]) * x[i] + a[i] * acc
        y[i] = acc
    return y


def _synth(name: str) -> np.ndarray:
    rng = np.random.default_rng(7)
    if name == "pop":
        t = np.arange(int(0.12 * SR)) / SR
        return np.sin(2 * np.pi * (500 * t + 3600 * t ** 2)) * np.exp(-t * 40)
    if name == "whoosh":
        t = np.arange(int(0.45 * SR)) / SR
        env = np.sin(np.pi * t / t[-1])
        return _onepole(rng.standard_normal(len(t)), 400 + 4000 * env) * env ** 2
    if name == "impact":
        t = np.arange(int(1.2 * SR)) / SR
        return (np.sin(2 * np.pi * (38 * t + 9 * (1 - np.exp(-10 * t)))) * np.exp(-t * 3.5)
                + 0.4 * _onepole(rng.standard_normal(len(t)), 2500) * np.exp(-t * 18))
    if name == "tick":
        t = np.arange(int(0.05 * SR)) / SR
        return np.sin(2 * np.pi * 2200 * t) * np.exp(-t * 120)
    if name == "swish":  # short, bright, for small punches
        t = np.arange(int(0.22 * SR)) / SR
        env = np.sin(np.pi * t / t[-1]) ** 3
        return _onepole(rng.standard_normal(len(t)), 1500 + 6000 * t / t[-1]) * env
    raise ValueError(f"unknown built-in sound '{name}' (use {', '.join(BUILTIN_SFX)})")


BUILTIN_SFX = ("pop", "whoosh", "impact", "tick", "swish")


def builtin_sfx(name: str, folder: Path) -> Path:
    """WAV of a built-in sound, made once and kept in `folder`."""
    import soundfile as sf

    f = Path(folder) / f"{name}.wav"
    if not f.is_file():
        f.parent.mkdir(parents=True, exist_ok=True)
        x = _synth(name)
        x = x / np.abs(x).max() * 0.8
        sf.write(f, np.stack([x, x], 1).astype(np.float32), SR)
    return f
