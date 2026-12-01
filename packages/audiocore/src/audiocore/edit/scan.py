"""Scan raw footage so the agent can plan an edit without watching it.

For each clip: duration, size, orientation, fps, audio, loudness, picture cuts,
a frame sheet (1 frame/s, fewer for long clips) and, when there is speech,
the transcript as timed phrases. Writes scan.md plus the sheets.
"""

from __future__ import annotations

from pathlib import Path

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}
MAX_THUMBS = 96


def collect(paths: list[str]) -> list[Path]:
    out: list[Path] = []
    for p in map(Path, paths):
        if p.is_dir():
            out += sorted(f for f in p.iterdir() if f.suffix.lower() in VIDEO_EXT)
        elif p.is_file():
            out.append(p)
    return out


def _phrases(words, gap: float = 0.6, max_len: float = 6.0) -> list[tuple[float, float, str]]:
    out, cur = [], []
    for w in words:
        if cur and (w.start - cur[-1].end > gap or w.end - cur[0].start > max_len):
            out.append((cur[0].start, cur[-1].end, " ".join(x.text.strip() for x in cur)))
            cur = []
        cur.append(w)
    if cur:
        out.append((cur[0].start, cur[-1].end, " ".join(x.text.strip() for x in cur)))
    return out


def scan(paths: list[str], out_dir: str | Path, transcribe: bool = True, language: str | None = None,
         vocab: list[str] | None = None, log=print) -> Path:
    from audiocore.video import detect_cuts, loudness, probe
    from .qa import frame_grid

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = collect(paths)
    if not files:
        raise ValueError("no video files found")
    md = [f"# tarama · {len(files)} klip", ""]
    for f in files:
        log(f"taranıyor: {f.name}")
        info = probe(f)
        orient = "dikey" if info.height > info.width else "yatay" if info.width > info.height else "kare"
        md.append(f"## {f.name}")
        md.append(f"- yol: `{f}`")
        md.append(f"- {info.duration:.2f} s · {info.width}x{info.height} ({orient}) · {info.fps:.2f} fps · "
                  f"ses: {'var' if info.has_audio else 'YOK'}")
        if info.has_audio:
            try:
                ld = loudness(f)
                if not ld["lufs"] > -70:            # -inf / nan: an empty audio track
                    raise ValueError("silent")
                md.append(f"- ses seviyesi: {ld['lufs']:.1f} LUFS · peak {ld['true_peak_dbtp']:.1f} dBTP")
            except (RuntimeError, ValueError, KeyError):
                md.append("- ses seviyesi: SESSİZ (ses izi var ama boş)")
        try:
            cuts = detect_cuts(f)
            if cuts:
                md.append(f"- görüntü kesimleri: {', '.join(f'{t:.2f}' for t in cuts[:40])}"
                          + (" …" if len(cuts) > 40 else ""))
        except RuntimeError:
            pass
        fps = min(1.0, MAX_THUMBS / max(info.duration, 1e-3))
        aspect = info.height / info.width if info.width else 16 / 9
        sheets = frame_grid(f, out_dir / f"{f.stem}_sheet", fps=fps, cols=8 if aspect > 1 else 6,
                            rows=6 if aspect > 1 else 8, thumb_w=150 if aspect > 1 else 220, aspect=aspect)
        md.append(f"- kare ızgarası ({fps:.2g} kare/s): " + ", ".join(f"`{p}`" for p in sheets))
        if transcribe and info.has_audio:
            from audiocore.io import load_audio
            from audiocore.transcribe import transcribe as asr
            try:
                y, sr = load_audio(f)
                words, lang, _ = asr(y, sr, language=language, vocab=vocab)
            except (RuntimeError, ValueError) as exc:
                words, lang = [], f"hata: {exc}"
            if words:
                md.append(f"- konuşma ({lang}):")
                md += [f"    - {a:6.2f}-{b:6.2f}  {t}" for a, b, t in _phrases(words)]
            else:
                md.append("- konuşma: yok")
        md.append("")
    report = out_dir / "scan.md"
    report.write_text("\n".join(md), encoding="utf-8")
    return report
