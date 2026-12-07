---
name: reels-editor
description: Edits and reviews short vertical videos (Instagram Reels, TikTok, YouTube Shorts). Builds a finished 9:16 video from raw footage and a JSON edit plan (framing, hard cuts, captions, meme and code cards, sound effects, -14 LUFS), drafting the plan itself when the user has none; finds clean cut points in narration; and reviews finished videos like an editor (loudness, sound jumps at cuts, voice vs music, picture vs narration, captions). Use when the user shares raw clips or an .mp4, asks "video yap", "kurgula", "bu videoyu incele", "reels'e bak", "geçişler nasıl", "ses dengesi", "altyazı", or invokes /reels-editor.
license: MIT
compatibility: Needs Python with the audiocore package (MySkills repo, packages/audiocore), FFmpeg on PATH, and Whisper (downloads ~1.6 GB on first run). Runs offline afterwards.
metadata:
  version: "0.4.0"
  repo: "https://github.com/Ennes-ai/MySkills"
---

# reels-editor

The scripts measure and execute; you decide and judge. You never watch video: you read frame sheets. Never skip the visual step.

## Make a video (raw footage → finished Reel)

1. **Read the style rules** first: `~/.audiocore/style/STYLE_DNA.md` if it exists, else [style/default/STYLE_DNA.md](style/default/STYLE_DNA.md).
2. **Scan** the footage: `python "${CLAUDE_SKILL_DIR}/scripts/reels.py" scan "<folder or files>" --lang tr --vocab <names>`. Open the frame sheets it lists; note the best moments with their times. Run `cuts` on narration clips to find clean cut points.
3. **Plan**: if the user brought an edit plan (script, notes, shot list), translate it into `plan.json` faithfully. If not, draft one from the scan following STYLE_DNA (hook, structure, tempo), show the user the timeline in a few lines and adjust before rendering. Format: [references/edit-plan.md](references/edit-plan.md). Save it in the footage's project folder. For a video with no narration (satisfying, montage), cut to the music: `reels.py beats` gives beat-synced cut times, `reels.py hits` the moments to put sounds on (edit-plan.md, Music-led edits).
4. **Captions from narration** (when the video has speech and STYLE_DNA wants captions): render once, then `python "${CLAUDE_SKILL_DIR}/scripts/reels.py" captions "<rendered.mp4>" --plan "<plan.json>" --lang tr --vocab <names>`. It writes one caption per short phrase (≤ 2 lines, timed to the words, no gaps mid-sentence) and highlights the most stressed word in at most every third caption. They are marked `"auto": true`: re-running replaces them, hand-written captions stay. Fix misheard words in plan.json, then render again. For narration in a separate file, pass that file and `--offset <its start on the timeline>`. Add `--punch` (or run `reels.py emphasis` alone) to zoom in briefly with a sound on the most stressed words (voice-sense measurement; see Punches in edit-plan.md).
5. **Render**: `python "${CLAUDE_SKILL_DIR}/scripts/reels.py" render "<plan.json>"` (`--check` validates only, `--draft` is faster). Weigh every `!` warning.
6. **Look** (mandatory): Read every QA sheet it prints. Check readable text, nothing under the red safe-zone lines, no black or empty frames, layers on the right moment. For text size up close: `reels.py qa <video> --at <seconds>`. Fix the plan and re-render until it passes; unchanged clips are reused.
7. **CapCut project** (when the user or their editor wants to keep editing): `python "${CLAUDE_SKILL_DIR}/scripts/reels.py" capcut "<plan.json>"` writes `<name>_capcut.zip`: media inside, an install script and `OKU_mac.txt` for a Mac (unzip, right-click `CapCut'a_kur.command` → Open, open CapCut). `--install` puts it straight into this computer's CapCut instead (CapCut closed). Clips, layer PNGs, music and each sound effect land on their own tracks at the rendered levels; pan/zoom motion and layer animations do not carry over (say so). The format comes from `capcut/template_capcut9.json` (CapCut 9.9); if CapCut refuses a draft after an update, re-extract it with `audiocore.edit.capcut.extract_template` from two drafts made in the new version. What CapCut offers, where it is, and what can be written into a draft: [references/capcut-features.md](references/capcut-features.md).
8. **Hand over** the video with a short list of what you decided. When the user dislikes something, fix it and **add a rule to STYLE_DNA.md** (in `~/.audiocore/style/`; copy the default folder there first) so it does not happen again.

Animation: every layer has an entrance, exit, loop and per-word/per-line channel (`anim`, `anim_out`, `loop`, `text_anim`; see [references/edit-plan.md](references/edit-plan.md)). Use them for reading rhythm, not decoration: STYLE_DNA decides how much.

