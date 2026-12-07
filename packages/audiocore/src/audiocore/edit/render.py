"""Execute a checked plan with FFmpeg.

1. layers  -> build/layers/NN.png (still) and build/anim/NN/ (animated frames, anim.py)
2. clips   -> build/clips/NN.mkv  framing, patches, levelled audio + sfx,
              cached: a clip is re-encoded only when its spec changed
3. concat  -> build/joined.mkv    hard cuts, stream copy
4. final   -> <name>.mp4          layers with in/out animation, optional music,
              two-pass loudnorm to the style target (linear gain)

Each clip's audio gets a fixed gain to style clip_lufs, then a limiter.
loudnorm is never run per clip: on a silent clip it yields NaN and the
encoder fails.
"""

from __future__ import annotations

import hashlib
import json
import math
import subprocess
from pathlib import Path

import numpy as np

from .punch import dip_expr, zoom_expr
from .anim import Spec, assign_word_times, cache_key, render_sequence
from .overlays import layer_parts, safe_zone_issues
from .plan import resolve, sound

SR = 48000
AFMT = f"aresample={SR},aformat=sample_fmts=fltp:channel_layouts=stereo"


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {proc.stderr.strip()[-1200:]}")
    return proc


def _ffmpeg(inputs: list[list[str]], graph: str, script: Path, maps: list[str], tail: list[str]) -> None:
    script.write_text(graph, encoding="utf-8")
    cmd = ["ffmpeg", "-nostdin", "-y", "-v", "error"]
    for inp in inputs:
        cmd += inp
    cmd += ["-/filter_complex", str(script)]
    for m in maps:
        cmd += ["-map", m]
    _run(cmd + tail)


def segment_lufs(src: str, start: float, dur: float) -> float | None:
    """Integrated loudness of src[start:start+dur]; None when silent."""
    from audiocore.loudness import integrated_lufs
    proc = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}",
                           "-i", src, "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                          capture_output=True)
    y = np.frombuffer(proc.stdout, dtype=np.float32)
    if y.size < SR * 0.4:
        return None
    v = integrated_lufs(y, SR)
    return None if v is None or not math.isfinite(v) or v < -70 else float(v)


def frame_filter(fr: dict, W: int, H: int, fps: int, dur: float) -> str:
    cover = f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos"
    mode = fr["mode"]
    ease = "(1-cos(PI*min(t/{D},1)))/2"
    if mode == "fill":
        x, y = float(fr.get("x", 0.5)), float(fr.get("y", 0.5))
        return f"{cover},crop={W}:{H}:x='(iw-{W})*{x}':y='(ih-{H})*{y}'"
    if mode == "pan":
        x0, x1 = float(fr.get("x0", 0.0)), float(fr.get("x1", 1.0))
        y0, y1 = float(fr.get("y0", 0.5)), float(fr.get("y1", fr.get("y0", 0.5)))
        D = float(fr.get("dur", dur))
        e = ease.format(D=D)
        return (f"{cover},crop={W}:{H}:x='(iw-{W})*({x0}+({x1 - x0})*{e})'"
                f":y='(ih-{H})*({y0}+({y1 - y0})*{e})'")
    if mode == "zoom":
        z0, z1 = float(fr.get("zoom0", 1.0)), float(fr.get("zoom", 1.25))
        fx, fy = float(fr.get("x", 0.5)), float(fr.get("y", 0.5))
        D = float(fr.get("dur", dur)) * fps
        z = f"{z0}+({z1 - z0})*(1-cos(PI*min(in/{D},1)))/2"
        # 2x supersampling: zoompan rounds x/y to whole pixels, which jitters at 1x
        return (f"{cover},crop={W}:{H},scale={2 * W}:{2 * H}:flags=lanczos,"
                f"zoompan=z='{z}':x='(iw-iw/zoom)*{fx}':y='(ih-ih/zoom)*{fy}':d=1:s={W}x{H}:fps={fps}")
    raise ValueError(f"frame mode {mode}")


