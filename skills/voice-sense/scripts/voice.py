"""voice-sense: let the agent hear *how* the user speaks.

    python voice.py status                 # setup check: Python, baseline, microphone
    python voice.py calibrate              # record ~20 s of normal speech -> baseline
    python voice.py listen --lang tr       # beep, user speaks, beep, analysis printed
    python voice.py analyze FILE --lang tr # analyse an existing audio/video file
    python voice.py setup --python PATH    # remember which Python has audiocore

Needs the `audiocore` package (packages/audiocore in the MySkills repo).
Everything stays on this machine, under ~/.audiocore (or $AUDIOCORE_HOME).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

HOME = Path(os.environ.get("AUDIOCORE_HOME") or Path.home() / ".audiocore")
PYTHON_FILE = HOME / "python.txt"
CONFIG_FILE = HOME / "config.json"


def _config() -> dict:
    import json
    try:
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def _keep_audio(args) -> bool:
    """--keep wins; otherwise the user's saved setting; default: delete (privacy)."""
    return bool(getattr(args, "keep", False) or _config().get("keep_audio", False))
MIN_CALIBRATION_SPEECH_S = 8.0  # below this: saved, with a warning
MIN_SAVE_SPEECH_S = 3.0         # below this: refused
MIN_LEVEL_DBFS = -55.0          # quieter than this is not usable speech


def _reexec_with_audiocore_python() -> None:
    """If this interpreter lacks audiocore, re-run with the one that has it."""
    try:
        import audiocore  # noqa: F401
        return
    except ImportError:
        pass
    if os.environ.get("_VOICE_SENSE_REEXEC"):
        return  # already re-executed once; fall through to the error message
    candidates = [os.environ.get("AUDIOCORE_PYTHON")]
    if PYTHON_FILE.is_file():
        candidates.append(PYTHON_FILE.read_text(encoding="utf-8").strip())
    for py in filter(None, candidates):
        if Path(py).is_file():
            env = dict(os.environ, _VOICE_SENSE_REEXEC="1", PYTHONIOENCODING="utf-8")
            sys.exit(subprocess.call([py, __file__, *sys.argv[1:]], env=env))


def _need_audiocore():
    try:
        import audiocore
        return audiocore
    except ImportError:
        print(
            "error: the audiocore package is not installed for this Python.\n"
            "Install it (from the MySkills repo root):\n"
            '  python -m pip install -e "packages/audiocore[all]"\n'
            "then, if it lives in a virtual environment, register that Python once:\n"
            "  python voice.py setup --python <path-to-venv-python>",
            file=sys.stderr,
        )
        sys.exit(2)


def _analyze_file(path: Path, args, *, use_baseline: bool = True):
    from audiocore import Baseline, analyze, load_audio
    from audiocore.transcribe import transcribe

    y, sr = load_audio(path)
    words, language, device = transcribe(y, sr, language=args.lang, vocab=args.vocab)
    use_profile = use_baseline and not getattr(args, "no_baseline", False)
    baseline = Baseline.load() if use_profile else None
    a = analyze(y, sr, words=words, language=language, baseline=baseline, device=device)
    if use_baseline and getattr(args, "emotion", False):
        if not _emotion_available():
            print("note: --emotion needs audiocore[emotion] (funasr); skipped.", file=sys.stderr)
        else:
            from audiocore.analysis import add_emotions
            add_emotions(a, y, sr)
    return a


def _emotion_available() -> bool:
    import importlib.util
    return importlib.util.find_spec("funasr") is not None


