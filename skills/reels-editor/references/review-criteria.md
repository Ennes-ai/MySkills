# Review criteria for short vertical videos

## Contents
1. Measured checks and thresholds
2. Visual checks (agent judgement)
3. Writing the review
4. Why these numbers

## 1. Measured checks and thresholds

| Check | Good | Flag | Fix to suggest |
|---|---|---|---|
| Integrated loudness | −14 ±1 LUFS | outside | Normalise to −14 LUFS (FFmpeg `loudnorm=I=-14:TP=-1`) |
| True peak | ≤ −1 dBTP | above | True-peak limiter at −1 dBTP |
| Voice vs background | ≥ +10 dB | < +6 dB | Duck music/game audio under narration (sidechain or −8 to −12 dB on the music track while speaking) |
| Narration jump at a cut | < 5 dB | ≥ 5 mild, ≥ 8 strong | Match clip gain; usually an inserted clip with its own voice |
| Background jump at a cut | < 3 dB | ≥ 3 mild, ≥ 6 strong | Crossfade 30–100 ms, or lower the inserted clip's audio |
| Hard audio edit (click) | none | any | 10–30 ms fade at the edit |
| Shot level vs typical shot | < 6 dB | ≥ 6 dB | Clip gain on that shot |
| Cut on beat (music-led only) | most cuts within ±70 ms | few | Nudge cuts to the nearest beat (report gives the offset) |

## 2. Visual checks (agent judgement)

On the frame sheet, for each phrase:
- **Picture matches words**: the thing named is on screen at that moment ("bilgisayar" → computer visible). Flag lags > ~1 s and frames that show something unrelated.
- **Dead frames**: black, empty viewport, loading screens, editor UI that says nothing.
- **Captions**: present? Readable at phone size (high contrast, outline/shadow)? Inside the safe area (not under the bottom UI or behind the right-side buttons)? Spelling (Turkish: hâlâ, olacak, tazyikli)? Do single-word captions show meaningful words, not fillers ("VE", "SEN")?
- **Framing**: 16:9 footage letterboxed inside 9:16 wastes half the screen; suggest a crop/zoom on the action or a split layout.
- **Hook**: first 1–2 s should show the payoff or the question, not a slow intro.
- **Inserted clips (memes, stock, other creators)**: do they land on the line they illustrate? Watch the sound level (section 1) and visible watermarks of other platforms.

## 3. Writing the review

Per video:
1. One-line verdict.
2. **Ölçülenler** (measured): numbers with timestamps.
3. **Gözlemler** (judgement): visual and stylistic points, labelled as opinion where they are taste.
4. **Öncelikli düzeltmeler**: max 5, ordered by impact, each actionable ("0:03 alkış klibinin sesini 20 dB kıs").
Then, across videos: recurring patterns (these are what the team's house style should fix once).

## 4. Why these numbers

- **−14 LUFS / −1 dBTP**: the widely used target for short-form platforms; platforms may turn louder content down, while quiet content stays quiet next to louder videos. Not an official Meta specification.
- **Narration vs background thresholds** differ because narration naturally varies by 3–4 dB between phrases, while a background change of 3 dB at a cut is clearly audible.
- **Click threshold**: a hard edit in a test signal scored 23.5 dB; 98 real cuts in four edited Reels with continuous audio scored at most 16.3 dB. Threshold 20 dB.
- **Cut detection** uses local peaks of FFmpeg's scene score, because cuts between similar-looking shots score only 0.15–0.4 while fast camera moves score that high continuously.
