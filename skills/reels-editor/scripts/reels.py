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

    args = p.parse_args()
    try:
        return args.func(args)
    except (RuntimeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
