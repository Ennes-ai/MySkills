"""Write a rendered plan as a CapCut draft the editor can keep working on.

CapCut (desktop 9.x) stores a project as a folder of plain JSON. Writing one
from scratch means hundreds of fields; instead a *template* is extracted once
from real drafts made by the user's own CapCut (one with video + overlay
tracks, one with an audio track) and its records are copied with new ids.

  extract_template(video_draft, audio_draft, out.json)   once per CapCut version
  export(plan, build_dir, template, out_dir, portable)    per video

What goes over: clips on the main track (cover-scaled, hard cuts), every layer
as its rendered 1080x1920 PNG on overlay tracks, music and each sound effect on
audio tracks, levels matching the rendered video. What does not: pan / zoom
motion and layer in/out animations (static in CapCut), patches baked into clips.

portable=True copies all media into the draft's assets/ and writes paths with
CapCut's draft-path placeholder, so the folder works on another computer
(e.g. a Mac); draft_meta_info.json then carries __DRAFT_ROOT__, which the
install script replaces with the real CapCut projects folder.
"""

from __future__ import annotations

import copy
import json
import shutil
import time
import uuid
from pathlib import Path

PLACEHOLDER = "##_draftpath_placeholder_0E685133-18CE-45ED-8CB8-2904A212EC80_##"
US = 1_000_000
PHOTO_DUR = 10_800_000_000
TOKEN_ROOT = "__DRAFT_ROOT__"


def _id() -> str:
    return str(uuid.uuid4()).upper()


def _us(t: float) -> int:
    return int(round(t * US))


def _index(d: dict) -> dict:
    out = {}
    for k, v in d["materials"].items():
        if isinstance(v, list):
            for x in v:
                if isinstance(x, dict) and "id" in x:
                    out[x["id"]] = (k, x)
    return out


def _seg_with_extras(d: dict, seg: dict) -> dict:
    idx = _index(d)
    seg = copy.deepcopy(seg)
    seg["_extras"] = [[idx[r][0], copy.deepcopy(idx[r][1])] for r in seg["extra_material_refs"] if r in idx]
    return seg


