# Edit plan (plan.json)

The agent writes the plan; `reels.py render` executes it. A change like "the meme half a second later" is one number in the plan, and re-rendering reuses every clip that did not change.

Paths are relative to the plan file. Clip times (`start`, `dur`, `sfx.at`, `patches`) are in the **source clip**; layer times (`from`, `to`) are on the **finished timeline**. `reels.py render plan.json --check` prints the timeline with each clip's start, so you can place layers.

`lang` (plan or style.json) is the language of the on-screen text. With `"tr"`, upper-cased titles keep the dotted İ ("Mesai bitti" → "MESAİ BİTTİ"); without it the renderer only recognises Turkish by ç/ğ/ı/ö/ş/ü and would write "MESAI". Highlight words match regardless of the dot ("Yine" highlights "YİNE").

```json
{
  "name": "axe-part2",
  "style": "optional/folder/with/style.json",
  "lang": "tr",
  "clips": [
    {"src": "raw/R_4.mp4", "start": 0.8, "dur": 6.0, "frame": {"mode": "fill", "x": 0.5}},
    {"src": "raw/R_6.mp4", "start": 12.0, "dur": 4.5, "frame": {"mode": "pan", "x0": 0.1, "x1": 0.8},
     "sfx": [{"file": "sfx/boom.wav", "at": 3.3, "gain_db": -2}]},
    {"src": "raw/map.mp4", "dur": 4.0, "frame": {"mode": "zoom", "zoom": 1.3, "x": 0.6, "y": 0.4},
     "patches": [{"image": "patch/d1.png", "from": 0.2, "to": 3.0}], "volume_db": -3}
  ],
  "layers": [
    {"type": "caption", "text": "Kratos'un baltasını Unity'de yaptım", "highlight": ["baltasını"], "from": 0, "to": 2.8},
    {"type": "meme", "image": "memes/stonks.png", "label": "STONKS", "from": 9.3},
    {"type": "code", "title": "Axe.cs", "code": "void Recall() {\n  t += Time.deltaTime;\n}", "from": 12, "to": 16},
    {"type": "pill", "text": "Veee hazır", "from": 20, "to": 22},
    {"type": "image", "image": "comment.png", "from": 0, "to": 3, "x": 0.5, "y": 0.25, "width": 0.8}
  ],
  "music": {"file": "music/track.mp3", "gain_db": -22, "start": 0}
}
```

## Clips

| Key | Meaning |
|---|---|
| `src`, `start`, `dur` | Source file, where to start (s), how long (s). `end` instead of `dur` also works. `src` can be a still image (.png/.jpg, e.g. a ready code card); then `dur` is required. |
| `frame.mode` | `fill`: cover 9:16 and crop. `x`/`y` choose the crop position, 0 = left/top, 0.5 = centre, 1 = right/bottom. This is the mode for vertical footage, phone recordings and a vertical slice of 4K landscape footage (`native`, `phone`, `vcrop` are aliases). |
| | `pan`: crop window glides from `x0` to `x1` with ease-in-out over `dur` (optional `y0`/`y1`). |
| | `zoom`: slow eased push-in from `zoom0` (1.0) to `zoom` (1.25) towards `x`,`y`. |
| `gain_db` | Fixed gain instead of automatic levelling (clip → style `clip_lufs`, −17). |
| `volume_db` | Extra adjustment on top of auto level, e.g. −6 for a loud meme clip. |
| `mute` | Drop the clip's own sound. |
| `sfx` | Sound effects at clip time `at`, with `gain_db`. |
| `patches` | Full-frame transparent PNGs burned in between `from`/`to` (clip time), e.g. a re-typeset dialog line. |

There are no blurred-background or letterbox modes on purpose (style rule).

## Layers

Every layer is drawn on the 1080×1920 canvas (still PNG in `build/layers/`, used by the CapCut export) and animated frame by frame (`build/anim/`). Four animation channels per layer; defaults per type come from `style.json` → `anim.defaults`:

| Key | Values | Notes |
|---|---|---|
| `anim` (entrance) | `none` `fade` `up` `pop` `zoom` `drop` `spin` `slide_left` `slide_right` | `pop` overshoots and settles (0.28 s); `drop` falls in with a bounce (0.5 s) |
| `anim_out` (exit) | `none` `fade` `down` `pop` `zoom` `slide_left` `slide_right` | skipped when the layer runs to the end of the video |
| `loop` (while shown) | `none` `pulse` `float` `shake` `wiggle` | subtle; starts after the entrance |
| `text_anim` (per part) | `none` `words` `typewriter` `karaoke` `highlight_pop` | caption/title: per word; code: `typewriter` reveals line by line |

- `words`: each word pops in. `typewriter`: each word or code line appears. `karaoke`: the word being spoken turns the highlight colour and grows a little. `highlight_pop`: the `highlight` words pop in big when spoken.
- Word timing comes from `"words": [[start, end], ...]` (timeline seconds, one pair per word; `reels.py captions` writes it). Without it the words are spread evenly.

Defaults: caption `pop` + `highlight_pop`; title `pop` + `words` + `pulse`; code `up` + `typewriter`; meme/card `pop`; image `fade`.

