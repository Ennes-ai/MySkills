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
    "audio": {
        "target_lufs": -14.0,   # final mix (common Reels/TikTok target)
        "true_peak": -1.0,
        "clip_lufs": -17.0,     # each clip is levelled to this before mixing
        "max_gain_db": 20.0,
    },
    "fonts": {
        "caption": ["Nunito-Black.ttf", "Nunito-ExtraBold.ttf", "seguibl.ttf", "ariblk.ttf",
                    "Arial Black.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf"],
        "code": ["JetBrainsMono-Regular.ttf", "CascadiaMono.ttf", "consola.ttf",
                 "Menlo.ttc", "DejaVuSansMono.ttf"],
    },
    "caption": {"size": 76, "color": "#FFFFFF", "highlight": "#FFD400",
                "shadow": "#000000", "shadow_blur": 10, "shadow_alpha": 210,
                "y": 0.66, "max_lines": 2, "margin_x": 90, "line_spacing": 1.12},
    "pill": {"size": 64, "color": "#FFFFFF", "bg": "#000000", "bg_alpha": 150,
             "pad_x": 36, "pad_y": 20, "radius": 34, "y": 0.66},
    "meme": {"width": 0.74, "y": 0.10, "border": 14, "radius": 28,
             "shadow_blur": 24, "label_size": 64, "default_dur": 1.3},
    "code": {"width": 0.90, "y": 0.20, "size": 34, "pad": 40, "radius": 26,
             "bg": "#1E1E2E", "fg": "#CDD6F4", "title": "#9399B2",
             "keyword": "#CBA6F7", "string": "#A6E3A1", "comment": "#7F849C",
             "number": "#FAB387", "type": "#89B4FA"},
    "anim": {"in": {"none": [0.0, 0], "up": [0.18, 14], "pop": [0.12, 34]},
             "out": 0.12},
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
