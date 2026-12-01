# Cut points from narration

`reels.py cuts VIDEO [--render]` reads the narration and answers: where can I cut without it being heard, which pauses are too long for Reels, and which filler words could go.

## How a cut point is found

1. **Pauses come from the audio energy**, not only from word timestamps. Whisper often stretches a word over a pause (a real 5 s pause showed no gap between word timestamps), so silent runs are detected from 10 ms loudness frames.
2. **Silence inside a word is ignored unless it is ≥ 0.25 s.** Stop consonants (k, t, p) close the vocal tract for 50–120 ms in the middle of a word; that is not a pause.
3. **Silences < 0.15 s apart are one pause** (a breath in the middle would otherwise split it into several candidates).
4. The suggested cut time is the **quietest 10 ms frame** of the pause.
5. Each candidate is scored 0–1:

   score = 0.40 · min(pause / 0.40 s, 1) + 0.35 · min(depth / 20 dB, 1) + 0.25 · punctuation

   where depth = typical speech level − level at the cut, and punctuation is 1 for a sentence end (. ? !), 0.5 for a comma, 0 otherwise. **≥ 0.70 strong**, ≥ 0.45 good, else weak.

## Tightening

Pauses longer than **0.6 s** are shortened to **0.25 s**: 0.12 s kept after the last word (decay, breath) and 0.13 s before the next (onset). Silence before the first word and after the last is cut to 0.15 s. `--render` writes a preview with those parts removed and a 15 ms fade-out/fade-in at every join (30 ms total), so joins don't click.

## Filler words

Turkish: şey, yani, hani, işte, ıı, ee, ım, hmm… English: um, uh, like, basically… They are **listed, never removed automatically**: "yani" and "işte" are often meaningful. A filler is "isolated" (clean to cut) when there is a ≥ 0.15 s pause on at least one side; otherwise it is glued to the sentence (marked `*`).

## Outputs (in `~/.audiocore/reels/<name>/`)

- `cuts.txt`: the report.
- `kesim_listesi.txt`: one action per line with `HH:MM:SS:FF` timecodes at the video's frame rate, for following along in CapCut: `SİL` (remove), `KES` (clean cut point for a scene change, B-roll or meme), `DOLGU` (optional filler removal).
- `cuts.json`: everything, for other tools.
- `<name>_sikilastirilmis.mp4/.m4a` with `--render`.

## Using it in an edit

- Put scene changes, B-roll and meme inserts on **strong** cut points: the narration has a natural break there, so the picture change feels motivated.
- Tighten first, then edit: pacing is the cheapest retention win in short videos.
- Check fillers by ear; remove only isolated ones unless the editor wants a jump-cut style.