def _clip_key(plan: dict, c: dict, style: dict, draft: bool) -> str:
    spec = {k: v for k, v in c.items() if not k.startswith("_") or k in ("_src",)}
    files = [c["_src"]] + [str(resolve(plan, s["file"])) for s in c.get("sfx") or []] \
        + [str(resolve(plan, p["image"])) for p in c.get("patches") or []]
    stamp = [(f, Path(f).stat().st_mtime_ns, Path(f).stat().st_size) for f in files]
    blob = json.dumps([spec, stamp, style["canvas"], style["audio"], draft, 2], sort_keys=True, default=str)
    return hashlib.sha1(blob.encode()).hexdigest()


def build_clip(plan: dict, c: dict, style: dict, out: Path, draft: bool = False) -> dict:
    cv, au = style["canvas"], style["audio"]
    W, H, fps = cv["width"], cv["height"], cv["fps"]
    dur = c["dur"]
    if c.get("_image"):     # still image as a clip (a ready-made card): framing still applies
        inputs = [["-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", c["_src"]]]
    else:
        inputs = [["-ss", f"{c['start']:.3f}", "-t", f"{dur:.3f}", "-i", c["_src"]]]
    g = [f"[0:v]fps={fps},{frame_filter(c['frame'], W, H, fps, dur)},setsar=1[v0]"]
    last = "v0"
    for k, p in enumerate(c.get("patches") or [], 1):
        inputs.append(["-i", str(resolve(plan, p["image"]))])
        g.append(f"[{last}][{len(inputs) - 1}:v]overlay=x={int(p.get('x', 0))}:y={int(p.get('y', 0))}"
                 f":enable='between(t,{float(p['from'])},{float(p['to'])})'[p{k}]")
        last = f"p{k}"
    g.append(f"[{last}]format=yuv420p,trim=duration={dur:.3f}[v]")

    lufs, gain = None, 0.0
    if c["_has_audio"] and not c.get("mute"):
        if c.get("gain_db") is not None:
            gain = float(c["gain_db"])
        else:
            lufs = segment_lufs(c["_src"], c["start"], dur)
            if lufs is not None:
                gain = max(-au["max_gain_db"], min(au["max_gain_db"], au["clip_lufs"] - lufs))
        gain += float(c.get("volume_db", 0))
        g.append(f"[0:a]{AFMT},volume={gain:.2f}dB,apad,atrim=0:{dur:.3f},asetpts=N/SR/TB[a0]")
    else:
        g.append(f"anullsrc=r={SR}:cl=stereo,atrim=0:{dur:.3f}[a0]")
    labels = ["[a0]"]
    for k, s in enumerate(c.get("sfx") or [], 1):
        inputs.append(["-i", str(sound(plan, s["file"]))])
        ms = int(round(float(s.get("at", 0)) * 1000))
        g.append(f"[{len(inputs) - 1}:a]{AFMT},volume={float(s.get('gain_db', 0)):.2f}dB,"
                 f"adelay={ms}:all=1[s{k}]")
        labels.append(f"[s{k}]")
    mix = (f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0:duration=first,"
           if len(labels) > 1 else "[a0]")
    # tiny fades at the clip edges: hard cut in picture, no click in sound
    g.append(f"{mix}alimiter=limit=0.891:level=false,"
             f"afade=t=in:d=0.004,afade=t=out:st={max(dur - 0.008, 0):.3f}:d=0.008[a]")

    vq = ["-c:v", "libx264", "-crf", "23" if draft else "16", "-preset", "veryfast" if draft else "medium",
          "-pix_fmt", "yuv420p", "-r", str(fps)]
    _ffmpeg(inputs, ";\n".join(g), out.with_suffix(".txt"), ["[v]", "[a]"],
            vq + ["-c:a", "pcm_s16le", "-ar", str(SR), "-t", f"{dur:.3f}", str(out)])
    return {"lufs": lufs, "gain_db": round(gain, 2)}


