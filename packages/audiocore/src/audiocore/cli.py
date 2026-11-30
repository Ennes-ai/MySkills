"""Command line interface. This is what skills call.

    audiocore analyze recording.wav --lang tr --out out/
    audiocore baseline normal_voice.wav          # save the speaker's normal voice
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .analysis import analyze
from .baseline import Baseline, default_path
from .io import load_audio
from .report import to_dict, to_text


def _run(args, *, with_baseline: bool):
    y, sr = load_audio(args.file)
    words, language, device = None, args.lang, None
    if not args.no_transcribe:
        from .transcribe import transcribe
        words, language, device = transcribe(y, sr, language=args.lang, model=args.model,
                                             device=args.device, vocab=args.vocab)
    baseline = Baseline.load(args.baseline) if with_baseline and not args.no_baseline else None
    a = analyze(y, sr, words=words, language=language, baseline=baseline, device=device)
    if getattr(args, "emotion", False):
        from .analysis import add_emotions
        add_emotions(a, y, sr, device=args.device)
    return a


def cmd_analyze(args) -> int:
    a = _run(args, with_baseline=True)
    text = to_text(a, lang=args.report_lang)
    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        stem = Path(args.file).stem
        (out / f"{stem}.report.txt").write_text(text, encoding="utf-8")
        (out / f"{stem}.report.json").write_text(
            json.dumps(to_dict(a), ensure_ascii=False, indent=2), encoding="utf-8")
        if not args.no_plot:
            from .plot import plot
            png = plot(a, out / f"{stem}.plot.png")
            text += f"\nplot: {png}"
    print(text)
    return 0


def cmd_baseline(args) -> int:
    a = _run(args, with_baseline=False)
    b = a.baseline
    b.rate_sps = a.rate_sps
    path = b.save(args.save)
    print(f"Baseline saved to {path}")
    print(f"  level: {b.level_db:.1f} dBFS")
    print(f"  pitch: {b.pitch_hz:.0f} Hz" if b.pitch_hz else "  pitch: —")
    print(f"  rate:  {b.rate_sps:.1f} syl/s" if b.rate_sps else "  rate:  —")
    return 0


def main(argv: list[str] | None = None) -> int:
    # Windows consoles default to a legacy code page; force UTF-8 for Turkish text.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    p = argparse.ArgumentParser(prog="audiocore", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("file", help="audio or video file")
        sp.add_argument("--lang", default=None, help="spoken language, e.g. tr, en (default: auto)")
        sp.add_argument("--model", default="large-v3-turbo", help="Whisper model name")
        sp.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
        sp.add_argument("--vocab", nargs="*", default=None,
                        help="names/terms to help recognition, e.g. --vocab Claude Unity Sude "
                             "(default: Claude AI skill; pass --vocab with no words to disable)")
        sp.add_argument("--no-transcribe", action="store_true",
                        help="skip speech recognition; analyse energy segments only")

    a = sub.add_parser("analyze", help="analyse a recording")
    common(a)
    a.add_argument("--baseline", default=None, help=f"baseline file (default: {default_path()})")
    a.add_argument("--no-baseline", action="store_true", help="ignore any saved baseline")
    a.add_argument("--out", default=None, help="directory for .txt/.json/.png outputs")
    a.add_argument("--no-plot", action="store_true")
    a.add_argument("--report-lang", default="tr", choices=["tr", "en"])
    a.add_argument("--emotion", action="store_true",
                   help="add emotion hints per phrase (needs audiocore[emotion])")
    a.set_defaults(func=cmd_analyze)

    b = sub.add_parser("baseline", help="save the speaker's normal voice from a recording")
    common(b)
    b.add_argument("--save", default=None, help=f"where to save (default: {default_path()})")
    b.set_defaults(func=cmd_baseline)

    args = p.parse_args(argv)
    try:
        return args.func(args)
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