def _print_report(a, out_dir: Path, args) -> None:
    import json
    from audiocore.report import to_dict, to_text

    plot = getattr(args, "plot", False)
    text = to_text(a, lang=args.report_lang)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.txt").write_text(text, encoding="utf-8")
    (out_dir / "report.json").write_text(json.dumps(to_dict(a), ensure_ascii=False, indent=2),
                                         encoding="utf-8")
    if plot:
        from audiocore.plot import plot as draw
        text += f"\nplot: {draw(a, out_dir / 'plot.png')}"
    if a.baseline.source != "profile" and not a.baseline_rejected \
            and not getattr(args, "no_baseline", False):
        text +=("\nnote: no saved baseline, the clip was compared with itself. "
                 "Run `voice.py calibrate` for 'louder/quieter than usual' judgements.")
    print(text)


def _session_dir() -> Path:
    return HOME / "sessions" / datetime.now().strftime("%Y%m%d-%H%M%S")


# ---- commands --------------------------------------------------------------

def cmd_status(args) -> int:
    print(f"python:   {sys.executable}")
    try:
        import audiocore
        print(f"audiocore: {audiocore.__version__}")
    except ImportError:
        print("audiocore: NOT INSTALLED")
    print(f"baseline: {_baseline_summary()}")
    try:
        import sounddevice as sd
        print(f"mic:      {sd.query_devices(kind='input')['name']}")
    except Exception as exc:  # no device, no package
        print(f"mic:      unavailable ({exc})")
    return 0


def _baseline_summary() -> str:
    try:
        from audiocore import Baseline
        b = Baseline.load()
        if b is None:
            return "none (run: voice.py calibrate)"
        pitch = f", {b.pitch_hz:.0f} Hz" if b.pitch_hz else ""
        rate = f", {b.rate_sps:.1f} syl/s" if b.rate_sps else ""
        return f"{b.level_db:.1f} dBFS{pitch}{rate}"
    except ImportError:
        return "unknown (audiocore missing)"


def cmd_meter(args) -> int:
    """Microphone check: list inputs, then show the level every 0.5 s."""
    import numpy as np
    import sounddevice as sd

    default_in = sd.default.device[0]
    print("input devices:")
    seen = set()
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] > 0 and d["name"] not in seen:
            seen.add(d["name"])
            mark = "*" if i == default_in else " "
            print(f" {mark} [{i}] {d['name']}")
    sr, step = 16_000, 0.5
    print(f"\nrecording {args.seconds:.0f} s from the default input (*) ...")
    y = sd.rec(int(args.seconds * sr), samplerate=sr, channels=1, dtype="float32",
               device=args.device)
    sd.wait()
    y = y[:, 0]
    n = int(step * sr)
    for k in range(0, y.size - n + 1, n):
        rms = float(np.sqrt(np.mean(np.square(y[k:k + n], dtype=np.float64))))
        db = 20 * np.log10(max(rms, 1e-10))
        bar = "#" * max(0, int((db + 80) / 2))
        print(f"{k / sr:4.1f}s {db:6.1f} dBFS {bar}")
    peak = float(np.abs(y).max())
    print(f"peak sample: {peak:.4f}  (speech usually peaks above 0.05; all ~0 = muted or blocked)")
    return 0


def cmd_setup(args) -> int:
    py = Path(args.python).resolve()
    ok = subprocess.run([str(py), "-c", "import audiocore"], capture_output=True).returncode == 0
    if not ok:
        print(f"error: {py} cannot import audiocore", file=sys.stderr)
        return 1
    HOME.mkdir(parents=True, exist_ok=True)
    PYTHON_FILE.write_text(str(py), encoding="utf-8")
    print(f"saved: {PYTHON_FILE} -> {py}")
    return 0


