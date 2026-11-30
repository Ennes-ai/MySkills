"""Video helpers built on FFmpeg: probe, cut detection, frames, loudness."""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class VideoInfo:
    duration: float
    width: int
    height: int
    fps: float
    has_audio: bool


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed: {proc.stderr.strip()[-500:]}")
    return proc


def probe(path: str | Path) -> VideoInfo:
    out = _run(["ffprobe", "-v", "error", "-show_entries",
                "format=duration:stream=codec_type,width,height,r_frame_rate",
                "-of", "json", str(path)]).stdout
    data = json.loads(out)
    video = next((s for s in data["streams"] if s["codec_type"] == "video"), {})
    num, _, den = video.get("r_frame_rate", "0/1").partition("/")
    return VideoInfo(
        duration=float(data["format"]["duration"]),
        width=int(video.get("width", 0)), height=int(video.get("height", 0)),
        fps=float(num) / float(den or 1),
        has_audio=any(s["codec_type"] == "audio" for s in data["streams"]),
    )


def scene_scores(path: str | Path) -> tuple[list[float], list[float]]:
    """FFmpeg scene-change score (0-1) for every frame. Returns (times, scores)."""
    proc = _run(["ffmpeg", "-nostdin", "-v", "info", "-i", str(path), "-an",
                 "-vf", "scale=160:-2,select='gte(scene,0)',metadata=print:key=lavfi.scene_score",
                 "-f", "null", "-"])
    pairs = re.findall(r"pts_time:([\d.]+)\s*\n.*?lavfi\.scene_score=([\d.]+)", proc.stderr)
    return [float(t) for t, _ in pairs], [float(s) for _, s in pairs]


def detect_cuts(path: str | Path, min_score: float = 0.12, contrast: float = 4.0,
                window_s: float = 0.5, min_gap_s: float = 0.25) -> list[float]:
    """Hard cuts: a frame whose scene score is a sharp local peak.

    A fixed threshold fails both ways: cuts between similar-looking shots
    (same sky, same character) score only 0.15-0.4, while fast game-camera
    motion scores that high for many frames in a row. A cut is a *spike*, so a
    frame counts when its score is >= min_score, >= `contrast` x the median of
    the surrounding ±window_s, and the highest in its immediate neighbourhood.
    """
    times, scores = scene_scores(path)
    return pick_cuts(times, scores, min_score=min_score, contrast=contrast,
                     window_s=window_s, min_gap_s=min_gap_s)


def pick_cuts(times, scores, min_score: float = 0.12, contrast: float = 4.0,
              window_s: float = 0.5, min_gap_s: float = 0.25) -> list[float]:
    """Peak picking for detect_cuts, separate so it can be tested without FFmpeg."""
    import numpy as np

    if len(times) == 0:
        return []
    t = np.asarray(times, dtype=float)
    s = np.asarray(scores, dtype=float)
    fps = len(t) / max(t[-1] - t[0], 1e-6)
    w = max(2, int(round(window_s * fps)))
    cuts: list[float] = []
    for i in range(len(s)):
        if s[i] < min_score:
            continue
        lo, hi = max(0, i - w), min(len(s), i + w + 1)
        neighbours = np.concatenate([s[lo:i], s[i + 1:hi]])
        local = float(np.median(neighbours)) if neighbours.size else 0.0
        if s[i] < contrast * max(local, 0.01):
            continue
        if s[i] < s[max(0, i - 2):i + 3].max():  # not the peak of this burst
            continue
        if cuts and t[i] - cuts[-1] < min_gap_s:
            continue
        cuts.append(round(float(t[i]), 3))
    return cuts


def loudness(path: str | Path) -> dict:
    """Integrated loudness (LUFS), true peak (dBTP) and loudness range (LU),
    measured by FFmpeg's EBU R128 loudnorm filter (pyloudnorm has no true peak)."""
    proc = _run(["ffmpeg", "-nostdin", "-v", "info", "-i", str(path), "-vn",
                 "-af", "loudnorm=print_format=json", "-f", "null", "-"])
    block = proc.stderr[proc.stderr.rfind("{"):proc.stderr.rfind("}") + 1]
    data = json.loads(block)
    return {
        "lufs": float(data["input_i"]),
        "true_peak_dbtp": float(data["input_tp"]),
        "lra_lu": float(data["input_lra"]),
    }


def frame_at(path: str | Path, t: float, out: str | Path, width: int = 360) -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    _run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", f"{max(t, 0):.3f}", "-i", str(path),
          "-frames:v", "1", "-vf", f"scale={width}:-2", str(out)])
    return out


def contact_sheet(images: list[tuple[Path, str]], out: str | Path, cols: int = 4) -> Path:
    """Grid of frames with a caption under each, as one PNG an agent can view."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.image as mpimg
    import matplotlib.pyplot as plt
    import textwrap

    rows = max(1, -(-len(images) // cols))
    fig, axes = plt.subplots(rows, cols, figsize=(cols * 3.2, rows * 6.4))
    axes = [axes] if rows * cols == 1 else list(getattr(axes, "flat", axes))
    for ax in axes:
        ax.axis("off")
    for ax, (img, caption) in zip(axes, images):
        ax.imshow(mpimg.imread(str(img)))
        ax.set_title("\n".join(textwrap.wrap(caption, 34)[:4]), fontsize=8, loc="left")
    fig.tight_layout()
    out = Path(out)
    fig.savefig(out, dpi=90)
    plt.close(fig)
    return out
