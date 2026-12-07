"""reels-editor: review short vertical videos (Reels / TikTok / Shorts).

    python reels.py review VIDEO [--lang tr] [--vocab Kratos Unity]
    python reels.py review VIDEO1 VIDEO2 ...      # several at once
    python reels.py cuts VIDEO [--render]         # cut points in narration
    python reels.py scan FOLDER                   # raw footage -> report for planning
    python reels.py render plan.json [--draft]    # plan -> finished video + QA sheets
    python reels.py qa VIDEO [--at 3.2 5.0]       # frame grid + loudness check
    python reels.py captions VIDEO [--plan plan.json] [--punch]  # captions from the narration
    python reels.py emphasis VIDEO [--plan plan.json]  # zoom + sound on stressed words
    python reels.py beats MUSIC [--every 4 --shots 12]  # beat grid + drop -> cut times
    python reels.py hits VIDEO --start 42.9 --dur 2  # hardest movements -> sfx times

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


SKILL_DIR = Path(__file__).resolve().parent.parent


def _style_dir(plan: dict | None = None) -> Path:
    """plan's "style" folder > ~/.audiocore/style (personal) > the skill's default."""
    if plan and plan.get("style"):
        p = Path(plan["style"])
        return p if p.is_absolute() else Path(plan["_base"]) / p
    personal = HOME / "style"
    return personal if (personal / "style.json").is_file() else SKILL_DIR / "style" / "default"


def cmd_scan(args) -> int:
    """Report + frame sheets for raw footage, for writing an edit plan."""
    from audiocore.edit.scan import scan
    out = Path(args.out) if args.out else HOME / "reels" / "scan" / _slug(Path(args.paths[0]).resolve().name)
    report = scan(args.paths, out, transcribe=not args.no_transcribe, language=args.lang, vocab=args.vocab)
    print(report.read_text(encoding="utf-8"))
    print(f"\nrapor: {report}")
    print(f"stil kuralları: {_style_dir() / 'STYLE_DNA.md'}")
    return 0


def cmd_render(args) -> int:
    """plan.json -> finished vertical video + QA sheets."""
    from audiocore.edit.plan import check, load_plan, timeline_text
    from audiocore.edit.qa import check_output
    from audiocore.edit.render import build, build_dir
    from audiocore.edit.style import load_style

    plan = load_plan(args.plan)
    style = load_style(_style_dir(plan))
    errors, warns = check(plan, style)
    print(timeline_text(plan))
    print(f"stil: {style.get('_dir')}")
    for w in warns:
        print(f"  ! {w}")
    if errors:
        for e in errors:
            print(f"  ✗ {e}", file=sys.stderr)
        return 1
    if args.check:
        print("plan geçerli (render yapılmadı).")
        return 0
    out = Path(args.out) if args.out else Path(plan["_base"]) / f"{_slug(plan['name'])}.mp4"
    res = build(plan, style, out, draft=args.draft)
    for n in res["layer_notes"]:
        print(f"  ! {n}")
    print(check_output(out, style, build_dir(out) / "qa"))
    print("\nŞİMDİ: QA ızgaralarını aç ve baştan sona bak (yazı okunuyor mu, kırmızı çizginin altına "
          "taşan yazı var mı, boş/siyah kare var mı). Bakmadan 'hazır' deme.")
    return 0


def _narration(args):
    """Transcribe + voice-sense analysis of the narration; the plan if one was given.
    Returns (words, analysis, plan or None, timeline end or None) or None on error."""
    from audiocore import analyze, load_audio
    from audiocore.transcribe import transcribe

    path = Path(args.source)
    if not path.is_file():
        print(f"error: file not found: {path}", file=sys.stderr)
        return None
    y, sr = load_audio(path)
    words, language, device = transcribe(y, sr, language=args.lang, vocab=args.vocab)
    if not words:
        print("error: no speech found in the source.", file=sys.stderr)
        return None
    # Clip-relative levels (no saved profile): only "louder than the rest of this clip" matters.
    a = analyze(y, sr, words=words, language=language, baseline=None, device=device)
    plan, until = None, None
    if args.plan:
        from audiocore.edit.plan import check, load_plan
        from audiocore.edit.style import load_style
        plan = load_plan(args.plan)
        check(plan, load_style(_style_dir(plan)))
        until = plan.get("_total")
    return words, a, plan, until


def _save_plan(plan_path: Path, update) -> None:
    raw = json.loads(plan_path.read_text(encoding="utf-8"))
    plan_path.with_suffix(".json.bak").write_text(json.dumps(raw, ensure_ascii=False, indent=2),
                                                   encoding="utf-8")
    raw = update(raw)
    plan_path.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")


def _punches(a, until, args) -> list:
    from audiocore.edit.punch import find_punches
    total = until if until is not None else a.duration_s + args.offset
    ps = find_punches(a.units, total, offset=args.offset)
    for p in ps:
        print(f"  vurgu {p['at']:6.2f}s  \"{p['word']}\" (+{p['score']:.1f})")
    print(f"{len(ps)} vurgu anı (yakınlaştırma + ses efekti)")
    return ps


def cmd_captions(args) -> int:
    """Caption layers from the narration's word timings; the stressed word is highlighted."""
    from audiocore.edit.captions import caption_layers, merge_into_plan
    from audiocore.edit.punch import merge_punches

    got = _narration(args)
    if got is None:
        return 1
    words, a, plan, until = got
    levels = [u.delta_db for u in a.units]
    layers = caption_layers(words, levels, offset=args.offset, until=until)
    for l in layers:
        hl = f"  [{', '.join(l['highlight'])}]" if l.get("highlight") else ""
        print(f"{l['from']:6.2f}-{l['to']:6.2f}  {l['text']}{hl}")
    print(f"{len(layers)} altyazı · vurgu: {sum(1 for l in layers if l.get('highlight'))}")
    print("Whisper'ın yanlış duyduğu kelimeleri (isimler, terimler) plan.json'da elle düzelt.")
    punches = _punches(a, until, args) if args.punch else []
    if plan is None:
        out = HOME / "reels" / _slug(Path(args.source).stem) / "captions.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"layers": layers, "punches": punches}, ensure_ascii=False, indent=2),
                       encoding="utf-8")
        print(f"katmanlar: {out} (plan.json'daki \"layers\" ve \"punches\" listelerine ekle)")
        return 0
    dropped = []

    def update(raw):
        raw, n = merge_into_plan(raw, layers)
        dropped.append(n)
        return merge_punches(raw, punches) if args.punch else raw
    _save_plan(Path(args.plan), update)
    note = f" ({dropped[0]} tanesi elle yazılmış altyazıyla çakıştığı için atlandı)" if dropped[0] else ""
    print(f"plan güncellendi: {args.plan}{note} · yedek: {Path(args.plan).with_suffix('.json.bak').name}")
    return 0