def extract_template(video_draft: str | Path, audio_draft: str | Path, out: str | Path) -> Path:
    """Template from two of the user's drafts: video_draft must have a main video
    track and an overlay track with a photo; audio_draft an audio track."""
    vd, ad = Path(video_draft), Path(audio_draft)
    v = json.loads((vd / "draft_content.json").read_text(encoding="utf-8"))
    a = json.loads((ad / "draft_content.json").read_text(encoding="utf-8"))
    main = next(t for t in v["tracks"] if t["type"] == "video" and t.get("flag") == 0 and t["segments"])
    over = next(t for t in v["tracks"] if t["type"] == "video" and t.get("flag") != 0 and t["segments"])
    aud = next(t for t in a["tracks"] if t["type"] == "audio" and t["segments"])
    vids = v["materials"]["videos"]
    tpl = {
        "capcut_new_version": v.get("new_version"),
        "content": {**{k: val for k, val in v.items() if k not in ("tracks", "materials")},
                    "materials": {k: ([] if isinstance(val, list) else val) for k, val in v["materials"].items()},
                    "tracks": []},
        "video_material": next(m for m in vids if m["type"] == "video"),
        "photo_material": next(m for m in vids if m["type"] == "photo"),
        "audio_material": a["materials"]["audios"][0],
        "main_segment": _seg_with_extras(v, main["segments"][0]),
        "overlay_segment": _seg_with_extras(v, over["segments"][0]),
        "audio_segment": _seg_with_extras(a, aud["segments"][0]),
        "video_track": {k: val for k, val in main.items() if k != "segments"},
        "overlay_track": {k: val for k, val in over.items() if k != "segments"},
        "audio_track": {k: val for k, val in aud.items() if k != "segments"},
        "meta": json.loads((vd / "draft_meta_info.json").read_text(encoding="utf-8")),
        "project": json.loads((vd / "Timelines" / "project.json").read_text(encoding="utf-8")),
        "files": {},
    }
    tl = vd / "Timelines" / tpl["project"]["main_timeline_id"]
    for rel in ("draft_settings", "draft_agency_config.json", "attachment_pc_common.json",
                "common_attachment/attachment_pc_timeline.json", "timeline_layout.json"):
        if (vd / rel).is_file():
            tpl["files"][rel] = (vd / rel).read_text(encoding="utf-8")
    for rel in ("attachment_editing.json", "attachment_pc_common.json"):
        if (tl / rel).is_file():
            tpl["files"]["TIMELINE/" + rel] = (tl / rel).read_text(encoding="utf-8")
    # strip the user's names, paths and ids
    c = tpl["content"]
    c.update(name="", path="", static_cover_image_path="", id="")
    for m in ("video_material", "photo_material", "audio_material"):
        tpl[m].update(path="", material_name="", name="", media_path="", id="") if "name" in tpl[m] \
            else tpl[m].update(path="", material_name="", media_path="", id="")
    tpl["meta"].update(draft_fold_path="", draft_root_path="", draft_name="", draft_id="")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(tpl, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def _clone_seg(tpl_seg: dict, materials: dict, material_id: str, src_start: float, dur: float,
               t0: float, render_index: int, track_index: int, volume: float = 1.0) -> dict:
    seg = copy.deepcopy({k: v for k, v in tpl_seg.items() if k != "_extras"})
    refs = []
    for kind, obj in tpl_seg["_extras"]:
        o = copy.deepcopy(obj)
        o["id"] = _id()
        materials.setdefault(kind, []).append(o)
        refs.append(o["id"])
    seg.update(id=_id(), material_id=material_id, extra_material_refs=refs,
               source_timerange={"start": _us(src_start), "duration": _us(dur)},
               target_timerange={"start": _us(t0), "duration": _us(dur)},
               render_index=render_index, track_render_index=track_index,
               volume=volume, last_nonzero_volume=volume if volume > 0 else 1.0, visible=True, speed=1.0)
    for k in ("keyframe_refs", "common_keyframes"):
        if k in seg:
            seg[k] = []
    return seg


def _lanes(items: list[tuple[float, float]]) -> list[int]:
    """Greedy: put each [a, b) on the first lane free at a."""
    ends: list[float] = []
    out = []
    for a, b in items:
        for i, e in enumerate(ends):
            if e <= a + 1e-6:
                ends[i] = b
                out.append(i)
                break
        else:
            ends.append(b)
            out.append(len(ends) - 1)
    return out


def _duration(path: Path) -> float:
    import soundfile as sf
    try:
        return sf.info(str(path)).duration
    except RuntimeError:
        from audiocore.video import probe
        return probe(path).duration


def export(plan: dict, build_dir: str | Path, template: str | Path, out_dir: str | Path,
           portable: bool = True, name: str | None = None) -> Path:
    """Write the draft folder <out_dir>/<name>. The plan must have been checked
    and rendered (layer PNGs and audio_norm.json come from build_dir)."""
    from audiocore.video import probe
    from .plan import resolve, sound

    tpl = json.loads(Path(template).read_text(encoding="utf-8"))
    build_dir = Path(build_dir)
    name = name or plan["name"]
    draft = Path(out_dir) / name
    if draft.exists():
        shutil.rmtree(draft)
    (draft / "assets").mkdir(parents=True)
    now_us = int(time.time() * US)

    norm = 0.0
    nf = build_dir / "audio_norm.json"
    if nf.is_file():
        n = json.loads(nf.read_text())
        if n.get("input_i") is not None:
            norm = n["target"] - n["input_i"]

    def vol(db: float) -> float:
        return round(min(10 ** ((db + norm) / 20), 10.0), 4)   # CapCut caps volume (~+20 dB)

    copied: dict[str, str] = {}

    def media(src: Path, kind: str) -> str:
        key = str(src.resolve())
        if key not in copied:
            dest = draft / "assets" / kind / src.name
            if dest.exists():
                dest = dest.with_name(f"{src.stem}_{len(copied)}{src.suffix}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            copied[key] = (f"{PLACEHOLDER}/assets/{kind}/{dest.name}" if portable else dest.resolve().as_posix())
        return copied[key]

    tl_id = _id()
    c = copy.deepcopy(tpl["content"])
    M = c["materials"]
    total = plan["_total"]
    W, H = 1080, 1920
    tracks = []

    # main track: the clips
    clips_audio = []
    meta_f = build_dir / "clips"
    main_segs = []
    for i, cl in enumerate(plan["clips"], 1):
        src = Path(cl["_src"])
        is_img = cl.get("_image")
        mat = copy.deepcopy(tpl["photo_material" if is_img else "video_material"])
        info = None if is_img else probe(src)
        w, h = (cl["_w"], cl["_h"])
        mat.update(id=_id(), local_material_id="", path=media(src, "image" if is_img else "video"), material_name=src.name,
                   width=w, height=h, duration=PHOTO_DUR if is_img else _us(info.duration),
                   has_audio=bool(cl["_has_audio"]))
        mat["material_id"] = mat["id"]
        M["videos"].append(mat)
        cm = meta_f / f"{i:02d}.json"
        gain = json.loads(cm.read_text())["audio"]["gain_db"] if cm.is_file() else 0.0
        seg = _clone_seg(tpl["main_segment"], M, mat["id"], 0.0 if is_img else cl["start"], cl["dur"],
                         cl["_t0"], 0, 0, 0.0 if cl.get("mute") or not cl["_has_audio"] else vol(gain))
        cover = max(W / w, H / h) / min(W / w, H / h) if w and h else 1.0   # CapCut fits; fill = cover
        seg["clip"]["scale"] = {"x": round(cover, 5), "y": round(cover, 5)}
        main_segs.append(seg)
        for s in cl.get("sfx") or []:
            clips_audio.append((cl["_t0"] + float(s.get("at", 0)), sound(plan, s["file"]), float(s.get("gain_db", 0))))
    tracks.append({**copy.deepcopy(tpl["video_track"]), "id": _id(), "segments": main_segs})

    # overlay tracks: rendered layer PNGs
    layers = plan.get("layers") or []
    spans = [(L["from"], min(L["to"], total)) for L in layers]
    lanes = _lanes(sorted(spans)) if layers else []
    order = sorted(range(len(layers)), key=lambda j: spans[j])
    lane_of = {j: lanes[k] for k, j in enumerate(order)}
    n_lanes = max(lanes) + 1 if lanes else 0
    over = [[] for _ in range(n_lanes)]
    for j, L in enumerate(layers, 1):
        png = build_dir / "layers" / f"{j:02d}_{L['type']}.png"
        mat = copy.deepcopy(tpl["photo_material"])
        mat.update(id=_id(), local_material_id="", path=media(png, "image"), material_name=png.name,
                   width=W, height=H, duration=PHOTO_DUR, has_audio=False)
        mat["material_id"] = mat["id"]
        M["videos"].append(mat)
        a, b = spans[j - 1]
        lane = lane_of[j - 1]
        seg = _clone_seg(tpl["overlay_segment"], M, mat["id"], 0.0, b - a, a,
                         1000 * (lane + 1) + len(over[lane]), lane + 1, 1.0)
        seg["clip"]["scale"] = {"x": 1.0, "y": 1.0}
        seg["clip"]["transform"] = {"x": 0.0, "y": 0.0}
        over[lane].append(seg)
    for lane, segs in enumerate(over):
        segs.sort(key=lambda s: s["target_timerange"]["start"])
        tracks.append({**copy.deepcopy(tpl["overlay_track"]), "id": _id(), "segments": segs})

    # audio tracks: music, then sound effects
    audio_items = []
    music = plan.get("music")
    if music:
        mf = resolve(plan, music["file"])
        m0 = float(music.get("start", 0))
        audio_items.append((0.0, mf, float(music.get("gain_db", 0)), m0, min(_duration(mf) - m0, total)))
    for t, f, g in sorted(clips_audio, key=lambda x: x[0]):
        audio_items.append((t, f, g, 0.0, min(_duration(f), total - t)))
    a_lanes = _lanes([(t, t + d) for t, _, _, _, d in audio_items]) if audio_items else []
    a_tracks: list[list] = [[] for _ in range(max(a_lanes) + 1 if a_lanes else 0)]
    base = 1 + n_lanes
    for (t, f, g, s0, d), lane in zip(audio_items, a_lanes):
        mat = copy.deepcopy(tpl["audio_material"])
        mat.update(id=_id(), path=media(f, "audio"), name=f.stem, duration=_us(_duration(f)))
        M.setdefault("audios", []).append(mat)
        a_tracks[lane].append(_clone_seg(tpl["audio_segment"], M, mat["id"], s0, d, t, 0, base + lane, vol(g)))
    for segs in a_tracks:
        tracks.append({**copy.deepcopy(tpl["audio_track"]), "id": _id(), "segments": segs})

    c.update(id=tl_id, name=name, duration=_us(total), fps=30.0, tracks=tracks,
             create_time=0, update_time=0,
             canvas_config={"ratio": "9:16", "width": W, "height": H, "background": None})
    text = json.dumps(c, ensure_ascii=False, separators=(",", ":"))
    for rel in ("draft_content.json", "template-2.tmp", "draft_info.json",
                f"Timelines/{tl_id}/draft_content.json", f"Timelines/{tl_id}/template-2.tmp"):
        p = draft / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    proj = copy.deepcopy(tpl["project"])
    proj.update(id=_id(), main_timeline_id=tl_id, create_time=now_us, update_time=now_us)
    proj["timelines"] = [{"create_time": now_us, "id": tl_id, "is_marked_delete": False,
                          "name": name, "update_time": now_us}]
    (draft / "Timelines" / "project.json").write_text(json.dumps(proj, ensure_ascii=False), encoding="utf-8")
    for rel, body in tpl["files"].items():
        p = draft / (f"Timelines/{tl_id}/" + rel[9:] if rel.startswith("TIMELINE/") else rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding="utf-8")
    lay = draft / "timeline_layout.json"
    if lay.is_file():
        lay.write_text(json.dumps({"dockItems": [{"dockIndex": 0, "ratio": 1, "timelineIds": [tl_id],
                                                  "timelineNames": [name]}], "layoutOrientation": 1}),
                       encoding="utf-8")

    for sub in ("Resources", "adjust_mask", "matting", "qr_upload", "smart_crop", "subdraft"):
        (draft / sub).mkdir(exist_ok=True)
    for rel in ("draft_biz_config.json",):
        (draft / rel).write_text("", encoding="utf-8")
    (draft / "performance_opt_info.json").write_text('{"manual_cancle_precombine_segs":null,"need_auto_precombine_segs":null}', encoding="utf-8")

    meta = copy.deepcopy(tpl["meta"])
    root = TOKEN_ROOT if portable else draft.parent.resolve().as_posix()
    size = sum(p.stat().st_size for p in (draft / "assets").rglob("*") if p.is_file())
    meta.update(draft_id=_id(), draft_name=name, draft_fold_path=f"{root}/{name}",
                draft_root_path=root if portable else str(draft.parent.resolve()),
                tm_draft_create=now_us, tm_draft_modified=now_us, tm_duration=_us(total),
                draft_timeline_materials_size_=size, draft_cover="draft_cover.jpg")
    (draft / "draft_meta_info.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return draft


def check_draft(draft: str | Path) -> list[str]:
    """Every segment's material and extra refs resolve; every media file exists."""
    draft = Path(draft)
    d = json.loads((draft / "draft_content.json").read_text(encoding="utf-8"))
    idx = _index(d)
    problems = []
    for t in d["tracks"]:
        for s in t["segments"]:
            if s["material_id"] not in idx:
                problems.append(f"{t['type']} segment {s['id'][:8]}: material missing")
            problems += [f"{t['type']} segment {s['id'][:8]}: extra {r[:8]} missing"
                         for r in s["extra_material_refs"] if r not in idx]
    for kind in ("videos", "audios"):
        for m in d["materials"].get(kind, []):
            p = m["path"].replace(PLACEHOLDER, str(draft).replace("\\", "/"))
            if not Path(p).is_file():
                problems.append(f"media missing: {m['path']}")
    return problems
