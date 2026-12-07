"""Animated layers: a layer is split into parts (whole card, words, code lines)
that are moved, scaled, faded and recoloured frame by frame.

Four independent channels per layer (names are what a plan.json uses):

  anim       entrance  none fade up pop zoom drop spin slide_left slide_right
  anim_out   exit      none fade down pop zoom slide_left slide_right
  loop       while on screen  none pulse float shake wiggle
  text_anim  per part  none words typewriter karaoke highlight_pop
             (captions/titles: per word, timed to the spoken words when the
             layer has "words": [[start, end], ...]; code: per line)

Only frames that differ are written; an unchanged stretch becomes one image
with a longer duration (ffmpeg concat list), so a 10 s card costs a few dozen
PNGs, not 300.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

# ---- easing ---------------------------------------------------------------


def cubic_out(p: float) -> float:
    return 1 - (1 - p) ** 3


def back_out(p: float, s: float = 1.70158) -> float:
    """Overshoots past 1, then settles: the 'pop' feel."""
    q = p - 1
    return 1 + (s + 1) * q ** 3 + s * q ** 2


def bounce_out(p: float) -> float:
    n, d = 7.5625, 2.75
    if p < 1 / d:
        return n * p * p
    if p < 2 / d:
        p -= 1.5 / d
        return n * p * p + 0.75
    if p < 2.5 / d:
        p -= 2.25 / d
        return n * p * p + 0.9375
    p -= 2.625 / d
    return n * p * p + 0.984375


def _st(a=1.0, s=1.0, dx=0.0, dy=0.0, r=0.0) -> dict:
    return {"a": a, "s": s, "dx": dx, "dy": dy, "r": r}


IDENT = _st()

# ---- presets: (duration s, fn(progress 0..1, canvas width) -> state) ---------

IN = {
    "none": (0.0, lambda p, W: _st()),
    "fade": (0.18, lambda p, W: _st(a=p)),
    "up": (0.22, lambda p, W: _st(a=min(1, p * 1.6), dy=(1 - cubic_out(p)) * 40)),
    "pop": (0.28, lambda p, W: _st(a=min(1, p * 3), s=0.55 + 0.45 * back_out(p))),
    "zoom": (0.30, lambda p, W: _st(a=p, s=1 + 0.35 * (1 - cubic_out(p)))),
    "drop": (0.50, lambda p, W: _st(a=min(1, p * 4), dy=-(1 - bounce_out(p)) * 160)),
    "spin": (0.35, lambda p, W: _st(a=min(1, p * 3), s=0.7 + 0.3 * back_out(p), r=(1 - back_out(p)) * 14)),
    "slide_left": (0.30, lambda p, W: _st(a=min(1, p * 2), dx=(1 - cubic_out(p)) * W * 0.6)),
    "slide_right": (0.30, lambda p, W: _st(a=min(1, p * 2), dx=-(1 - cubic_out(p)) * W * 0.6)),
}
OUT = {
    "none": (0.0, lambda q, W: _st()),
    "fade": (0.15, lambda q, W: _st(a=1 - q)),
    "down": (0.18, lambda q, W: _st(a=1 - q, dy=q * 30)),
    "pop": (0.16, lambda q, W: _st(a=1 - q, s=1 - 0.25 * q)),
    "zoom": (0.18, lambda q, W: _st(a=1 - q, s=1 + 0.25 * q)),
    "slide_left": (0.22, lambda q, W: _st(a=1 - q * 0.5, dx=-(q ** 2) * W * 0.6)),
    "slide_right": (0.22, lambda q, W: _st(a=1 - q * 0.5, dx=(q ** 2) * W * 0.6)),
}
LOOP = {
    "none": lambda t: _st(),
    "pulse": lambda t: _st(s=1 + 0.025 * math.sin(2 * math.pi * t / 1.2)),
    "float": lambda t: _st(dy=6 * math.sin(2 * math.pi * t / 2.0)),
    "shake": lambda t: _st(dx=4 * math.sin(t * 47), dy=3 * math.sin(t * 53 + 1)),
    "wiggle": lambda t: _st(r=2 * math.sin(2 * math.pi * t / 0.9)),
}
TEXT = ("none", "words", "typewriter", "karaoke", "highlight_pop")
WORD_IN_S = 0.22      # one word popping in
HL_POP_S = 0.34       # the stressed word's bigger pop
KARAOKE_BUMP = 0.08   # active word grows this much


@dataclass
class Part:
    sprite: Image.Image
    pos: tuple[int, int]            # top-left on the canvas at rest
    delay: float = 0.0              # seconds after the layer starts (text_anim)
    end: float | None = None        # karaoke: when this word stops being active
    alt: Image.Image | None = None  # same part in the highlight colour
    highlight: bool = False
    kind: str = "block"             # block | word | line | base

    @property
    def center(self) -> tuple[float, float]:
        return self.pos[0] + self.sprite.width / 2, self.pos[1] + self.sprite.height / 2


@dataclass
class Spec:
    anim_in: str = "none"
    anim_out: str = "fade"
    loop: str = "none"
    text: str = "none"
    has_out: bool = True            # False when the layer runs to the end of the video
    extra: dict = field(default_factory=dict)

    @property
    def in_dur(self) -> float:
        return IN[self.anim_in][0]

    @property
    def is_static(self) -> bool:
        return (self.anim_in == "none" and self.loop == "none" and self.text == "none"
                and (self.anim_out == "none" or not self.has_out))


def _combine(x: dict, y: dict) -> dict:
    return {"a": x["a"] * y["a"], "s": x["s"] * y["s"], "dx": x["dx"] + y["dx"],
            "dy": x["dy"] + y["dy"], "r": x["r"] + y["r"]}


def layer_state(spec: Spec, t: float, dur: float, W: int) -> dict:
    st = dict(IDENT)
    din, fin = IN[spec.anim_in]
    if din > 0 and t < din:
        st = _combine(st, fin(max(t, 0) / din, W))
    dout, fout = OUT[spec.anim_out]
    if spec.has_out and dout > 0 and t > dur - dout:
        st = _combine(st, fout(min(1.0, (t - (dur - dout)) / dout), W))
    if t >= din:
        st = _combine(st, LOOP[spec.loop](t - din))
    return st


def part_state(spec: Spec, part: Part, t: float) -> tuple[dict, bool]:
    """Per-part state and whether to draw the highlight-colour version."""
    mode = spec.text
    if part.kind in ("block", "base") or mode == "none":
        return dict(IDENT), False
    dt = t - part.delay
    if mode == "typewriter":
        if dt < 0:
            return _st(a=0), False
        if part.kind == "line":   # code lines slide in a little, like being typed
            p = min(1.0, dt / 0.15)
            return _st(a=min(1, p * 2), dx=(1 - cubic_out(p)) * -14), False
        return dict(IDENT), False
    if mode == "words":
        if dt < 0:
            return _st(a=0), False
        p = min(1.0, dt / WORD_IN_S)
        return _st(a=min(1, p * 3), s=0.6 + 0.4 * back_out(p), dy=(1 - cubic_out(p)) * 10), False
    if mode == "karaoke":
        end = part.end if part.end is not None else part.delay + 0.3
        if part.delay <= t < end:
            p = min(1.0, dt / 0.12)
            return _st(s=1 + KARAOKE_BUMP * back_out(p)), True
        return dict(IDENT), False
    if mode == "highlight_pop":
        if not part.highlight:
            return dict(IDENT), False
        if dt < 0:
            return _st(a=0), False
        p = min(1.0, dt / HL_POP_S)
        return _st(a=min(1, p * 4), s=0.4 + 0.6 * back_out(p, 3.0), r=(1 - cubic_out(p)) * -6), False
    return dict(IDENT), False


# ---- word timing ------------------------------------------------------------


def assign_word_times(parts: list[Part], layer: dict, spec: Spec, dur: float) -> None:
    """Spoken word times (layer["words"], timeline seconds) or an even spread."""
    lines = [p for p in parts if p.kind == "line"]
    if lines:  # code: one line after another while the card is up
        step = min(0.30, dur * 0.55 / len(lines))
        for k, p in enumerate(lines):
            p.delay = spec.in_dur + k * step
    words = [p for p in parts if p.kind == "word"]
    if not words:
        return
    a = float(layer["from"])
    times = layer.get("words")
    if times and len(times) == len(words):
        for p, (s, e) in zip(words, times):
            p.delay, p.end = max(0.0, float(s) - a), max(0.0, float(e) - a)
        return
    n = len(words)
    if spec.text == "karaoke":
        step = dur * 0.95 / n
    else:  # reveal finishes early so the whole phrase can be read
        step = min(0.14, dur * 0.6 / n)
    start = spec.in_dur * 0.6 if spec.text in ("words", "typewriter") else 0.0
    for k, p in enumerate(words):
        p.delay, p.end = start + k * step, start + (k + 1) * step
    if spec.text == "highlight_pop":
        for p in words:
            p.delay = max(spec.in_dur * 0.8, 0.2)


# ---- rendering --------------------------------------------------------------


def _paste(canvas: Image.Image, img: Image.Image, x: int, y: int) -> None:
    """alpha_composite that tolerates parts hanging over the edges."""
    W, H = canvas.size
    x0, y0 = max(x, 0), max(y, 0)
    x1, y1 = min(x + img.width, W), min(y + img.height, H)
    if x1 <= x0 or y1 <= y0:
        return
    canvas.alpha_composite(img.crop((x0 - x, y0 - y, x1 - x, y1 - y)), (x0, y0))


def _with_alpha(img: Image.Image, a: float) -> Image.Image:
    if a >= 0.999:
        return img
    out = img.copy()
    out.putalpha(img.getchannel("A").point(lambda v: int(v * a)))
    return out


def band_for(parts: list[Part], spec: Spec, H: int) -> tuple[int, int]:
    """Vertical strip of the canvas the layer can reach while animating."""
    y0 = min(p.pos[1] for p in parts)
    y1 = max(p.pos[1] + p.sprite.height for p in parts)
    h = y1 - y0
    margin = int(max(60, 0.30 * h))
    if spec.anim_in == "drop":
        margin += 170
    if spec.anim_in in ("pop", "spin") or spec.text in ("highlight_pop", "words"):
        margin += int(0.25 * h)
    return max(0, y0 - margin), min(H, y1 + margin)


def frame_key(spec: Spec, parts: list[Part], t: float, dur: float, W: int):
    L = layer_state(spec, t, dur, W)
    out = []
    xs = [p.center[0] for p in parts]
    ys = [p.center[1] for p in parts]
    bc = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
    rad = math.radians(-L["r"])
    for p in parts:
        P, alt = part_state(spec, p, t)
        a = L["a"] * P["a"]
        if a <= 0.004:
            out.append(None)
            continue
        cx, cy = p.center
        vx, vy = (cx - bc[0]) * L["s"], (cy - bc[1]) * L["s"]
        vx, vy = vx * math.cos(rad) - vy * math.sin(rad), vx * math.sin(rad) + vy * math.cos(rad)
        out.append((round(a, 3), round(L["s"] * P["s"], 4),
                    round(bc[0] + vx + L["dx"] + P["dx"], 1), round(bc[1] + vy + L["dy"] + P["dy"], 1),
                    round(L["r"] + P["r"], 2), alt))
    return tuple(out)


def draw_frame(parts: list[Part], key, size: tuple[int, int], top: int) -> Image.Image:
    canvas = Image.new("RGBA", size, (0, 0, 0, 0))
    for p, k in zip(parts, key):
        if k is None:
            continue
        a, s, cx, cy, r, alt = k
        img = p.alt if alt and p.alt is not None else p.sprite
        if abs(s - 1) > 1e-3:
            img = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.BICUBIC)
        if abs(r) > 0.01:
            img = img.rotate(r, Image.BICUBIC, expand=True)
        img = _with_alpha(img, a)
        _paste(canvas, img, round(cx - img.width / 2), round(cy - img.height / 2) - top)
    return canvas


def render_sequence(parts: list[Part], spec: Spec, dur: float, fps: int, W: int, H: int,
                    out_dir: Path) -> tuple[Path, int]:
    """Writes the unique frames plus concat.txt; returns (concat list, band top y)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for f in out_dir.glob("*.png"):
        f.unlink()
    top, bottom = band_for(parts, spec, H)
    size = (W, max(2, bottom - top))
    n = max(1, round(dur * fps))
    runs: list[list] = []   # [file, frames]
    prev = None
    for k in range(n):
        key = frame_key(spec, parts, k / fps, dur, W)
        if key == prev:
            runs[-1][1] += 1
            continue
        f = out_dir / f"{len(runs):05d}.png"
        draw_frame(parts, key, size, top).save(f, compress_level=1)
        runs.append([f, 1])
        prev = key
    lines = []
    for f, frames in runs:
        lines.append(f"file '{f.resolve().as_posix()}'\nduration {frames / fps:.6f}\n")
    lines.append(f"file '{runs[-1][0].resolve().as_posix()}'\n")  # concat demuxer needs the last twice
    lst = out_dir / "concat.txt"
    lst.write_text("".join(lines), encoding="utf-8")
    return lst, top


def cache_key(layer: dict, spec: Spec, style: dict, fps: int, extra: str = "") -> str:
    clean = {k: v for k, v in layer.items() if not k.startswith("_")}
    blob = json.dumps([clean, spec.__dict__, {k: style.get(k) for k in
                       ("canvas", "caption", "title", "pill", "meme", "code", "fonts")}, fps, extra],
                      sort_keys=True, default=str)
    return hashlib.sha1(blob.encode()).hexdigest()[:12]