def cmd_emphasis(args) -> int:
    """Punch-ins (zoom + sound) on the words the narrator stresses most."""
    from audiocore.edit.punch import merge_punches

    got = _narration(args)
    if got is None:
        return 1
    _, a, plan, until = got
    punches = _punches(a, until, args)
    if plan is None:
        print(json.dumps(punches, ensure_ascii=False, indent=2))
        return 0
    _save_plan(Path(args.plan), lambda raw: merge_punches(raw, punches))
    print(f"plan güncellendi: {args.plan} (\"punches\")")
    return 0


def cmd_beats(args) -> int:
    """Beat grid of a music track: tempo, drop, and cut times for shots of N beats."""
    from audiocore.edit.beats import beat_grid, cut_times
    g = beat_grid(args.music)
    start = g["drop"] if args.start is None else args.start
    counts = [args.every] * args.shots
    m0, cuts = cut_times(g["beats"], start, counts)
    print(f"{Path(args.music).name}: {g['bpm']:.1f} BPM · beat {60 / g['bpm']:.3f} s · "
          f"{g['duration']:.1f} s · drop ~{g['drop']:.2f} s")
    print(f'music "start": {m0:.3f}  (cuts below are on the timeline, every {args.every} beats)')
    print("  " + " ".join(f"{c:.3f}" for c in cuts))
    return 0


