"""The edit plan: one JSON file the agent writes and the renderer executes.

{
  "name": "bolum2",
  "style": "../style",                       # optional, folder with style.json
  "clips": [                                  # timeline order, hard cuts
    {"src": "raw/R_4.mp4", "start": 0.8, "dur": 6.0,
     "frame": {"mode": "fill", "x": 0.5},     # fill | pan | zoom  (see FRAME_MODES)
     "gain_db": null, "mute": false,          # null = auto level to style clip_lufs
     "sfx": [{"file": "sfx/boom.wav", "at": 3.3, "gain_db": -2}],      # clip time
     "patches": [{"image": "p/d1.png", "from": 0.2, "to": 3.0}]},     # clip time
  ],
  "layers": [                                 # timeline time (whole video)
    {"type": "caption", "text": "...", "highlight": ["word"], "from": 0.0, "to": 2.5, "anim": "up"},
    {"type": "pill", "text": "...", "from": .., "to": ..},
    {"type": "meme", "image": "memes/stonks.png", "label": "...", "from": .., "to": .., "anim": "pop"},
    {"type": "code", "code": "...", "title": "Axe.cs", "from": .., "to": ..},
    {"type": "image", "image": "x.png", "from": .., "to": .., "x": 0.5, "y": 0.5, "width": 0.8}
  ],
  "music": {"file": "music.mp3", "gain_db": -20, "start": 0}    # optional
}

Paths are relative to the plan file. Times are seconds.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

FRAME_ALIASES = {"native": "fill", "phone": "fill", "vcrop": "fill", "crop": "fill"}
FRAME_MODES = ("fill", "pan", "zoom")
LAYER_TYPES = ("caption", "title", "pill", "meme", "card", "code", "image")
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿\U0001F000-\U0001F2FF]")
EPS = 1e-3


IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}


class PlanError(ValueError):
    pass


class _StillInfo:
    """probe()-like info for a still image used as a clip (e.g. a ready code card)."""
    def __init__(self, path: Path):
        from PIL import Image
        with Image.open(path) as im:
            self.width, self.height = im.size
        self.duration, self.has_audio, self.fps = float("inf"), False, 0.0


def _image_info(path: Path) -> _StillInfo:
    return _StillInfo(path)


def load_plan(path: str | Path) -> dict:
    path = Path(path)
    try:
        plan = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PlanError(f"{path.name}: not valid JSON ({exc})") from exc
    plan["_base"] = str(path.parent.resolve())
    plan["_path"] = str(path.resolve())
    plan.setdefault("name", path.stem)
    return plan


def resolve(plan: dict, rel: str) -> Path:
    p = Path(rel)
    return p if p.is_absolute() else Path(plan["_base"]) / p


def sound(plan: dict, name: str) -> Path:
    """A sound file of the plan, or a built-in synthesised one by name ("pop", "whoosh"...)."""
    from .punch import BUILTIN_SFX, builtin_sfx
    p = resolve(plan, name)
    if not p.is_file() and name in BUILTIN_SFX:
        import os
        home = Path(os.environ.get("AUDIOCORE_HOME") or Path.home() / ".audiocore")
        return builtin_sfx(name, home / "sfx")
    return p


def check(plan: dict, style: dict, probe=None) -> tuple[list[str], list[str]]:
    """Validate the plan and fill in derived fields (clip t0, frame mode).

    Returns (errors, warnings). Errors stop the render; warnings are style
    rules the agent should weigh (and may break on purpose).
    `probe(path) -> VideoInfo` is injectable for tests.
    """
    if probe is None:
        from audiocore.video import probe
    errors: list[str] = []
    warns: list[str] = []
    if plan.get("lang"):           # the plan's language wins over the style's
        style["lang"] = plan["lang"]
    tempo = style["tempo"]

    clips = plan.get("clips") or []
    if not clips:
        errors.append("plan has no clips")
    infos: dict[str, object] = {}
    t = 0.0
    for i, c in enumerate(clips, 1):
        tag = f"clip {i}"
        src = resolve(plan, c.get("src", ""))
        if not c.get("src") or not src.is_file():
            errors.append(f"{tag}: source not found: {c.get('src')}")
            continue
        c["_image"] = src.suffix.lower() in IMAGE_EXT
        if str(src) not in infos:
            infos[str(src)] = _image_info(src) if c["_image"] else probe(src)
        info = infos[str(src)]
        if c["_image"] and c.get("dur") is None and "end" not in c:
            errors.append(f"{tag}: a still image needs \"dur\"")
            continue
        c["_src"], c["_has_audio"] = str(src), bool(info.has_audio)
        c["_w"], c["_h"] = info.width, info.height
        start = float(c.get("start", 0.0))
        dur = c.get("dur")
        if dur is None and "end" in c:
            dur = float(c["end"]) - start
        if dur is None:
            dur = info.duration - start
        dur = float(dur)
        if start < 0 or dur <= 0:
            errors.append(f"{tag}: start {start} / dur {dur} invalid")
            continue
        if start + dur > info.duration + 0.05:
            errors.append(f"{tag}: {src.name} is {info.duration:.2f} s, plan needs up to {start + dur:.2f} s")
        c["start"], c["dur"], c["_t0"] = start, dur, t
        t += dur

        fr = dict(c.get("frame") or {})
        mode = FRAME_ALIASES.get(fr.get("mode", "fill"), fr.get("mode", "fill"))
        if mode not in FRAME_MODES:
            errors.append(f"{tag}: frame mode '{mode}' unknown (use {', '.join(FRAME_MODES)}; "
                          "blurred-background cards are not supported on purpose)")
        fr["mode"] = mode
        c["frame"] = fr

        for s in c.get("sfx") or []:
            if not sound(plan, s.get("file", "")).is_file():
                errors.append(f"{tag}: sound effect not found: {s.get('file')}")
            if not 0 <= float(s.get("at", 0)) < dur:
                warns.append(f"{tag}: sfx at {s.get('at')} s is outside the clip (0-{dur:.2f})")
        for p in c.get("patches") or []:
            if not resolve(plan, p.get("image", "")).is_file():
                errors.append(f"{tag}: patch image not found: {p.get('image')}")
            if not 0 <= float(p.get("from", 0)) < float(p.get("to", dur)) <= dur + EPS:
                errors.append(f"{tag}: patch {p.get('from')}-{p.get('to')} s is outside the clip")

        if dur < tempo["clip_min"] - EPS or dur > tempo["clip_max"] + EPS:
            warns.append(f"{tag}: {dur:.1f} s (style: {tempo['clip_min']:g}-{tempo['clip_max']:g} s per shot)")
    plan["_total"] = t

    if clips and not (tempo["total_min"] - EPS <= t <= tempo["total_max"] + EPS):
        warns.append(f"total {t:.1f} s (style: {tempo['total_min']:g}-{tempo['total_max']:g} s)")

    def _opt(key: str):  # plan value: false = off, {...} = overrides, missing = style default
        v = plan.get(key, None)
        base = dict(style[key])
        if v is False or (v is None and not base.get("enabled", True)):
            return None
        if isinstance(v, dict):
            base.update(v)
        return base
    plan["_hook"] = _opt("hook")
    plan["_progress"] = _opt("progress")

    for j, L in enumerate(plan.get("layers") or [], 1):
        tag = f"layer {j} ({L.get('type')})"
        explicit = {k for k in ("anim", "text_anim") if k in L}
        if L.get("type") not in LAYER_TYPES:
            errors.append(f"{tag}: unknown type (use {', '.join(LAYER_TYPES)})")
            continue
        if L["type"] == "meme" and "to" not in L and "from" in L:
            L["to"] = float(L["from"]) + style["meme"]["default_dur"]
        a, b = float(L.get("from", 0)), float(L.get("to", t))
        L["from"], L["to"] = a, b
        if not (0 <= a < b):
            errors.append(f"{tag}: from {a} / to {b} invalid")
        elif b > t + EPS:
            warns.append(f"{tag}: ends at {b:.2f} s, video is {t:.2f} s (cut short)")
        if L["type"] in ("meme", "card", "image") and not resolve(plan, L.get("image", "")).is_file():
            errors.append(f"{tag}: image not found: {L.get('image')}")
        if L["type"] in ("caption", "title", "pill") and not str(L.get("text", "")).strip():
            errors.append(f"{tag}: empty text")
        if L["type"] == "code" and not str(L.get("code", "")).strip():
            errors.append(f"{tag}: empty code")
        from .anim import IN, LOOP, OUT, TEXT
        d = style["anim"]["defaults"].get(L["type"], {})
        chans = {"anim": (L.get("anim", d.get("in", "none")), IN),
                 "anim_out": (L.get("anim_out", d.get("out", "fade")), OUT),
                 "loop": (L.get("loop", d.get("loop", "none")), LOOP),
                 "text_anim": (L.get("text_anim", d.get("text", "none")), TEXT)}
        for key, (val, allowed) in chans.items():
            if val not in allowed:
                errors.append(f"{tag}: {key} '{val}' unknown (use {', '.join(allowed)})")
            L[key] = val
        if plan["_hook"] and a < 0.05:  # the hook text must already be there on frame 1
            if "anim" not in explicit:
                L["anim"] = "none"
            if "text_anim" not in explicit and L["text_anim"] in ("words", "typewriter", "highlight_pop"):
                L["text_anim"] = "none"
            if L["anim"] not in ("none",) or L["text_anim"] in ("words", "typewriter", "highlight_pop"):
                warns.append(f"{tag}: starts at 0 with an entrance animation: the first frame "
                             "(often the thumbnail) will not show it")
        if L["text_anim"] != "none" and L["type"] not in ("caption", "title", "code"):
            warns.append(f"{tag}: text_anim only works on caption, title and code")
        if L.get("words") and len(L["words"]) != len(str(L.get("text", "")).split()):
            warns.append(f"{tag}: {len(L['words'])} word times for "
                         f"{len(str(L.get('text', '')).split())} words (timing spread evenly instead)")
        if EMOJI.search(str(L.get("text", "")) + str(L.get("label", ""))):
            warns.append(f"{tag}: contains emoji (style: no emoji)")

    ps = style["punch"]
    for k, pu in enumerate(plan.get("punches") or [], 1):
        tag = f"punch {k}"
        for key in ("zoom", "dur", "sfx", "sfx_gain_db"):
            pu.setdefault(key, ps[key])
        if not 0 <= float(pu.get("at", -1)) < t:
            errors.append(f"{tag}: at {pu.get('at')} s is outside the video (0-{t:.2f})")
        if not 1.0 <= float(pu["zoom"]) <= 1.6:
            errors.append(f"{tag}: zoom {pu['zoom']} (use 1.0-1.6; 1.08-1.15 reads as a punch)")
        if not 0.15 <= float(pu["dur"]) <= 2.0:
            errors.append(f"{tag}: dur {pu['dur']} s (use 0.15-2)")
        if pu["sfx"] and not sound(plan, pu["sfx"]).is_file():
            errors.append(f"{tag}: sound effect not found: {pu['sfx']}")
    pts = sorted(float(p.get("at", 0)) for p in plan.get("punches") or [])
    if any(b - a < 2.0 for a, b in zip(pts, pts[1:])):
        warns.append("punches closer than 2 s apart: they stop feeling like emphasis")

    if plan["_hook"] and plan["_hook"].get("sfx") and not sound(plan, plan["_hook"]["sfx"]).is_file():
        errors.append(f"hook: sound effect not found: {plan['_hook']['sfx']}")

    music = plan.get("music")
    if music and not resolve(plan, music.get("file", "")).is_file():
        errors.append(f"music not found: {music.get('file')}")
    if clips and not any(c.get("_has_audio") for c in clips) and not music and not any(
            c.get("sfx") for c in clips):
        warns.append("the video has no sound at all (style: no silent videos)")
    return errors, warns


def timeline_text(plan: dict) -> str:
    """Compact human/agent-readable view of the plan."""
    lines = [f"plan: {plan.get('name')} · {plan.get('_total', 0):.1f} s · "
             f"{len(plan.get('clips') or [])} klip · {len(plan.get('layers') or [])} katman"]
    for i, c in enumerate(plan.get("clips") or [], 1):
        if "_t0" not in c:
            continue
        fr = c["frame"]
        extra = " ".join(f"{k}={v}" for k, v in fr.items() if k != "mode")
        lines.append(f"  {c['_t0']:6.2f}-{c['_t0'] + c['dur']:6.2f}  klip {i}: {Path(c['src']).name} "
                     f"@{c['start']:.2f}  {fr['mode']} {extra}".rstrip())
    for L in sorted(plan.get("layers") or [], key=lambda x: x.get("from", 0)):
        what = L.get("text") or L.get("label") or L.get("title") or L.get("image") or ""
        lines.append(f"  {L.get('from', 0):6.2f}-{L.get('to', 0):6.2f}  {L.get('type')}: "
                     f"{str(what).splitlines()[0][:50] if what else ''}")
    return "\n".join(lines)
