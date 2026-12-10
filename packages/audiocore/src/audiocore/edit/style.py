"""House style: machine-readable constants (style.json) next to the rules the
agent reads (STYLE_DNA.md). Missing keys fall back to DEFAULTS."""

from __future__ import annotations

import copy
import json
import os
import sys
from pathlib import Path

DEFAULTS: dict = {
    "canvas": {"width": 1080, "height": 1920, "fps": 30},
    # language of the on-screen text ("tr", "en"); decides upper-casing of i/ı. None = guess
    "lang": None,
    "audio": {
        "target_lufs": -14.0,   # final mix (common Reels/TikTok target)
        "true_peak": -1.0,
        "clip_lufs": -17.0,     # each clip is levelled to this before mixing
        "max_gain_db": 20.0,
    },
    "fonts": {
        "caption": ["Nunito-Black.ttf", "Nunito-ExtraBold.ttf", "seguibl.ttf", "ariblk.ttf",
                    "Arial Black.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf"],
        # display font for big hook titles; free OFL fonts first if the user added them
        "title": ["Anton-Regular.ttf", "BebasNeue-Regular.ttf", "Montserrat-Black.ttf",
                  "impact.ttf", "Impact.ttf", "seguibl.ttf", "ariblk.ttf", "DejaVuSans-Bold.ttf"],
        "code": ["JetBrainsMono-Regular.ttf", "CascadiaMono.ttf", "consola.ttf",
                 "Menlo.ttc", "DejaVuSansMono.ttf"],
    },
    "caption": {"size": 76, "color": "#FFFFFF", "highlight": "#FFD400",
                "stroke": 7, "stroke_color": "#000000",
                "shadow": "#000000", "shadow_blur": 10, "shadow_alpha": 170,
                "y": 0.66, "max_lines": 2, "margin_x": 90, "line_spacing": 1.12},
    # big hook text (first seconds, section titles)
    "title": {"size": 124, "y": 0.30, "max_lines": 3, "stroke": 10, "upper": True,
              "line_spacing": 1.0, "shadow_blur": 14},
    "pill": {"size": 64, "color": "#FFFFFF", "bg": "#000000", "bg_alpha": 150,
             "pad_x": 36, "pad_y": 20, "radius": 34, "y": 0.66},
    "meme": {"width": 0.74, "y": 0.10, "border": 14, "radius": 28,
             "shadow_blur": 24, "label_size": 64, "default_dur": 1.3},
    "code": {"width": 0.90, "y": 0.20, "size": 34, "pad": 40, "radius": 26,
             "bg": "#1E1E2E", "fg": "#CDD6F4", "title": "#9399B2",
             "keyword": "#CBA6F7", "string": "#A6E3A1", "comment": "#7F849C",
             "number": "#FAB387", "type": "#89B4FA"},
    # Animation presets live in anim.py; these are the defaults per layer type.
    # in: entrance, out: exit, loop: while on screen, text: per word / per code line.
    "anim": {"defaults": {
        "caption": {"in": "pop", "out": "fade", "loop": "none", "text": "highlight_pop"},
        "title": {"in": "pop", "out": "pop", "loop": "pulse", "text": "words"},
        "pill": {"in": "pop", "out": "fade", "loop": "none", "text": "none"},
        "meme": {"in": "pop", "out": "pop", "loop": "none", "text": "none"},
        "card": {"in": "pop", "out": "fade", "loop": "none", "text": "none"},
        "code": {"in": "up", "out": "fade", "loop": "none", "text": "typewriter"},
        "image": {"in": "fade", "out": "fade", "loop": "none", "text": "none"},
    }},
    # voice-sense emphasis -> quick zoom + sound (punches in plan.json)
    "punch": {"zoom": 1.12, "dur": 0.5, "sfx": "swish", "sfx_gain_db": -10},
    # first seconds: text already on frame 1, slow push-in on the first shot, impact sound
    "hook": {"enabled": True, "zoom": 1.08, "dur": 1.5, "sfx": "impact", "sfx_gain_db": -8},
    # thin bar along the top edge that fills up over the video
    "progress": {"enabled": True, "height": 10, "y": 0, "color": "#FFD400", "alpha": 0.95,
                 "track": "#000000", "track_alpha": 0.35},
    # music under the edit: ducks while anything else sounds, dips briefly at punches and cuts
    "music_mix": {"duck": True, "threshold": 0.03, "ratio": 3, "attack_ms": 15, "release_ms": 350,
                  "dip_db": -5, "dips": True},
    "safe": {"bottom": 0.18, "top": 0.06, "right_px": 140},
    "tempo": {"clip_min": 3.0, "clip_max": 8.0, "total_min": 35.0, "total_max": 50.0},
}


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load_style(style_dir: str | Path | None) -> dict:
    """DEFAULTS overridden by <style_dir>/style.json; records where it came from."""
    style = copy.deepcopy(DEFAULTS)
    if style_dir:
        style_dir = Path(style_dir)
        f = style_dir / "style.json"
        if f.is_file():
            style = _merge(style, json.loads(f.read_text(encoding="utf-8")))
        style["_dir"] = str(style_dir)
    return style


def font_dirs(style: dict) -> list[Path]:
    dirs = []
    if style.get("_dir"):
        dirs.append(Path(style["_dir"]) / "fonts")
    home = Path(os.environ.get("AUDIOCORE_HOME", Path.home() / ".audiocore"))
    dirs.append(home / "fonts")
    if sys.platform == "win32":
        dirs += [Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts",
                 Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts"]
    elif sys.platform == "darwin":
        dirs += [Path.home() / "Library" / "Fonts", Path("/Library/Fonts"),
                 Path("/System/Library/Fonts"), Path("/System/Library/Fonts/Supplemental")]
    else:
        dirs += [Path.home() / ".fonts", Path("/usr/share/fonts"), Path("/usr/local/share/fonts")]
    return [d for d in dirs if d.is_dir()]


def find_font(style: dict, role: str) -> str | None:
    """First font file of the role's candidate list found on this machine."""
    dirs = font_dirs(style)
    for name in style["fonts"].get(role, []):
        p = Path(name)
        if p.is_absolute() and p.is_file():
            return str(p)
        for d in dirs:
            if (d / name).is_file():
                return str(d / name)
            hits = list(d.rglob(name)) if d.name in ("fonts", "share") else []
            if hits:
                return str(hits[0])
    return None