def cmd_hits(args) -> int:
    """Hardest movements in a source window: where hit/stroke sounds belong (clip time)."""
    from audiocore.edit.beats import hits
    from audiocore.video import probe
    fps = probe(args.video).fps or 30.0
    ts = hits(args.video, args.start, args.dur, fps=fps, gap=args.gap)
    print(f"{len(ts)} hits in {args.start:.2f}+{args.dur:.2f} s (clip time, for sfx \"at\"):")
    print("  " + " ".join(f"{t:.3f}" for t in ts))
    return 0


def cmd_qa(args) -> int:
    """QA sheets (and optional full-size stills) for any rendered video."""
    from audiocore.edit.qa import check_output, still
    from audiocore.edit.style import load_style
    path = Path(args.video)
    style = load_style(_style_dir())
    out = HOME / "reels" / _slug(path.stem) / "qa"
    print(check_output(path, style, out))
    for t in args.at or []:
        print(f"  kare {t:.2f}s: {still(path, t, out / f'still_{t:06.2f}.png')}")
    return 0


def cmd_capcut(args) -> int:
    """Rendered plan -> CapCut draft (portable zip for another computer, or installed here)."""
    import zipfile
    from audiocore.edit.capcut import check_draft, export
    from audiocore.edit.plan import check, load_plan
    from audiocore.edit.render import build_dir
    from audiocore.edit.style import load_style

    plan = load_plan(args.plan)
    errors, _ = check(plan, load_style(_style_dir(plan)))
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    out_video = Path(plan["_base"]) / f"{_slug(plan['name'])}.mp4"
    bdir = build_dir(out_video)
    if not (bdir / "layers").is_dir():
        print(f"error: render the plan first (reels.py render {args.plan})", file=sys.stderr)
        return 1
    template = SKILL_DIR / "capcut" / "template_capcut9.json"
    name = _slug(plan["name"])
    if args.install:            # this computer's CapCut, absolute paths
        root = (Path(os.environ.get("LOCALAPPDATA", "")) / "CapCut/User Data/Projects/com.lveditor.draft"
                if sys.platform == "win32" else Path.home() / "Movies/CapCut/User Data/Projects/com.lveditor.draft")
        d = export(plan, bdir, template, root, portable=False, name=name)
        print(f"kuruldu: {d}  (CapCut kapalıyken kurulmalı; açıksa yeniden başlat)")
    else:                       # portable: media inside, placeholder paths, Mac install script
        pkg = Path(plan["_base"]) / f"{name}_capcut"
        if pkg.exists():
            import shutil
            shutil.rmtree(pkg)
        d = export(plan, bdir, template, pkg, portable=True, name=name)
        script = pkg / "CapCut'a_kur.command"
        script.write_text((SKILL_DIR / "capcut" / "mac_install.command.tpl").read_text(encoding="utf-8")
                          .replace("__NAME__", name), encoding="utf-8", newline="\n")
        (pkg / "OKU_mac.txt").write_text((SKILL_DIR / "capcut" / "OKU_mac.txt.tpl").read_text(encoding="utf-8")
                                         .replace("__NAME__", name), encoding="utf-8")
        zpath = pkg.with_suffix(".zip")
        with zipfile.ZipFile(zpath, "w") as z:
            for f in sorted(pkg.rglob("*")):
                if f.is_file():
                    zi = zipfile.ZipInfo.from_file(f, f.relative_to(pkg.parent).as_posix())
                    zi.create_system = 3            # unix mode bits: keeps the script executable on a Mac
                    zi.external_attr = (0o100755 if f.suffix == ".command" else 0o100644) << 16
                    zi.compress_type = (zipfile.ZIP_STORED if f.suffix.lower() in (".mp4", ".mov", ".png", ".wav")
                                        else zipfile.ZIP_DEFLATED)
                    z.writestr(zi, f.read_bytes())
        print(f"taşınabilir proje: {zpath}")
    problems = check_draft(d)
    print("kontrol: " + ("tamam" if not problems else "; ".join(problems)))
    return 0 if not problems else 1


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

    s = sub.add_parser("scan", help="raw footage -> report + frame sheets, to write an edit plan")
    s.add_argument("paths", nargs="+", help="video files or folders")
    s.add_argument("--lang", default=None)
    s.add_argument("--vocab", nargs="*", default=None)
    s.add_argument("--no-transcribe", action="store_true", help="skip Whisper (faster)")
    s.add_argument("--out", default=None, help="output folder (default ~/.audiocore/reels/scan/<name>)")
    s.set_defaults(func=cmd_scan)

    b = sub.add_parser("render", help="plan.json -> finished vertical video + QA sheets")
    b.add_argument("plan")
    b.add_argument("--out", default=None, help="output .mp4 (default: next to the plan)")
    b.add_argument("--draft", action="store_true", help="fast, lower-quality encode for checking")
    b.add_argument("--check", action="store_true", help="validate and lint the plan only")
    b.set_defaults(func=cmd_render)

    k = sub.add_parser("capcut", help="rendered plan -> editable CapCut project (zip for a Mac, or --install here)")
    k.add_argument("plan")
    k.add_argument("--install", action="store_true", help="install into this computer's CapCut instead")
    k.set_defaults(func=cmd_capcut)

    def narration_opts(sp):
        sp.add_argument("source", help="rendered video, or the narration audio/video")
        sp.add_argument("--plan", default=None, help="write the result into this plan.json "
                        "(earlier automatic entries are replaced, hand-written ones kept)")
        sp.add_argument("--offset", type=float, default=0.0,
                        help="where the source starts on the plan's timeline (0 for the rendered video)")
        sp.add_argument("--lang", default=None)
        sp.add_argument("--vocab", nargs="*", default=None, help="names Whisper might mishear")

    cc = sub.add_parser("captions", help="caption layers from the narration (word timings)")
    narration_opts(cc)
    cc.add_argument("--punch", action="store_true",
                    help="also add punch-ins (zoom + sound) on the most stressed words")
    cc.set_defaults(func=cmd_captions)

    em = sub.add_parser("emphasis", help="punch-ins (zoom + sound) on the most stressed words")
    narration_opts(em)
    em.set_defaults(func=cmd_emphasis)

    bt = sub.add_parser("beats", help="music tempo, drop and beat-synced cut times (music-led edits)")
    bt.add_argument("music")
    bt.add_argument("--start", type=float, default=None, help="music second to start from (default: the drop)")
    bt.add_argument("--every", type=int, default=4, help="beats per shot (2 = fast, 4 = one bar at 4/4)")
    bt.add_argument("--shots", type=int, default=12)
    bt.set_defaults(func=cmd_beats)

    h = sub.add_parser("hits", help="hardest movements (hits, strokes) in a source window, for sfx times")
    h.add_argument("video")
    h.add_argument("--start", type=float, required=True)
    h.add_argument("--dur", type=float, required=True)
    h.add_argument("--gap", type=float, default=0.42, help="minimum seconds between hits")
    h.set_defaults(func=cmd_hits)

    q = sub.add_parser("qa", help="frame grid + loudness check of a finished video")
    q.add_argument("video")
    q.add_argument("--at", nargs="*", type=float, help="also save full-size frames at these seconds")
    q.set_defaults(func=cmd_qa)

    args = p.parse_args()
    try:
        return args.func(args)
    except (RuntimeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
