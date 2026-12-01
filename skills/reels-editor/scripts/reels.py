"""reels-editor: review short vertical videos (Reels / TikTok / Shorts).

    python reels.py review VIDEO [--lang tr] [--vocab Kratos Unity]
    python reels.py review VIDEO1 VIDEO2 ...      # several at once

Prints a compact report and writes report.txt, report.json and sheet.png
(one frame per spoken phrase) to ~/.audiocore/reels/<video-name>/.

Needs the audiocore package (MySkills repo, packages/audiocore) and FFmpeg.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

HOME = Path(os.environ.get("AUDIOCORE_HOME") or Path.home() / ".audiocore")
PYTHON_FILE = HOME / "python.txt"


def _reexec_with_audiocore_python() -> None:
    """Same mechanism as voice-sense: run under the Python that has audiocore."""
    try:
        import audiocore  # noqa: F401
        return
    except ImportError:
        pass
    if os.environ.get("_REELS_REEXEC"):
        return
    candidates = [os.environ.get("AUDIOCORE_PYTHON")]
    if PYTHON_FILE.is_file():
        candidates.append(PYTHON_FILE.read_text(encoding="utf-8").strip())
    for py in filter(None, candidates):
        if Path(py).is_file():
            env = dict(os.environ, _REELS_REEXEC="1", PYTHONIOENCODING="utf-8")
            sys.exit(subprocess.call([py, __file__, *sys.argv[1:]], env=env))
    print("error: audiocore is not installed. From the MySkills repo:\n"
          '  python -m pip install -e "packages/audiocore[all]"\n'
          "  python skills/voice-sense/scripts/voice.py setup --python <venv python>",
          file=sys.stderr)
    sys.exit(2)


def _slug(name: str) -> str:
    keep = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name)
    return keep.strip("_")[:60] or "video"


def cmd_review(args) -> int:
    from audiocore.review import review, to_text

    status = 0
    for video in args.videos:
        path = Path(video)
        if not path.is_file():
            print(f"error: file not found: {path}", file=sys.stderr)
            status = 1
            continue
        out = HOME / "reels" / _slug(path.stem)
        r = review(path, language=args.lang, vocab=args.vocab, frames_dir=out)
        text = to_text(r)
        out.mkdir(parents=True, exist_ok=True)
        (out / "report.txt").write_text(text, encoding="utf-8")
        data = asdict(r)
        data["words"] = [asdict(w) for w in r.words]
        for cd, c in zip(data["cuts"], r.cuts):
            cd["issues"] = c.issues
        (out / "report.json").write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str),
                                         encoding="utf-8")
        print(text)
        print()
    return status


def cmd_cuts(args) -> int:
    """Cut points, pause tightening and filler words from the narration."""
    from audiocore.cutpoints import plan_cuts, render_tightened, to_cut_list, to_text
    from audiocore.io import load_audio
    from audiocore.transcribe import transcribe
    from audiocore.video import probe

    path = Path(args.video)
    if not path.is_file():
        print(f"error: file not found: {path}", file=sys.stderr)
        return 1
    info = probe(path)
    fps = info.fps or 30.0
    y, sr = load_audio(path)
    words, language, _ = transcribe(y, sr, language=args.lang, vocab=args.vocab)
    plan = plan_cuts(y, sr, words, language=language)

    out = HOME / "reels" / _slug(path.stem)
    out.mkdir(parents=True, exist_ok=True)
    text = to_text(plan, fps)
    (out / "cuts.txt").write_text(text, encoding="utf-8")
    (out / "kesim_listesi.txt").write_text(to_cut_list(plan, fps), encoding="utf-8")
    (out / "cuts.json").write_text(json.dumps(asdict(plan), ensure_ascii=False, indent=2), encoding="utf-8")
    print(text)
    print(f"\nkesim listesi (CapCut için): {out / 'kesim_listesi.txt'}")

    if args.render:
        if not plan.trims:
            print("render: nothing to tighten, no long pauses.")
        else:
            has_video = info.width > 0
            target = out / (f"{_slug(path.stem)}_sikilastirilmis" + (".mp4" if has_video else ".m4a"))
            render_tightened(path, target, plan.keep, has_video=has_video)
            print(f"önizleme ({plan.duration:.1f} → {plan.duration - plan.saved_s:.1f} s): {target}")
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    _reexec_with_audiocore_python()

    p = argparse.ArgumentParser(prog="reels.py", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("review", help="measure sound, cuts and timing; make a frame sheet")
    r.add_argument("videos", nargs="+")
    r.add_argument("--lang", default=None, help="spoken language, e.g. tr (default: auto)")
    r.add_argument("--vocab", nargs="*", default=None,
                   help="names Whisper might mishear, e.g. Kratos Unity (default: Claude AI skill)")
    r.set_defaults(func=cmd_review)

    c = sub.add_parser("cuts", help="cut points, long pauses and filler words from the narration")
    c.add_argument("video", help="video or audio file with narration")
    c.add_argument("--lang", default=None, help="spoken language, e.g. tr (default: auto)")
    c.add_argument("--vocab", nargs="*", default=None, help="names Whisper might mishear")
    c.add_argument("--render", action="store_true",
                   help="also write a preview with long pauses shortened (30 ms fades at joins)")
    c.set_defaults(func=cmd_cuts)

    args = p.parse_args()
    try:
        return args.func(args)
    except (RuntimeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