def measure_loudnorm(inputs: list[list[str]], graph: str, script: Path, style: dict) -> dict | None:
    au = style["audio"]
    full = graph + f";\n[mix]loudnorm=I={au['target_lufs']}:TP={au['true_peak']}:LRA=20:print_format=json[o]"
    script.write_text(full, encoding="utf-8")
    cmd = ["ffmpeg", "-nostdin", "-y", "-v", "info"]
    for inp in inputs:
        cmd += inp
    proc = _run(cmd + ["-/filter_complex", str(script), "-map", "[o]", "-f", "null", "-"])
    block = proc.stderr[proc.stderr.rfind("{"):proc.stderr.rfind("}") + 1]
    data = json.loads(block)
    try:
        if float(data["input_i"]) < -70:
            return None
    except ValueError:      # "-inf"
        return None
    return data


def build_dir(out: Path) -> Path:
    """Intermediates per output video, so v1 and v2 of an edit don't share a cache."""
    return out.parent / "build" / out.stem


def build(plan: dict, style: dict, out: Path, draft: bool = False, log=print) -> dict:
    """Render the plan to `out` (mp4). Returns a summary dict."""
    cv, au = style["canvas"], style["audio"]
    W, H, fps = cv["width"], cv["height"], cv["fps"]
    total = plan["_total"]
    work = build_dir(out)
    (work / "clips").mkdir(parents=True, exist_ok=True)
    (work / "layers").mkdir(parents=True, exist_ok=True)

    layer_notes = []
    layer_files = []   # static PNG per layer (also what the CapCut export uses)
    layer_anims = []   # (concat list, band top) or None for a still overlay
    for j, L in enumerate(plan.get("layers") or [], 1):
        img_path = resolve(plan, L["image"]) if L.get("image") else None
        parts, img, info = layer_parts(L, style, img_path, L.get("text_anim", "none"))
        f = work / "layers" / f"{j:02d}_{L['type']}.png"
        img.save(f)
        layer_files.append(f)
        for issue in safe_zone_issues(info, style, L["type"]):
            layer_notes.append(f"layer {j} ({L['type']}): {issue}")
        a, b = L["from"], min(L["to"], total)
        spec = Spec(L.get("anim", "none"), L.get("anim_out", "fade"), L.get("loop", "none"),
                    L.get("text_anim", "none"), has_out=b < total - 0.01)
        if spec.is_static or not parts or b - a <= 0:
            layer_anims.append(None)
            continue
        assign_word_times(parts, L, spec, b - a)
        seq = work / "anim" / f"{j:02d}"
        key = cache_key(L, spec, style, fps, f"{b - a:.3f}|{img_path.stat().st_mtime if img_path else ''}")
        lst, kf = seq / "concat.txt", seq / "key.json"
        if lst.is_file() and kf.is_file() and json.loads(kf.read_text())["key"] == key:
            top = json.loads(kf.read_text())["top"]
        else:
            lst, top = render_sequence(parts, spec, b - a, fps, W, H, seq)
            kf.write_text(json.dumps({"key": key, "top": top}))
        layer_anims.append((lst, top))
    n_anim = sum(1 for x in layer_anims if x)
    log(f"katmanlar: {len(layer_files)} ({n_anim} animasyonlu)")

    clip_files, clip_audio = [], []
    for i, c in enumerate(plan["clips"], 1):
        f = work / "clips" / f"{i:02d}.mkv"
        key = _clip_key(plan, c, style, draft)
        meta = f.with_suffix(".json")
        if f.is_file() and meta.is_file() and json.loads(meta.read_text())["key"] == key:
            info = json.loads(meta.read_text())["audio"]
            log(f"klip {i}: önbellekten")
        else:
            info = build_clip(plan, c, style, f, draft)
            meta.write_text(json.dumps({"key": key, "audio": info}))
            log(f"klip {i}: {c['dur']:.2f} s, ses {info['lufs'] if info['lufs'] is None else round(info['lufs'], 1)}"
                f" LUFS -> {info['gain_db']:+.1f} dB")
        clip_files.append(f)
        clip_audio.append(info)

    lst = work / "concat.txt"
    lst.write_text("".join(f"file '{p.resolve().as_posix()}'\n" for p in clip_files), encoding="utf-8")
    joined = work / "joined.mkv"
    _run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
          "-c", "copy", str(joined)])

    # audio graph: joined audio (+ music) -> [mix]
    inputs = [["-i", str(joined)]]
    music = plan.get("music")
    hook = plan.get("_hook")
    cut_times = []
    t_acc = 0.0
    for c in plan["clips"][:-1]:
        t_acc += c["dur"]
        cut_times.append(t_acc)
    if music:
        mm = {**style["music_mix"], **{k: v for k, v in music.items() if k in style["music_mix"]}}
        inputs.append(["-i", str(resolve(plan, music["file"]))])
        m0 = float(music.get("start", 0))
        chain = (f"[1:a]{AFMT},atrim=start={m0:.3f},asetpts=N/SR/TB,"
                 f"volume={float(music.get('gain_db', -20)):.2f}dB,apad,atrim=0:{total:.3f}")
        if mm["dips"]:  # short breath in the music on each punch and cut, so they land
            times = sorted(set([round(float(p["at"]), 3) for p in plan.get("punches") or []] + cut_times))
            chain += f",volume=volume='{dip_expr(times, float(mm['dip_db']))}':eval=frame"
        chain += f",afade=t=out:st={max(total - 1.0, 0):.3f}:d=1"
        if mm["duck"]:  # music steps back while narration / game sound plays
            agraph = (f"[0:a]asplit=2[v0][sc];{chain}[m0];"
                      f"[m0][sc]sidechaincompress=threshold={mm['threshold']}:ratio={mm['ratio']}"
                      f":attack={mm['attack_ms']}:release={mm['release_ms']}[m];"
                      f"[v0][m]amix=inputs=2:normalize=0:duration=first[mix]")
        else:
            agraph = f"{chain}[m];[0:a][m]amix=inputs=2:normalize=0:duration=first[mix]"
    else:
        agraph = "[0:a]anull[mix]"
    # timeline sounds: punches and the hook's opening hit
    events = [(float(p["at"]), p["sfx"], float(p["sfx_gain_db"]), 40)
              for p in plan.get("punches") or [] if p.get("sfx")]
    if hook and hook.get("sfx"):
        events.append((0.0, hook["sfx"], float(hook["sfx_gain_db"]), 0))
    if events:
        agraph = agraph.replace("[mix]", "[mix0]")
        labels = ["[mix0]"]
        for k, (at, sfx, gain, lead) in enumerate(events, 1):
            inputs.append(["-i", str(sound(plan, sfx))])
            ms = max(0, int(round(at * 1000)) - lead)  # punch sounds lead the zoom a hair
            agraph += (f";[{len(inputs) - 1}:a]{AFMT},volume={gain:.2f}dB,"
                       f"adelay={ms}:all=1[ev{k}]")
            labels.append(f"[ev{k}]")
        agraph += f";{''.join(labels)}amix=inputs={len(labels)}:normalize=0:duration=first[mix]"
    ln = measure_loudnorm(inputs, agraph, work / "measure.txt", style)
    ceiling = au["true_peak"] - 2.0
    if ln and float(ln["input_tp"]) + au["target_lufs"] - float(ln["input_i"]) > ceiling:
        # Sharp sounds (impact, pops) would hit the final limiter after the gain and pull the
        # level under target. Limit them *before* measuring, at the level they will end up at.
        lim = ceiling - (au["target_lufs"] - float(ln["input_i"]))   # dBFS, before the gain
        k = max(0.0, -18.0 - lim)   # alimiter's limit can't go below -24 dBFS: lift, limit, lower
        agraph = agraph.replace("[mix]", "[mixp]") + (
            f";[mixp]volume={k:.2f}dB,alimiter=limit={10 ** ((lim + k) / 20):.5f}:level=false"
            f":attack=1:release=80,volume={-k:.2f}dB[mix]")
        ln = measure_loudnorm(inputs, agraph, work / "measure.txt", style) or ln
    # the gain loudnorm applies, so exports (CapCut) can reproduce the level with plain volumes
    (work / "audio_norm.json").write_text(json.dumps(
        {"input_i": float(ln["input_i"]) if ln else None, "target": au["target_lufs"]}))
    if ln:
        anorm = (f"[mix]loudnorm=I={au['target_lufs']}:TP={au['true_peak']}:LRA=20"
                 f":measured_I={ln['input_i']}:measured_TP={ln['input_tp']}:measured_LRA={ln['input_lra']}"
                 f":measured_thresh={ln['input_thresh']}:offset={ln['target_offset']}:linear=true,"
                 f"aresample={SR},"
                 # linear loudnorm can't hold the peak ceiling with sharp sfx; a sample-peak
                 # limiter 2 dB under the target leaves room for inter-sample peaks and AAC overshoot
                 f"alimiter=limit={10 ** ((au['true_peak'] - 2.0) / 20):.4f}:level=false:attack=1:release=60[a]")
    else:
        anorm = "[mix]anull[a]"

    # video graph: joined video + layers
    vg = []
    last = "0:v"
    if plan.get("punches") or hook:  # zoom the picture only; text layers go on top unzoomed
        z = zoom_expr(plan.get("punches") or [], hook=hook,
                      hook_until=plan["clips"][0]["dur"] if plan["clips"] else 0.0)
        vg.append(f"[0:v]scale=w='trunc({W}*({z})/2)*2':h='trunc({H}*({z})/2)*2':eval=frame,"
                  f"crop={W}:{H},setsar=1[pz]")
        last = "pz"
    for j, (L, f, an) in enumerate(zip(plan.get("layers") or [], layer_files, layer_anims), 1):
        a, b = L["from"], min(L["to"], total)
        if an is None:
            inputs.append(["-loop", "1", "-framerate", str(fps), "-t", f"{total:.3f}", "-i", str(f)])
            vg.append(f"[{len(inputs) - 1}:v]format=rgba[l{j}]")
            y = "0"
        else:
            lst, top = an
            inputs.append(["-f", "concat", "-safe", "0", "-i", str(lst)])
            vg.append(f"[{len(inputs) - 1}:v]fps={fps},format=rgba,setpts=PTS-STARTPTS+{a:.3f}/TB[l{j}]")
            y = str(top)
        vg.append(f"[{last}][l{j}]overlay=x=0:y={y}:eof_action=pass:enable='between(t,{a:.3f},{b:.3f})'[o{j}]")
        last = f"o{j}"
    pr = plan.get("_progress")
    if pr:  # thin bar along the top filling up with the video
        h, yb = int(pr["height"]), int(pr["y"])
        for name, col, alpha in (("track", pr["track"], pr["track_alpha"]), ("bar", pr["color"], pr["alpha"])):
            inputs.append(["-f", "lavfi", "-i",
                           f"color=c=0x{col.lstrip('#')}@{alpha}:s={W}x{h}:r={fps}:d={total:.3f}"])
            vg.append(f"[{len(inputs) - 1}:v]format=rgba[{name}]")
        vg.append(f"[{last}][track]overlay=x=0:y={yb}[pt]")
        vg.append(f"[pt][bar]overlay=x='-{W}+{W}*t/{total:.3f}':y={yb}:eof_action=pass[pb]")
        last = "pb"
    vg.append(f"[{last}]format=yuv420p[v]" if last != "0:v" else "[0:v]format=yuv420p[v]")
    graph = ";\n".join([agraph, anorm] + vg)
    vq = ["-c:v", "libx264", "-crf", "24" if draft else "18", "-preset", "veryfast" if draft else "medium",
          "-pix_fmt", "yuv420p", "-r", str(fps), "-c:a", "aac", "-b:a", "192k", "-ar", str(SR),
          "-movflags", "+faststart", "-t", f"{total:.3f}"]
    _ffmpeg(inputs, graph, work / "final.txt", ["[v]", "[a]"], vq + [str(out)])
    log(f"çıktı: {out}")
    return {"out": str(out), "duration": total, "layers": len(layer_files),
            "layer_notes": layer_notes, "clips": clip_audio, "loudnorm": bool(ln)}
