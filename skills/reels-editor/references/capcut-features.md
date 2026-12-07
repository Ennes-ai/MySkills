# CapCut: what exists, where it is, what the agent can write

Read this before planning anything that should end up editable in CapCut, or
when the user asks for an effect "like in CapCut". It maps CapCut's features,
says which ones the agent can put into a draft file itself, and which ones the
user has to click.

Confidence marks:
- ✅ **verified here**: written by `audiocore.edit.capcut` and opened in CapCut 9.9 (Windows).
- 🔶 **documented**: described by open-source draft writers (pyCapCut, CapCutAPI, capcut-cli). Structure is known but not yet tested here.
- ❔ **unverified**: from CapCut's help pages or reviews; check in the user's version.

## 1. Where things are in CapCut desktop

The top-left panel holds the libraries. The right-hand inspector edits the selected clip. The timeline is at the bottom. Names are from the English UI; the user's UI language may differ. ❔

| Library tab | What is in it | Use in a Reel |
|---|---|---|
| Media | own files, stock clips | – |
| Audio | music, sound effects, voice extraction | whoosh/impact/pop; we synthesise our own (no licence issues) |
| Text | plain text, text templates (animated titles), font list | hook title, keyword pops |
| Stickers | animated stickers, emoji, arrows | pointing at UI details, reactions |
| Effects | video effects (shake, flash, glitch, blur, zoom lens) and body effects | punch on "ve hazır", glitch on code |
| Transitions | cuts between two clips (zoom, whip, light leak, glitch) | only on clip boundaries |
| Captions | auto captions from speech (≈20+ languages), caption styles | quick alternative to `reels.py captions` |
| Filters | colour looks | one look for the whole video |
| Adjustment | colour/light sliders, LUTs | correction |
| Templates | full video templates | rarely useful for our own footage |

| Inspector (selected item) | Contents |
|---|---|
| Video → Basic | scale, position, rotation, opacity, blend mode, stabilise, **keyframe diamond** next to each value |
| Video → Mask / Remove BG / Retouch | masks (linear, circle, rectangle, heart, star, text), chroma key, background removal |
| Video → Animation | **In / Out / Combo** animations for a clip or image |
| Video → Speed | normal speed, **curve speed** (speed ramps) |
| Audio | volume, fades, noise reduction, voice changer, pitch |
| Text → Basic | font, size, colour, **stroke, background, shadow**, spacing, per-word styling |
| Text → Bubble / Effects | speech bubbles, **WordArt ("flower text")** presets |
| Text → Animation | **In / Out / Loop** animations: typewriter, pop, bounce, slide, glitch, karaoke-style fills |
| Text → Tracking | text follows a moving object |
| Text → Text to speech | AI voices |

Pro (paid) items carry a crown. Using one blocks export or adds a watermark on the free plan. Never put a Pro item into a draft unless the user says they have Pro. ❔

## 2. The draft file (what the agent writes)

A CapCut project is a folder in `com.lveditor.draft`. In 9.9 its timeline is plain JSON (`draft_content.json`, mirrored in `Timelines/<id>/`); no encryption was seen. ✅ Some newer versions or other platforms are reported to encrypt drafts. If `draft_content.json` is unreadable, stop and say so. 🔶

Rules learned here (break one and CapCut silently refuses the draft): ✅
- Draft content `id` must equal `Timelines/project.json` → `main_timeline_id`.
- Each segment's `material_id` must be the material's `id`.
- Times are integers in **microseconds**.
- A segment's `extra_material_refs` is a **positional** list. Video: speeds, placeholder_infos, [transition or mask], canvases, sound_channel_mappings, material_colors, [loudnesses], vocal_separations. Audio: 4 refs. Text/sticker: 1 ref, its animation bundle. Effect/filter segments: none. 🔶 (order of video and audio refs ✅)
- New records are cloned from a real CapCut draft (`capcut/template_capcut9.json`), not invented. Unknown fields keep their template values.

### What the exporter writes today ✅
Video, photo, audio and overlay tracks. Clips are cover-scaled on the main track. Rendered layer PNGs (captions, cards, memes) go on overlay lanes. Music and each sound effect get their own audio lanes at the rendered volumes.

### Can be written, structure known 🔶 (next steps)

**Native text** (editable in CapCut, instead of a PNG): `materials.texts[]`, track type `text`. The look lives in `content`, a JSON **string**:
```json
{"text": "ve hazır", "styles": [{"range": [0, 8], "size": 12, "bold": true,
  "fill": {"content": {"render_type": "solid", "solid": {"color": [1, 0.83, 0]}}},
  "font": {"path": "<font file>", "id": ""},
  "strokes": [{"content": {"render_type": "solid", "solid": {"color": [0, 0, 0]}}, "width": 0.08}],
  "shadows": [{"distance": 5, "angle": -45, "diffuse": 0.1, "content": {"render_type": "solid", "solid": {"color": [0, 0, 0]}}}]}]}
```
- `range` counts UTF-16 units. Ranges must cover the whole text.
- One style per range: a highlighted word is its own range with the full style block.
- Colours are floats 0–1.
- The outer record repeats some values (`text_color`, `font_size`, `border_*`, `shadow_*`…). Keep them in sync.

