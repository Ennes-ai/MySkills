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


# Standard delivery sizes for vertical video (and their landscape twins).
STANDARD_SIZES = {(1080, 1920), (720, 1280), (1440, 2560), (2160, 3840), (1080, 1350), (1080, 1080)}


def gray_frames(path: str | Path, duration: float, n: int = 24, width: int = 160):
    """n evenly spaced grayscale frames, downscaled, as an (n, h, w) uint8 array."""
    import numpy as np

    fps = n / max(duration, 0.1)
    proc = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-an",
         "-vf", f"fps={fps:.5f},scale={width}:-2,format=gray", "-f", "rawvideo", "-"],
        capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {proc.stderr.decode(errors='replace')[-500:]}")
    info = probe(path)
    h = int(round(info.height * width / info.width / 2) * 2) if info.width else 0
    data = np.frombuffer(proc.stdout, dtype=np.uint8)
    if not h or data.size < width * h:
        return np.zeros((0, 0, 0), np.uint8)
    return data[: data.size // (width * h) * width * h].reshape(-1, h, width)


FROZEN_STD = 0.8      # grey levels across the video; app UI is pixel-exact, footage never is.
FROZEN_FRAMED = 0.10  # Measured: CapCut phone screen recording 22 %, desktop screen recording
                      # 16 %; finished exports and raw gameplay 0-2 %.
BAR_BLACK = 10        # mean grey level of a letterbox bar


def content_layout(frames) -> dict:
    """How much of the frame never changes, from frames sampled across the video.

    A screen recording of an editor (CapCut on a phone, a desktop NLE) shows the
    video as a preview inside app UI. Parts of that UI move (the timeline
    scrolls), but large areas stay pixel-identical for the whole video, which
    real footage never does. Letterbox bars are frozen too, but black and
    full-width at the top/bottom (or full-height at the sides).
    Returns {"kind": "full" | "letterbox" | "framed" | "static",
    "frozen": share of frozen pixels, "bars": share in black edge bars}.
    """
    import numpy as np

    if frames.ndim != 3 or frames.shape[0] < 3:
        return {"kind": "static", "frozen": None, "bars": None}
    f = frames.astype(np.float32)
    frozen = f.std(axis=0) < FROZEN_STD
    if frozen.mean() > 0.97:
        return {"kind": "static", "frozen": 1.0, "bars": 0.0}
    bar = frozen & (f.mean(axis=0) < BAR_BLACK)

    def edge_run(full):  # how many leading entries are True
        return int(np.argmin(np.append(full, False)))

    rows, cols = bar.mean(axis=1) > 0.98, bar.mean(axis=0) > 0.98
    h, w = bar.shape
    bar_rows = edge_run(rows) + edge_run(rows[::-1])
    bar_cols = edge_run(cols) + edge_run(cols[::-1])
    bars = (bar_rows * w + bar_cols * h - bar_rows * bar_cols) / (h * w)
    share = float(frozen.mean())
    rest = share - bars
    kind = ("framed" if rest >= FROZEN_FRAMED else
            "letterbox" if bars >= 0.04 else "full")
    return {"kind": kind, "frozen": round(share, 2), "bars": round(float(bars), 2)}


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
