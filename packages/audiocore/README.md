# audiocore

Turns a speech recording into numbers an AI agent can read: **per-word loudness, pitch, intonation, speech rate and pauses**, relative to the speaker's own normal voice.

It is the shared "ear" of the [voice-sense](../../skills) and [reels-editor](../../skills) skills. It measures; the agent interprets.

Real output (excerpt) on a test clip: a synthetic voice says a sentence, then "Claude!" made exactly **+12 dB** louder (Whisper heard it as "Clawed"):

```
[ses analizi · 7.7 s · referans: kayıtlı profil (-28.6 dBFS, 174 Hz)]
metin: "Okay, now look at this part of the level. Clawed. The jump is broken again."
kelime               zaman    Δ dB    Δ st  şekil     label
look            1.12- 1.38    +0.3    +3.3  yükselen  normal, tiz
Clawed.         3.78- 4.34   +12.6    -0.3  düşen     BAĞIRMA
jump            5.66- 5.90    +1.7    +4.4  yükselen  normal, tiz
genel: +0.6 dB referansa göre · -28.5 LUFS · perde +0.6 st · hız 5.2 hece/sn ×0.91 normal · ifade: normal (σ 2.7 st)
zirveler: "Clawed." 3.78s +12.6 dB (BAĞIRMA)
duraklamalar: 0.53-0.94s, 2.62-3.89s, 4.33-5.60s
```

Each run writes three files: `.report.txt` (above, for the agent), `.report.json` (all numbers) and `.plot.png` (loudness and pitch curves with words marked).

## Install

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e "packages/audiocore[all]"
# NVIDIA GPU (optional, much faster transcription):
.\.venv\Scripts\python.exe -m pip install -e "packages/audiocore[gpu]"
# Emotion hints (optional, ~3 GB). On NVIDIA, install CUDA torch first:
.\.venv\Scripts\python.exe -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu128
.\.venv\Scripts\python.exe -m pip install -e "packages/audiocore[emotion]"
```

Needs [FFmpeg](https://ffmpeg.org) on `PATH` for video files. The Whisper model (~1.6 GB) downloads on first run.

## Use

```powershell
# 1. Once: record ~20-30 s of yourself talking normally, save it as your baseline
audiocore baseline normal.wav --lang tr

# 2. Analyse any recording or video against that baseline
audiocore analyze clip.wav --lang tr --out out/
```

Options: `--vocab Claude Unity Sude` (names to help recognition; default `Claude AI skill`, which fixed Turkish speech hearing "Claude" as "Cloud"), `--no-transcribe` (energy segments only, no Whisper), `--no-baseline` (compare the clip with itself), `--device cpu|cuda|auto`, `--model small` (faster, less accurate), `--report-lang en`.

## How it measures

| Measure | Method | Why |
|---|---|---|
| Loudness | RMS level in 25 ms frames (dBFS); a word's level = 90th percentile of its *speech* frames | Robust to imprecise word boundaries |
| Whisper | Quiet word with no pitch at all | Whispering has no vocal-fold vibration |
| Relative loudness | Δ dB vs the speaker's baseline | Microphones give dBFS, not real-world dB SPL; relative values work on any mic |
| Pitch | librosa pYIN, 65–600 Hz, in semitones vs baseline | Semitones match how pitch changes are heard |
| Intonation | Pitch slope across each word | Rising (question, surprise) vs falling (statement) |
| Expressiveness | Std. deviation of pitch (semitones) | Monotone (< 2 st) vs lively (> 4 st) delivery |
| Speech rate | Syllables per second while speaking (Turkish: one vowel = one syllable) | Hurried vs calm |
| Integrated loudness | ITU BS.1770 LUFS (pyloudnorm) | What Instagram/YouTube normalise to |
| Words | faster-whisper word timestamps, GPU with CPU fallback | Local, MIT licensed |

Label thresholds (whisper / quiet / normal / emphasis / loud / shout) are in [`labels.py`](src/audiocore/labels.py) and are starting points to be tuned on real recordings.

## Video review (`audiocore.review`)

Used by the reels-editor skill. Measures, for an edited short video: integrated loudness and true peak (FFmpeg EBU R128), cuts (local peaks of FFmpeg's scene score), narration and background level jumps across each cut (each side limited to its own shot), hard audio edits (sample-step click detector), shots far louder/quieter than typical, voice-vs-background margin, tempo and cut-to-beat offsets (librosa), and a frame sheet with one frame per spoken phrase for visual checking.

## Cut points (`audiocore.cutpoints`)

Finds inaudible cut points in narration (pauses from audio energy, scored by pause length, silence depth and punctuation), long pauses to tighten, and filler words; renders a tightened preview with 30 ms fades. Used by `reels.py cuts`.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest packages/audiocore/tests
```

The tests use synthetic tones whose true level and pitch are known (e.g. doubling amplitude must read +6.02 dB, a 200 Hz tone must read 200 Hz).

## Limitations (v0.1)

- Loudness/pitch/rate describe *energy*, not whether it is anger or joy. The optional emotion layer (`--emotion`, emotion2vec+ large) adds per-phrase category hints, but on Turkish speech it is often confidently wrong (a shouted name → "angry 0.89", "çok heyecanlıyım" → "sad 0.99"; 1 of 12 acted phrases right in a live test). Treat it as a hint to be combined with the words. voice-sense leaves it off unless `--emotion` is passed.
- Whisper word timings can be off by a fraction of a second. Tested on one real Turkish recording (26 s): normal speech, an excited burst, a whispered phrase and a shouted "Claude" were all labelled as expected.
- A short word whose vowels the pitch tracker misses can be labelled "whisper" by mistake.
- First run is slow (~20 s) while models load.