| Type | Keys |
|---|---|
| `title` | `text`, `highlight`, `y` (0.30), `size` (124), `upper` (true): big hook / section text in the display font (`fonts.title`: Anton, Bebas Neue, Montserrat Black if installed, else Impact), thick outline, up to 3 lines. |
| `caption` | `text`, `highlight` (word or list, drawn yellow), `words` (spoken times), `y` (block centre, 0-1), `size`, `color`, `highlight_color`, `stroke`. Wraps to ≤ 2 lines; shrinks if needed. `"auto": true` marks captions written by `reels.py captions`; re-running it replaces only those. |
| `pill` | `text`, `y`: text on a dark rounded pill, for bright backgrounds. |
| `meme` | `image`, `label` (white with black outline), `y`, `width`. White rounded card near the top. `to` defaults to `from` + 1.3 s. |
| `code` | `code`, `title`, `y`, `size`. Dark editor card with simple highlighting. Keep lines ≤ 36 characters or the font shrinks below phone-readable size (flagged). |
| `card` | `image`, `y` (top), `width` (0.9), `max_h` (0.6): a screenshot (code, UI, a comment) floating over the footage with rounded corners and a shadow, no border. Crop it to the panel first. |
| `image` | `image`, `x`, `y`, `width`: any PNG; a full 1080×1920 PNG is used as is. |

## Punches (emphasis)

```json
"punches": [{"at": 6.3, "zoom": 1.12, "dur": 0.5, "sfx": "swish", "sfx_gain_db": -10}]
```

A quick zoom on the picture (text layers stay unzoomed on top) with a sound, on the timeline second `at`. Defaults come from `style.json` → `punch`. `reels.py emphasis <rendered.mp4> --plan plan.json` (or `captions ... --punch`) places them on the words the narrator stresses most, measured like voice-sense: louder or higher than the words within ±2 s, never on filler words, at least 4 s apart, about one per 7 s. Those carry `"auto": true` and are replaced on re-run; hand-placed punches stay.

Built-in sounds, synthesised on first use (no licences): `pop`, `swish`, `whoosh`, `impact`, `tick`. They work anywhere a sound file is expected (`sfx.file` too).

## Hook, progress bar, music mix

On by default (style `hook`, `progress`, `music_mix`); a plan turns one off with `false` or changes it with an object:

```json
"hook": {"zoom": 1.06, "sfx": "whoosh"},   "progress": false,
"music": {"file": "music/track.wav", "gain_db": -12, "duck": true, "dips": true}
```

- `hook`:
  - Layers starting at 0 drop their entrance animation, so the first frame (often the thumbnail) already shows the text. An explicit `anim` stays, with a warning.
  - The first shot pushes in slowly to `zoom` over `dur` seconds and holds until the first cut.
  - `sfx` hits at 0.
- `progress`: a `height` px bar at `y` along the top edge, filling from left to right over the video, on a translucent track.
- `music_mix`:
  - `duck`: the music steps back while the clips' own sound plays (narration, game audio), via a sidechain compressor; measured −4.5 dB on a narrated demo.
  - `dips`: a short `dip_db` breath in the music at each punch and each cut, so they land.

## Music-led edits (no narration)

Satisfying, montage and process videos are cut to the music instead of to speech:

1. `reels.py beats music.mp3 --every 4 --shots 12` prints the tempo, the drop (where the track reaches its main level and stays) and the timeline cut times starting on the first beat of the drop. Put the printed `"start"` in `music.start`, and give each clip `dur` = the gap between two cut times. `--every 2` for faster cutting; mix 2 and 4.
2. `reels.py hits video.mp4 --start 42.9 --dur 2` prints the hardest movements (hits, strokes) in a source window, in clip time: put each sound effect there (`sfx.at`). Choose `start` so a hit lands on the cut (at ≈ 0.0) and the picture's rhythm follows the beat.
3. `"mute": true` on game or screen footage with no sound worth keeping; turn off `duck` and `dips` in `music` (nothing to duck under, and a dip on every beat-cut pumps).
4. Real recorded sounds (licensed packs, see the project's LISANS.txt) over synthesised ones; one sound family per action (wood hit for beating, splash for water, whoosh for strokes, a pop or bubble for foam), the impact saved for the hook and the reveal.

Short shots (2 s) and a short total (20-30 s) are right here; the shot/total-length warnings are written for narrated videos.

## Sound

Each clip is levelled to −17 LUFS, then limited; sfx are mixed on top; clips are joined with 4-8 ms fades so hard cuts don't click; music (optional) is mixed under and faded out over the last second; the whole mix is brought to −14 LUFS with two-pass loudnorm (linear gain). When sharp sounds (impact, pops) would hit the final limiter after that gain, they are limited first and the mix re-measured, so the result still lands on −14. loudnorm never runs on single clips: on a silent clip it produces NaN.

## Checks

`render` refuses a plan with errors (missing files, times outside the source, unknown modes) and prints style warnings (shot length, total length, emoji, silent video, text in the bottom 18 % or under the right-side buttons, shrunken code). After rendering it measures loudness and writes QA sheets: 2 frames per second, red lines marking the safe-zone edges. Open every sheet before calling the video done.