def cmd_calibrate(args) -> int:
    _need_audiocore()
    session = _session_dir()
    if args.file:
        path = Path(args.file)
    else:
        from audiocore.mic import record
        path, reason = record(session / "calibration.wav", silence_s=2.5,
                              start_timeout_s=15, max_s=40)
        if reason == "no_speech":
            print("error: no speech heard. Check the microphone and try again.", file=sys.stderr)
            return 1
    a = _analyze_file(path, args, use_baseline=False)
    if not args.file and not args.keep:
        path.unlink(missing_ok=True)
    speech_s = sum(u.end - u.start for u in a.units)
    b = a.baseline
    b.rate_sps = a.rate_sps
    problems = []
    if speech_s < MIN_SAVE_SPEECH_S or not a.transcript:
        problems.append(f"only {speech_s:.1f} s of recognised speech")
    if b.level_db < MIN_LEVEL_DBFS:
        problems.append(f"level {b.level_db:.1f} dBFS is near silence (microphone muted, "
                        "blocked by privacy settings, or gain too low)")
    if b.pitch_hz is None:
        problems.append("no voice pitch found")
    if problems:
        print("error: baseline NOT saved: " + "; ".join(problems) + ".\n"
              "Check the microphone with `voice.py meter`, then try again.", file=sys.stderr)
        return 1
    saved = b.save()
    print(f"baseline saved: {saved}")
    print(f"  level {b.level_db:.1f} dBFS · pitch {b.pitch_hz or 0:.0f} Hz · "
          f"rate {b.rate_sps or 0:.1f} syl/s · {speech_s:.1f} s of speech")
    if speech_s < MIN_CALIBRATION_SPEECH_S:
        print(f"warning: only {speech_s:.1f} s of speech; {MIN_CALIBRATION_SPEECH_S:.0f}+ s "
              "gives a more reliable baseline.")
    if a.transcript:
        print(f'heard: "{a.transcript}"')
    return 0


def cmd_listen(args) -> int:
    _need_audiocore()
    from audiocore.mic import record

    session = _session_dir()
    path, reason = record(session / "clip.wav", silence_s=args.silence,
                          start_timeout_s=args.wait, max_s=args.max)
    if reason == "no_speech":
        path.unlink(missing_ok=True)
        print(f"no speech heard within {args.wait:.0f} s.")
        return 1
    a = _analyze_file(path, args)
    _print_report(a, session, args)
    if getattr(args, "viz", False):
        _render(a, path, session / "graphs")
    if reason == "max_duration":
        print(f"note: passed the {args.max:.0f} s limit; stopped at the next pause.")
    elif reason == "hard_limit":
        print(f"note: no pause after the {args.max:.0f} s limit; stopped 30 s later, "
              "the last word may be cut.")
    if _keep_audio(args):
        print(f"audio kept: {path}")
    else:
        path.unlink(missing_ok=True)
    return 0


def _render(a, audio_path: Path | None, out_dir: Path) -> None:
    from audiocore.viz import render_all

    y = sr = None
    if audio_path is not None and audio_path.is_file():
        from audiocore.io import load_audio
        y, sr = load_audio(audio_path)
    results = render_all(a, out_dir, y, sr)
    print(f"\ngraphs: {out_dir}")
    for name, res in results.items():
        files = ", ".join(Path(f).name for f in res["files"])
        print(f"  {name}: {files}")
        for k, v in res.get("stats", {}).items():
            print(f"      {k}: {v}")
    if y is None:
        print("  (no audio: mountains, fingerprint and flight need the recording; use --keep)")


def cmd_viz(args) -> int:
    """Graphs for a session folder (uses its clip.wav) or any audio/video file."""
    _need_audiocore()
    target = Path(args.target) if args.target else _latest_session()
    if target is None:
        print("error: no session found; record with `listen --keep` first.", file=sys.stderr)
        return 1
    audio = target / "clip.wav" if target.is_dir() else target
    if not audio.is_file():
        print(f"error: no audio in {target}. The recording was deleted; "
              "record again with `listen --keep` (or `config keep on`).", file=sys.stderr)
        return 1
    a = _analyze_file(audio, args)
    out = (target if target.is_dir() else HOME / "graphs" / target.stem) / "graphs"
    _render(a, audio, out)
    return 0


def _latest_session() -> Path | None:
    sessions = sorted((HOME / "sessions").glob("*"), reverse=True) if (HOME / "sessions").is_dir() else []
    return next((s for s in sessions if (s / "clip.wav").is_file()), None)


