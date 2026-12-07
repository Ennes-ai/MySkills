# STYLE_DNA (default)

The editing rules the agent follows when it writes a plan. Read this before every plan. It is a starting point: copy this folder to `~/.audiocore/style/` and make it yours. **When the user rejects something, add it here as a rule** (one line, with the reason), so the next video does not repeat it.

Numbers the renderer uses (fonts, colours, sizes, safe zones, loudness) live in `style.json` next to this file; rules about *what* to cut live here.

## Hook (first 1-2 s)
- Open on the most interesting picture plus a promise in words ("I rebuilt X in Unity"). No title card, no black bars, no "PART 2".
- A comparison (original vs ours) or a viewer comment answered on screen are strong openers.

## Structure: "how I built it" videos
Promise → proof from the original → our first version / the code → "but something is still missing" (at least twice, each with the fix) → "and done" (final result) → joke or twist → call to action.

## Tempo
- 3-8 s per shot, 35-50 s total, hard cuts (no transitions).
- Put picture changes on strong narration cut points (`reels.py cuts`).
- Tighten pauses longer than 0.6 s.

## Retention
- First frame already shows the hook text; first shot pushes in slowly, an impact on frame 1.
- Thin progress bar along the top edge.
- Music ducks under the voice and breathes at punches and cuts; never louder than the narration.

## Captions
- Max 2 lines, centred, white with a black outline and soft shadow; one key word highlighted when it helps.
- One phrase per caption. Captions pop in; the stressed word pops in when it is spoken (`highlight_pop`, the default).
- Word-by-word (`words`) or `karaoke` only for a short punchy stretch (one section), never the whole video.
- Hook: a big `title` over the picture from the first frame (`pop`, not `drop`: the first frame must already show it).
- Movement serves reading: at most one looping layer on screen, loops subtle (`pulse`, `float`).
- Keep text above the bottom 18 % and clear of the right-side buttons.

## Memes and inserts
- Few and on point (a price going up, a refusal, a deal), ~1.3 s each, top of the screen, white rounded card.
- Code cards: short (≤ 12 lines), only the lines the narration talks about.

## Never
- Blurred-background card layouts (letterboxed 16:9 in 9:16).
- Covering the game's own UI with our own cards.
- Zooming on every clip. Punch-ins only on real voice emphasis, about one per 7 s (`reels.py emphasis`).
- Emoji in captions.
- A silent video.

## Sound
- Final mix at -14 LUFS, true peak ≤ -1 dBTP.
- Narration clearly above music/game sound (≥ 10 dB margin).

## Music-led videos (no narration)
- Cuts on the beat: 4 beats per shot as the base, 2 beats where it should speed up; the first cut on the first beat of the drop, so the hook starts at full energy.
- Every action has its own real recorded sound, placed on the frame where it happens (measured, not guessed). Synthesised or AI-sounding music and effects make the video look cheap.
- Structure: result-first hook (best satisfying shot + big title) → numbered steps as short labels at the top ("1 · DÖV") → 2-beat "ÖNCE" flash → "SONRA" reveal with zoom + impact → question CTA.
- Cut away before the source's own menus, tutorial overlays or end banners appear.