**Text / sticker animations**: `materials.material_animations[]` bundle `{type: "sticker_animation", animations: [...]}`, referenced by the text segment's single extra ref. Each animation has:
- `type`: `in`, `out` or `loop`
- `resource_id` and `id`: CapCut catalogue ID
- `duration` and `start`: microseconds
- `path`: local cache folder
- `name`, `category_id`: `ruchang` (in), `chuchang` (out), `xunhuan` (loop)

The in + out durations must fit the segment.

**Clip animations** (In / Out / Combo on video and images): same idea, video segment animations. 🔶

**Keyframes**: `segment.common_keyframes[]`, one container per property:
- **Property types**: `KFTypeScaleX`, `KFTypeScaleY` (always both, same values), `KFTypePositionX`, `KFTypePositionY`, `KFTypeRotation`, `KFTypeAlpha`.
- **Keyframe fields**:
  - `time_offset`: µs from the segment start
  - `values`: `[v]`
  - `curveType`: `Line` | `EaseIn` | `EaseOut` | `FreeCurveInOut`. The last one needs a matching `keyframe_graph_list` entry.
- Static `clip.scale` and `clip.transform` are ignored once keyframes exist.
- This carries our **pan / zoom / punch-in** into CapCut, which the exporter cannot do yet.
- Keyframes do not animate effect or filter parameters.

**Transitions**: `materials.transitions[]` `{type: "transition", name, resource_id, duration, is_overlap}`.
- Only the **outgoing** clip references it, in ref slot 2.
- The last clip cannot have one.

**Video effects**: own track type `effect`. Each segment points to `materials.video_effects[]` `{effect_id, resource_id, name, value 0–1, adjust_params, apply_target_type}`.

**Filters**: track type `filter`, `materials.effects[]` `{type: "filter", resource_id, value 0–1}`.

**Stickers**: track `sticker`, `materials.stickers[]` `{resource_id, …}`.

**Masks**: `materials.common_mask[]` `{resource_type: linear|mirror|circle|rectangle|star|heart|text, config: {centerX, centerY, width, height, rotation, feather, roundCorner, invert}}`.
- Ref slot 2 plus `enable_video_mask: true`.
- A mask cannot share slot 2 with a transition.

Others 🔶:
- blend modes
- chroma key
- fades
- speed (constant only; curve speed is not supported by any known writer)
- canvas blur background

## 3. Where effect IDs come from

Every animation, effect, transition, filter, sticker and font in a draft is a CapCut catalogue item. Each has a `resource_id`/`effect_id` and a cached folder at:
```
%LOCALAPPDATA%\CapCut\User Data\Cache\effect\<effect_id>\<md5>\   (config.json inside)
```
CapCut downloads a missing item when the draft opens, if it knows the ID. 🔶

- **There is no catalogue we may copy.**
  - pyCapCut (`pycapcut/metadata/*.py`, hundreds of IDs) has **no licence**, so its IDs must not be copied into this repo.
  - pyJianYingDraft is Apache-2.0 but targets JianYing (the Chinese app); its IDs may differ from international CapCut.
- **The agent learns IDs from the user's own CapCut** (licence-free, always the user's version and plan):
  1. The user makes a "learning" project in CapCut and applies the items they like (e.g. text In "Pop", Loop "Shake", transition "Zoom", effect "Shake", WordArt preset).
  2. The agent reads that draft and stores each item's material record by name and kind in `~/.audiocore/capcut/catalog.json` (private, never committed).
  3. Plans then refer to items by name (`"capcut": {"in": "Pop", "loop": "Shake"}`). The exporter clones the stored record with new IDs.
  4. Unknown names are reported instead of guessed.

## 4. Who does what

| Job | Best done by | Why |
|---|---|---|
| Cuts, framing, pan/zoom, levels, music mix, sfx | our renderer (ffmpeg) | exact, repeatable, measured (−14 LUFS) |
| Animated captions, keyword pops, code/meme cards | our renderer **and** CapCut text | renderer for the finished MP4; native CapCut text so the editor can still change words |
| Catalogue looks (WordArt, glitch, light leaks, CapCut transitions) | CapCut, via learned catalogue IDs | we cannot reproduce their shaders |
| Auto captions in CapCut's styles | CapCut Captions panel (user click) or `reels.py captions` | ours keep the voice-sense highlight |
| Tracking text to a moving object, background removal, AI voices | CapCut (user click) | needs CapCut's models |

## 5. Reel recipes (what "higher quality" means in practice)

- **Hook (0–1.5 s)**:
  - big two-to-four-word title, pop-in (scale 0.6 → 1.08 → 1.0 in 0.25 s)
  - whoosh on entry
  - a slow 5 % zoom on the clip underneath
- **Captions**:
  - one short phrase at a time
  - the stressed word in the highlight colour, popping slightly larger
  - optionally word-by-word reveal (karaoke) timed to Whisper word starts
  - thick stroke instead of a background box (STYLE_DNA: no pill background)
- **Keyword emphasis**: a 110 % punch-in on the clip for 0.3 s exactly on the loudest word (voice-sense peak), plus a short impact or pop.
- **Code cards**: slide up with a slight overshoot; lines appear one after another (typewriter) while the narration explains them.
- **Section changes**: a transition or whip on the cut, never on every cut (one every 6–10 s at most).
- **"Ve hazır" moments**:
  - 0.3 s of near-silence, then a drop
  - flash or shake effect
  - the final shot
- **Loops**: subtle loop animations (breathing scale ≤ 3 %) only on static titles; none on captions.
- Keep every text inside the safe zone. Use at most two fonts: one display font for titles, one bold sans for captions.