def cmd_config(args) -> int:
    import json
    cfg = _config()
    if args.setting == "keep":
        if args.value is not None:
            cfg["keep_audio"] = args.value == "on"
            HOME.mkdir(parents=True, exist_ok=True)
            CONFIG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        state = "on (recordings are kept)" if cfg.get("keep_audio") else "off (recordings deleted after analysis)"
        print(f"keep: {state} · {CONFIG_FILE}")
    return 0


def cmd_analyze(args) -> int:
    _need_audiocore()
    path = Path(args.file)
    if not path.is_file():
        print(f"error: file not found: {path}", file=sys.stderr)
        return 1
    a = _analyze_file(path, args)
    _print_report(a, _session_dir(), args)
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    _reexec_with_audiocore_python()

    p = argparse.ArgumentParser(prog="voice.py", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def speech_opts(sp):
        sp.add_argument("--lang", default=None, help="spoken language, e.g. tr (default: auto)")
        sp.add_argument("--vocab", nargs="*", default=None,
                        help="names to help recognition (default: Claude AI skill)")
        sp.add_argument("--report-lang", default="tr", choices=["tr", "en"])
        # Off by default: in a live Turkish test the model got 1 of 12 phrases right
        # while adding ~15 s; loudness + pitch + words did better on their own.
        sp.add_argument("--emotion", action="store_true",
                        help="add emotion-model hints per phrase (needs funasr; weak on Turkish)")
        sp.add_argument("--no-baseline", action="store_true",
                        help="compare the clip with itself, not the saved profile "
                             "(someone else is speaking; a different speaker is also detected automatically)")

    sub.add_parser("status").set_defaults(func=cmd_status)

    m = sub.add_parser("meter", help="microphone level check")
    m.add_argument("--seconds", type=float, default=6)
    m.add_argument("--device", type=int, default=None, help="input device index from the list")
    m.set_defaults(func=cmd_meter)

    s = sub.add_parser("setup")
    s.add_argument("--python", required=True)
    s.set_defaults(func=cmd_setup)

    c = sub.add_parser("calibrate")
    speech_opts(c)
    c.add_argument("--file", help="use an existing recording of normal speech instead of the mic")
    c.add_argument("--keep", action="store_true", help="keep the calibration recording")
    c.set_defaults(func=cmd_calibrate)

    li = sub.add_parser("listen")
    speech_opts(li)
    li.add_argument("--max", type=float, default=180,
                    help="soft limit in seconds: after it, stops at the next pause (default 180)")
    # 2.5 s, not 1.5 s: in a real test a 1.5 s thinking pause cut the user off mid-sentence.
    li.add_argument("--silence", type=float, default=2.5,
                    help="stop after this many seconds of silence (default 2.5)")
    li.add_argument("--wait", type=float, default=15, help="give up if no speech starts in time")
    li.add_argument("--plot", action="store_true")
    li.add_argument("--keep", action="store_true",
                    help="keep the audio (default: deleted, unless `config keep on`)")
    li.add_argument("--viz", action="store_true",
                    help="also draw all five named graphs (needs the plotly package)")
    li.set_defaults(func=cmd_listen)

    v = sub.add_parser("viz", help="draw the five named graphs for a recording")
    speech_opts(v)
    v.add_argument("target", nargs="?", help="session folder or audio/video file (default: latest kept session)")
    v.set_defaults(func=cmd_viz)

    cf = sub.add_parser("config", help="local settings")
    cf.add_argument("setting", choices=["keep"])
    cf.add_argument("value", nargs="?", choices=["on", "off"])
    cf.set_defaults(func=cmd_config)

    an = sub.add_parser("analyze")
    speech_opts(an)
    an.add_argument("file")
    an.add_argument("--plot", action="store_true")
    an.set_defaults(func=cmd_analyze)

    args = p.parse_args()
    try:
        return args.func(args)
    except (RuntimeError, ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
