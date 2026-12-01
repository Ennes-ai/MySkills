"""Look at a video without playing it: frame grids with timecodes.

frame_grid: N frames per second, tiled into sheets the agent opens with Read.
Safe-zone lines (bottom band, right-side buttons) are drawn on each thumb
so text the app UI would cover is visible at a glance.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def _frames(video: str | Path, fps: float, w: int, h: int, start: float = 0.0, dur: float | None = None):
    cmd = ["ffmpeg", "-nostdin", "-v", "error"]
    if start:
        cmd += ["-ss", f"{start:.3f}"]
    if dur:
        cmd += ["-t", f"{dur:.3f}"]
    cmd += ["-i", str(video), "-vf", f"fps={fps},scale={w}:{h}:force_original_aspect_ratio=decrease,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    n = len(raw) // (w * h * 3)
    return np.frombuffer(raw[: n * w * h * 3], dtype=np.uint8).reshape(n, h, w, 3)


def frame_grid(video: str | Path, out_prefix: str | Path, fps: float = 2.0, cols: int = 8,
               rows: int = 6, thumb_w: int = 180, aspect: float = 16 / 9, start: float = 0.0,
               dur: float | None = None, safe: dict | None = None) -> list[Path]:
    """Sheets of thumbnails labelled with their time. Returns the PNG paths."""
    thumb_h = int(round(thumb_w * aspect / 2) * 2)
    frames = _frames(video, fps, thumb_w, thumb_h, start, dur)
    label_h = 22
    font = ImageFont.load_default(16)
    per = cols * rows
    out_prefix = Path(out_prefix)
    paths = []
    for s in range(0, max(len(frames), 1), per):
        chunk = frames[s:s + per]
        if not len(chunk):
            break
        r = -(-len(chunk) // cols)
        sheet = Image.new("RGB", (cols * (thumb_w + 4) + 4, r * (thumb_h + label_h + 4) + 4), (24, 24, 24))
        d = ImageDraw.Draw(sheet)
        for k, fr in enumerate(chunk):
            x = 4 + (k % cols) * (thumb_w + 4)
            y = 4 + (k // cols) * (thumb_h + label_h + 4)
            sheet.paste(Image.fromarray(fr), (x, y))
            if safe:
                yb = y + int(thumb_h * (1 - safe["bottom"]))
                d.line((x, yb, x + thumb_w, yb), fill=(255, 60, 60), width=1)
                xr = x + thumb_w - int(thumb_w * safe["right_px"] / 1080)
                d.line((xr, y + int(thumb_h * 0.45), xr, yb), fill=(255, 60, 60), width=1)
            t = start + (s + k) / fps
            d.text((x + 2, y + thumb_h + 2), f"{int(t // 60)}:{t % 60:05.2f}", font=font, fill=(235, 235, 235))
        p = out_prefix.parent / f"{out_prefix.name}_{s // per + 1}.png"
        sheet.save(p)
        paths.append(p)
    return paths


def still(video: str | Path, t: float, out: str | Path) -> Path:
    """One full-resolution frame, for checking text size and edges up close."""
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", str(video),
                    "-frames:v", "1", str(out)], check=True, capture_output=True)
    return Path(out)


def check_output(video: str | Path, style: dict, out_dir: str | Path) -> str:
    """QA report for a rendered video: format, loudness, frame sheets."""
    from audiocore.video import loudness, probe
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    info = probe(video)
    cv, au = style["canvas"], style["audio"]
    lines = [f"kontrol: {Path(video).name} · {info.duration:.2f} s · {info.width}x{info.height} · {info.fps:.0f} fps"]
    if (info.width, info.height) != (cv["width"], cv["height"]):
        lines.append(f"  ✗ çözünürlük {cv['width']}x{cv['height']} olmalı")
    try:
        ld = loudness(video)
        ok = abs(ld["lufs"] - au["target_lufs"]) <= 0.5
        tp_ok = ld["true_peak_dbtp"] <= au["true_peak"] + 0.3
        lines.append(f"  ses: {ld['lufs']:.1f} LUFS ({'✓' if ok else '✗'} hedef {au['target_lufs']:g}±0.5) · "
                     f"true peak {ld['true_peak_dbtp']:.1f} dBTP ({'✓' if tp_ok else '✗'} ≤ {au['true_peak']:g})")
    except (RuntimeError, ValueError, KeyError):
        lines.append("  ses: ölçülemedi (sessiz video?)")
    sheets = frame_grid(video, out_dir / "qa", fps=2, aspect=cv["height"] / cv["width"], safe=style["safe"])
    lines.append("  QA ızgarası (saniyede 2 kare, kırmızı çizgi = güvenli bölge sınırı):")
    lines += [f"    {p}" for p in sheets]
    return "\n".join(lines)