Fonts: captions use the first font found from `style.json` (Nunito Black, then Segoe UI Black / Arial Black); titles a display font (Anton / Bebas Neue / Montserrat Black if installed, else Impact). Put custom `.ttf` files in `~/.audiocore/fonts/` or the style folder's `fonts/`.

## Review a finished video

Run as (several videos at once is fine):

```
python "${CLAUDE_SKILL_DIR}/scripts/reels.py" review "<video.mp4>" [more.mp4] --lang tr --vocab <names>
```

Timeout ≥ 300 s per video on first run. Pass game, product and team names to `--vocab` (e.g. `Kratos Unity Bezier`), or Whisper will misspell them.

For **raw narration or an unedited take**, find cut points instead:

```
python "${CLAUDE_SKILL_DIR}/scripts/reels.py" cuts "<video-or-audio>" --lang tr --vocab <names> [--render]
```

It lists clean cut points (scored, with CapCut timecodes), pauses to tighten (with total time saved), and filler words (listed, never auto-removed), and writes `kesim_listesi.txt` for the editor. `--render` makes a tightened preview. How it works: [references/cut-points.md](references/cut-points.md). Offer the cut list file to the user; summarise the strongest cuts and the time saved.

### Steps

1. **Run `review`** on every video the user gave.
2. **Read the report** (format below). Note what is out of range.
3. **Look at the frame sheet** it prints (`görsel kontrol: .../sheet.png`): one frame from the middle of each spoken phrase, captioned with the phrase. For each: does the picture show what is being said? Is it a dead or empty frame? Are on-screen captions present, readable, correctly spelled, and in a safe area?
4. **If a cut is flagged**, judge it against the report numbers; open extra frames only when needed (`ffmpeg -ss <t> -i video -frames:v 1 out.jpg`).
5. **Write the review** using [references/review-criteria.md](references/review-criteria.md): per video, a short verdict, then concrete fixes with timestamps, most impactful first. Separate *measured* findings from *your judgement*.

## Reading the report

```
⚠ EKRAN KAYDI gibi: karenin video boyunca hiç değişmeyen kısmı %22 (uygulama arayüzü; ...)
ses seviyesi: -24.0 LUFS (✗ hedef -14±1, fark -10.0) · true peak -7.8 dBTP (✓ ≤ -1)
konuşma: videonun %88'i · metin: "..."
konuşma-arka plan farkı: +2.6 dB (müzik/efekt konuşmayla yarışıyor; ≥ 10 iyi)
ritim: ~134 BPM · kesimlerin %25'i vuruşta (±70 ms) (konuşma ağırlıklı: ritim ölçümü zayıf)
geçişler: 16 görüntü kesimi, 1 tanesinde ses sorunu · 10 kesim kelime ortasında ama ses kesintisiz (sorun değil)
    3.43s  belirgin ses sıçraması (arka plan +22.9 dB)
sahne seviyeleri (tipik sahneden ≥6 dB farklı):
    3.27-  3.77s  +13.2 dB (yüksek)
```

- **EKRAN KAYDI**: large parts of the frame never change for the whole video (app UI around a preview; finished exports measure 0-2 %, editor screen recordings 16-22 %). Confirm on the frame sheet, then review only content, edit and narration; loudness, resolution and safe areas describe the recording, not the video. Ask for the real export for those. **siyah bant** = letterbox bars; **standart dışı boyut** = not 1080x1920.
- **LUFS**: overall loudness. −14 is the common Reels/TikTok target (a de facto standard, not an official Meta number). Far below it, the video sounds weak next to others in the feed.
- **konuşma-arka plan farkı**: narration level minus the level between words. Below +6 dB, music/game sound competes with the voice. Missing when there is under 1 s of background to measure.
- **ritim**: only meaningful for music-led videos; for narration-led ones ignore the beat numbers.
- **geçişler**: a picture cut inside a word is fine when the narration runs on underneath; only *sound* changes are flagged: narration jumping ≥ 5 dB, background jumping ≥ 3 dB, or a hard audio edit (click, no fade).
- **sahne seviyeleri**: whole shots much louder/quieter than typical; usually inserted meme or stock clips with their own audio.

## Limits

- Captions burned into the picture are not read automatically: check them on the frame sheet. A narrated video with none: offer `captions` (step 4 above).
- Music mood/fit is taste: give an opinion, label it as such.
- Videos re-shared via WhatsApp are re-encoded; say so if loudness or quality findings could come from that, and ask for the original export when it matters.
