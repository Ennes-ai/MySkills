"""Edit pipeline: overlays, plan checks and a full render on synthetic media."""

import json
import shutil
import subprocess

import numpy as np
import pytest
from PIL import Image

from audiocore.edit import overlays
from audiocore.edit.plan import check, load_plan
from audiocore.edit.style import load_style

ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
STYLE = load_style(None)


def _ff(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-v", "error", *args], check=True)


def test_caption_wraps_to_two_lines_and_highlights():
    img, info = overlays.caption({"text": "Baltayı fırlatınca geri dönmesi için Bezier eğrisi kullandık",
                                  "highlight": ["Bezier"]}, STYLE)
    assert img.size == (1080, 1920) and img.mode == "RGBA"
    assert info["lines"] <= 2
    px = np.asarray(img)
    yellow = (px[..., 0] > 240) & (px[..., 1] > 190) & (px[..., 2] < 60) & (px[..., 3] > 240)
    assert yellow.sum() > 200          # the highlighted word is drawn in yellow
    assert overlays.safe_zone_issues(info, STYLE, "caption") == []


def test_caption_in_bottom_band_is_flagged():
    _, info = overlays.caption({"text": "alt", "y": 0.93}, STYLE)
    assert any("bottom" in s for s in overlays.safe_zone_issues(info, STYLE, "caption"))


def test_code_and_meme_cards(tmp_path):
    img, info = overlays.code({"code": "void Throw() {\n    // geri dön\n    axe.Return(1.5f);\n}",
                               "title": "Axe.cs"}, STYLE)
    assert info["box"][2] - info["box"][0] == int(1080 * 0.9)
    pic = tmp_path / "m.png"
    Image.new("RGB", (400, 300), (200, 30, 30)).save(pic)
    img, info = overlays.meme({"label": "STONKS"}, STYLE, pic)
    x0, y0, x1, y1 = info["box"]
    assert np.asarray(img)[y0 + 5, (x0 + x1) // 2][:3].tolist() == [255, 255, 255]   # white border


class _Info:
    def __init__(self, duration, has_audio=True):
        self.duration, self.has_audio, self.width, self.height, self.fps = duration, has_audio, 1920, 1080, 30


def test_plan_check_reports_errors_and_style_warnings(tmp_path):
    src = tmp_path / "a.mp4"
    src.write_bytes(b"x")
    (tmp_path / "plan.json").write_text(json.dumps({
        "clips": [{"src": "a.mp4", "start": 0, "dur": 12, "frame": {"mode": "blur"}},
                  {"src": "missing.mp4", "dur": 3}],
        "layers": [{"type": "caption", "text": "selam 🔥", "from": 1, "to": 2},
                   {"type": "meme", "image": "nope.png", "from": 2}]}), encoding="utf-8")
    plan = load_plan(tmp_path / "plan.json")
    errors, warns = check(plan, STYLE, probe=lambda p: _Info(10.0))
    text = " | ".join(errors)
    assert "missing.mp4" in text and "blur" in text and "nope.png" in text and "10.00 s" in text
    assert any("emoji" in w for w in warns) and any("per shot" in w for w in warns)
    assert plan["layers"][1]["to"] == pytest.approx(2 + STYLE["meme"]["default_dur"])


@ffmpeg
def test_full_render(tmp_path):
    _ff("-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=30:d=4", "-f", "lavfi", "-i",
        "sine=f=220:sample_rate=48000:d=4", "-af", "volume=-30dB", "-c:v", "libx264",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(tmp_path / "wide.mp4"))
    _ff("-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=30:d=3", "-c:v", "libx264",
        "-pix_fmt", "yuv420p", str(tmp_path / "silent.mp4"))                       # no audio
    _ff("-f", "lavfi", "-i", "sine=f=880:sample_rate=44100:d=0.3", str(tmp_path / "ding.wav"))
    Image.new("RGB", (500, 400), (40, 120, 220)).save(tmp_path / "meme.png")
    plan_file = tmp_path / "plan.json"
    plan_file.write_text(json.dumps({
        "name": "test",
        "clips": [
            {"src": "wide.mp4", "start": 0.5, "dur": 3.0, "frame": {"mode": "pan", "x0": 0, "x1": 1},
             "sfx": [{"file": "ding.wav", "at": 1.0, "gain_db": -6}]},
            {"src": "silent.mp4", "dur": 2.0, "frame": {"mode": "zoom", "zoom": 1.3}},
            {"src": "wide.mp4", "start": 1.0, "dur": 1.5, "frame": {"mode": "fill", "x": 0.2}}],
        "layers": [
            {"type": "caption", "text": "İlk deneme", "highlight": "deneme", "from": 0, "to": 2.5},
            {"type": "meme", "image": "meme.png", "label": "OLDU", "from": 3.2},
            {"type": "code", "code": "x = 1", "from": 4.6, "to": 6.5, "anim": "none"}],
        "punches": [{"at": 1.2, "sfx": "pop"}, {"at": 4.0, "zoom": 1.2, "sfx": ""}]}), encoding="utf-8")

    from audiocore.edit.qa import check_output
    from audiocore.edit.render import build
    from audiocore.video import loudness, probe

    plan = load_plan(plan_file)
    errors, _ = check(plan, STYLE)
    assert errors == []
    out = tmp_path / "test.mp4"
    res = build(plan, STYLE, out, draft=True, log=lambda *a: None)
    info = probe(out)
    assert (info.width, info.height) == (1080, 1920)
    assert info.duration == pytest.approx(6.5, abs=0.1)
    assert abs(loudness(out)["lufs"] - (-14.0)) < 1.0
    assert res["clips"][1]["lufs"] is None                  # silent clip did not break anything
    report = check_output(out, STYLE, tmp_path / "qa")
    assert "qa_1.png" in report

    # second render reuses the encoded clips
    msgs = []
    build(plan, STYLE, out, draft=True, log=msgs.append)
    assert sum("önbellek" in m for m in msgs) == 3


def test_still_image_clip_needs_dur(tmp_path):
    Image.new("RGB", (1080, 1920), (10, 10, 10)).save(tmp_path / "card.png")
    (tmp_path / "plan.json").write_text(json.dumps({"clips": [
        {"src": "card.png", "dur": 3}, {"src": "card.png"}]}), encoding="utf-8")
    plan = load_plan(tmp_path / "plan.json")
    errors, _ = check(plan, STYLE, probe=lambda p: _Info(10.0))
    assert plan["clips"][0]["_image"] and plan["clips"][0]["_has_audio"] is False
    assert errors == ['clip 2: a still image needs "dur"']


def test_card_floats_a_screenshot_without_border(tmp_path):
    pic = tmp_path / "code.png"
    Image.new("RGB", (1000, 1000), (20, 22, 30)).save(pic)
    img, info = overlays.render_layer({"type": "card", "image": "x", "y": 0.07, "max_h": 0.38}, STYLE, pic)
    x0, y0, x1, y1 = info["box"]
    assert y1 - y0 <= int(1920 * 0.38) + 1                         # height capped
    assert np.asarray(img)[y0 + 5, (x0 + x1) // 2][:3].tolist() == [20, 22, 30]   # no white border


@ffmpeg
def test_capcut_export_resolves(tmp_path):
    """Export a tiny rendered plan with the repo's CapCut template; every ref and file must resolve."""
    from pathlib import Path
    from audiocore.edit.capcut import export, check_draft
    from audiocore.edit.render import build, build_dir
    tpl = Path(__file__).resolve().parents[3] / "skills/reels-editor/capcut/template_capcut9.json"
    if not tpl.is_file():
        pytest.skip("no CapCut template")
    _ff("-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=30:d=2", "-f", "lavfi", "-i", "sine=f=300:d=2",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(tmp_path / "v.mp4"))
    (tmp_path / "plan.json").write_text(json.dumps({"name": "cc", "clips": [{"src": "v.mp4", "dur": 1.5}],
        "layers": [{"type": "caption", "text": "a", "from": 0, "to": 1}]}), encoding="utf-8")
    plan = load_plan(tmp_path / "plan.json")
    check(plan, STYLE)
    out = tmp_path / "cc.mp4"
    build(plan, STYLE, out, draft=True, log=lambda *a: None)
    d = export(plan, build_dir(out), tpl, tmp_path / "drafts", portable=True)
    assert check_draft(d) == []
    content = json.loads((d / "draft_content.json").read_text(encoding="utf-8"))
    project = json.loads((d / "Timelines" / "project.json").read_text(encoding="utf-8"))
    assert content["id"] == project["main_timeline_id"]       # CapCut refuses the draft otherwise
    assert "__DRAFT_ROOT__" in (d / "draft_meta_info.json").read_text(encoding="utf-8")


def _w(text, start, end):
    from audiocore.transcribe import Word
    return Word(text, start, end, 1.0)


def test_auto_captions_break_at_pauses_and_sentences_and_highlight_stress():
    from audiocore.edit.captions import caption_layers
    words = [_w("Bu", 0.0, 0.2), _w("sahnede", 0.25, 0.7), _w("tek", 0.75, 0.95),
             _w("obje", 1.0, 1.3), _w("yok.", 1.35, 1.6),
             _w("Perlin", 2.4, 2.8), _w("noise", 2.85, 3.1), _w("ile", 3.15, 3.3),
             _w("bulutlar", 3.35, 3.9)]
    levels = [0, 0, 7, 0, 0, 1, 0, 0, 0.5]
    layers = caption_layers(words, levels, offset=1.0)
    assert [l["text"] for l in layers] == ["Bu sahnede tek obje yok.", "Perlin noise ile bulutlar"]
    assert layers[0]["highlight"] == ["tek"]          # +7 dB over the rest
    assert "highlight" not in layers[1]               # nothing stands out
    assert layers[0]["from"] == 1.0 and layers[1]["from"] == 3.4
    assert layers[0]["to"] <= layers[1]["from"]       # never overlap
    assert all(l["auto"] for l in layers)


def test_auto_captions_split_long_runs_and_keep_manual_captions():
    from audiocore.edit.captions import MAX_CHARS, caption_layers, merge_into_plan
    words = [_w(f"kelime{i}", i * 0.3, i * 0.3 + 0.25) for i in range(20)]
    layers = caption_layers(words)
    assert len(layers) > 3 and all(len(l["text"]) <= MAX_CHARS + 6 for l in layers)
    plan = {"layers": [{"type": "caption", "text": "elle", "from": 0, "to": 1.0},
                       {"type": "caption", "text": "eski", "from": 2, "to": 3, "auto": True}]}
    plan, dropped = merge_into_plan(plan, layers)
    texts = [l["text"] for l in plan["layers"]]
    assert "elle" in texts and "eski" not in texts and dropped >= 1


def test_anim_pop_overshoots_then_settles():
    from audiocore.edit.anim import Spec, layer_state
    spec = Spec("pop", "fade", "none", "none", has_out=True)
    scales = [layer_state(spec, t / 100, 2.0, 1080)["s"] for t in range(0, 40)]
    assert scales[0] < 0.7 and max(scales) > 1.02 and abs(scales[-1] - 1) < 1e-6
    assert layer_state(spec, 1.95, 2.0, 1080)["a"] < 0.5          # fading out at the end
    assert layer_state(Spec("pop", "fade", has_out=False), 1.95, 2.0, 1080)["a"] == 1


def test_words_appear_at_their_spoken_time_and_karaoke_recolours():
    from audiocore.edit.anim import Spec, assign_word_times, part_state
    from audiocore.edit.overlays import layer_parts
    from audiocore.edit.style import load_style
    style = load_style(None)
    L = {"type": "caption", "text": "ve hazır oldu", "from": 10.0, "to": 12.0,
         "words": [[10.0, 10.3], [10.4, 10.9], [11.0, 11.5]]}
    parts, img, info = layer_parts(L, style, None, "words")
    assert [p.kind for p in parts] == ["word"] * 3 and img.getbbox()
    spec = Spec("pop", "fade", "none", "words")
    assign_word_times(parts, L, spec, 2.0)
    assert part_state(spec, parts[2], 0.5)[0]["a"] == 0          # third word not said yet
    assert part_state(spec, parts[2], 1.3)[0]["a"] == 1
    k = Spec("none", "fade", "none", "karaoke")
    assert part_state(k, parts[1], 0.6)[1] is True and part_state(k, parts[0], 0.6)[1] is False


def test_static_stretches_are_written_once(tmp_path):
    from audiocore.edit.anim import Spec, assign_word_times, render_sequence
    from audiocore.edit.overlays import layer_parts
    from audiocore.edit.style import load_style
    style = load_style(None)
    L = {"type": "code", "code": "a = 1\nb = 2\nprint(a + b)", "from": 0, "to": 4}
    spec = Spec("up", "fade", "none", "typewriter")
    parts, _, _ = layer_parts(L, style, None, "typewriter")
    assert [p.kind for p in parts] == ["base", "line", "line", "line"]
    assign_word_times(parts, L, spec, 4.0)
    lst, top = render_sequence(parts, spec, 4.0, 30, 1080, 1920, tmp_path)
    pngs = list(tmp_path.glob("*.png"))
    assert 5 < len(pngs) < 60                      # 120 frames, most identical
    total = sum(float(x.split()[1]) for x in lst.read_text().splitlines() if x.startswith("duration"))
    assert abs(total - 4.0) < 0.05


def _u(text, start, db, st=0.0):
    from types import SimpleNamespace
    return SimpleNamespace(text=text, start=start, end=start + 0.3, delta_db=db, pitch_st=st)


def test_punches_pick_stressed_words_spaced_apart():
    from audiocore.edit.punch import find_punches
    units = [_u(f"kelime{i}", i * 0.4, 0.0) for i in range(60)]          # 24 s of even narration
    units[5] = _u("hazır", 2.0, 8.0)                                     # clearly stressed
    units[7] = _u("bulut", 2.8, 7.0)                                     # stressed but too close
    units[30] = _u("dağlar", 12.0, 1.0, st=12.0)                        # stressed by pitch only
    units[45] = _u("biraz", 18.0, 9.0)                                   # filler: never punched
    ps = find_punches(units, 24.0, offset=1.0)
    assert [p["word"] for p in ps] == ["hazır", "dağlar"]
    assert ps[0]["at"] == 3.0 and all(p["auto"] for p in ps)


def test_zoom_expression_peaks_at_punch_and_returns_to_one():
    from audiocore.edit.punch import zoom_expr
    expr = zoom_expr([{"at": 2.0, "dur": 0.5, "zoom": 1.12}])
    py = expr.replace("PI", "math.pi").replace("if(", "_if(").replace("between(", "_between(")
    import math
    env = {"math": math, "sin": math.sin, "cos": math.cos,
           "_if": lambda c, a, b: a if c else b, "_between": lambda t, a, b: a <= t <= b}
    z = lambda t: eval(py, {**env, "t": t})
    assert z(1.9) == 1 and abs(z(2.07) - 1.12) < 1e-3 and z(2.3) < 1.12 and z(2.6) == 1


def test_builtin_sounds_are_synthesised_once(tmp_path):
    from audiocore.edit.punch import BUILTIN_SFX, builtin_sfx
    import soundfile as sf
    for name in BUILTIN_SFX:
        f = builtin_sfx(name, tmp_path)
        x, sr = sf.read(f)
        assert sr == 48000 and 0.7 < abs(x).max() <= 0.81


def test_hook_shows_opening_text_on_first_frame(tmp_path):
    Image.new("RGB", (1080, 1920), (10, 10, 10)).save(tmp_path / "a.png")
    (tmp_path / "plan.json").write_text(json.dumps({"clips": [{"src": "a.png", "dur": 3}], "layers": [
        {"type": "title", "text": "Hook", "from": 0, "to": 2},
        {"type": "caption", "text": "sonra", "from": 2, "to": 3},
        {"type": "caption", "text": "inatçı", "from": 0, "to": 1, "anim": "drop"}]}), encoding="utf-8")
    plan = load_plan(tmp_path / "plan.json")
    errors, warns = check(plan, STYLE, probe=lambda p: _Info(10.0))
    t, later, forced = plan["layers"]
    assert (t["anim"], t["text_anim"]) == ("none", "none") and t["loop"] == "pulse"
    assert later["anim"] == "pop"
    assert forced["anim"] == "drop" and any("first frame" in w for w in warns)
    assert plan["_hook"]["sfx"] == "impact" and plan["_progress"]["height"] == 10
    plan2 = load_plan(tmp_path / "plan.json")
    plan2["hook"], plan2["progress"] = False, {"height": 6}
    check(plan2, STYLE, probe=lambda p: _Info(10.0))
    assert plan2["_hook"] is None and plan2["layers"][0]["anim"] == "pop" and plan2["_progress"]["height"] == 6


def test_music_dip_and_hook_zoom_expressions():
    import math
    from audiocore.edit.punch import dip_expr, zoom_expr

    def ev(expr, t):
        py = (expr.replace("PI", "math.pi").replace("if(", "_if(").replace("between(", "_between(")
              .replace("lt(", "_lt("))
        env = {"math": math, "sin": math.sin, "cos": math.cos, "pow": pow, "min": min,
               "_if": lambda c, a, b: a if c else b, "_between": lambda t, a, b: a <= t <= b,
               "_lt": lambda a, b: a < b, "t": t}
        return eval(py, env)
    d = dip_expr([5.0], -6.0)
    assert ev(d, 4.0) == 1 and abs(ev(d, 5.0) - 10 ** (-6 / 20)) < 1e-6 and ev(d, 5.6) == 1
    z = zoom_expr([], hook={"zoom": 1.08, "dur": 1.5}, hook_until=4.0)
    assert ev(z, 0) == 1 and abs(ev(z, 1.5) - 1.08) < 1e-6 and abs(ev(z, 3.9) - 1.08) < 1e-6 and ev(z, 4.1) == 1


# --- music-led editing: beat grid, drop, motion hits ---------------------------

def test_find_drop_skips_short_swell():
    import numpy as np
    from audiocore.edit.beats import find_drop
    step = 0.25
    db = np.full(160, -30.0)          # 40 s
    db[16:22] = -18                   # 1.5 s swell at 4 s: not the drop
    db[32:] = -15                     # main level from 8 s
    assert abs(find_drop(db, step) - 8.0) < 0.3


def test_cut_times_start_on_beat_and_count_beats():
    from audiocore.edit.beats import cut_times
    beats = [0.5 * i + 0.1 for i in range(40)]
    m0, cuts = cut_times(beats, 4.0, [4, 2, 4])
    assert abs(m0 - 4.1) < 1e-6
    assert cuts == [0.0, 2.0, 3.0, 5.0]


def test_cut_times_run_past_last_beat():
    from audiocore.edit.beats import cut_times
    beats = [0.5 * i for i in range(10)]
    _, cuts = cut_times(beats, 3.0, [4, 4])
    assert cuts[-1] == 4.0


def test_motion_peaks_spacing():
    import numpy as np
    from audiocore.edit.beats import peaks
    m = np.full(90, 5.0)
    for i in (10, 12, 40, 70):        # 10 and 12 are one hit (closer than the gap)
        m[i] = 20.0
    m[12] = 25.0
    ts = peaks(m, 30.0)
    assert ts == [round(13 / 30, 3), round(41 / 30, 3), round(71 / 30, 3)]


def test_hook_zoom_releases_on_a_long_first_shot():
    from audiocore.edit.punch import zoom_expr
    hook = {"zoom": 1.08, "dur": 1.5}

    def at(expr, t):
        import math
        e = expr.replace("PI", "math.pi").replace("sin", "math.sin").replace("cos", "math.cos")
        e = e.replace("if(", "_if(").replace("lt(", "_lt(").replace("min(", "min(")
        return eval(e, {"math": math, "_if": lambda c, a, b: a if c else b,
                        "_lt": lambda a, b: a < b, "t": t, "min": min})

    short = zoom_expr([], hook=hook, hook_until=3.0)   # held until the cut
    assert abs(at(short, 2.9) - 1.08) < 1e-3 and at(short, 3.1) == 1
    long = zoom_expr([], hook=hook, hook_until=47.0)   # one long shot: eases back out
    assert abs(at(long, 2.0) - 1.08) < 1e-3
    assert 1.0 < at(long, 2.9) < 1.08
    assert at(long, 4.0) == 1


def test_upper_keeps_turkish_dotted_i():
    # text with Turkish letters is detected on its own
    assert overlays.upper("Yıkama yeri") == "YIKAMA YERİ"
    # text without ç/ğ/ı/ö/ş/ü needs the language: "Mesai bitti" is Turkish too
    assert overlays.upper("Mesai bitti", "tr") == "MESAİ BİTTİ"
    assert overlays.upper("Yine mi?", "tr") == "YİNE Mİ?"
    # English keeps the plain upper case, even when asked for nothing
    assert overlays.upper("mission", "en") == "MISSION"
    assert overlays.upper("mission") == "MISSION"


def test_title_uses_plan_language_for_upper_case():
    style = load_style(None)
    style["lang"] = "tr"
    words, _ = overlays.text_words({"type": "title", "text": "Ne getirdi sence?",
                                    "highlight": ["getirdi"]}, style)
    assert [w["text"] for w in words] == ["NE", "GETİRDİ", "SENCE?"]
    assert [w["highlight"] for w in words] == [False, True, False]   # "getirdi" matches "GETİRDİ"


def test_plan_lang_reaches_the_style(tmp_path):
    p = tmp_path / "plan.json"
    p.write_text(json.dumps({"name": "x", "lang": "tr", "clips": [
        {"src": "a.png", "dur": 1.0}]}), encoding="utf-8")
    Image.new("RGB", (1080, 1920)).save(tmp_path / "a.png")
    style = load_style(None)
    check(load_plan(p), style)
    assert style["lang"] == "tr"


def test_clip_cache_key_accepts_builtin_sound_names(tmp_path, monkeypatch):
    from audiocore.edit.render import _clip_key
    monkeypatch.setenv("AUDIOCORE_HOME", str(tmp_path / "home"))
    src = tmp_path / "a.png"
    Image.new("RGB", (1080, 1920)).save(src)
    plan = {"_base": str(tmp_path)}
    clip = {"_src": str(src), "dur": 1.0, "sfx": [{"file": "impact", "at": 0.0}]}
    assert len(_clip_key(plan, clip, load_style(None), False)) == 40
