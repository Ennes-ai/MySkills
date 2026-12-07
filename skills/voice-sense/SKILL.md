---
name: voice-sense
description: Hears how the user speaks, not just what. Records the microphone (or reads an audio/video file) and reports per-word loudness relative to the user's normal voice, shouting, whispering, pitch, intonation, speech rate and pauses. Use when the user asks Claude to listen to them, hear their voice or tone, check if they are shouting/whispering/excited, says "sesimi dinle", "beni dinle", "nasıl konuşuyorum", or invokes /voice-sense. Also use to analyse the voice in a recording they share.
license: MIT
compatibility: Needs Python with the audiocore package (MySkills repo, packages/audiocore), FFmpeg, and a microphone for live listening. Runs fully offline after the first model download.
metadata:
  version: "0.1.0"
  repo: "https://github.com/Ennes-ai/MySkills"
---

# voice-sense

Speech-to-text loses everything about *how* something was said. This skill measures it: the script records or loads audio, transcribes it with word timings, and reports each word's loudness and pitch relative to the user's own normal voice. You read the report and interpret it together with the words.

Run every command as:

```
python "${CLAUDE_SKILL_DIR}/scripts/voice.py" <command> [options]
```

Use a timeout of at least 180 seconds: recording waits for the user, and the first transcription loads a ~1.6 GB model.

## Workflow

1. **Check setup** (once per session): `status`.
   - `audiocore: NOT INSTALLED` → show the user the install steps printed by any command, stop.
   - `baseline: none` → offer calibration (step 2) before judging "louder than usual". You can still listen without it; contrasts *within* a clip remain valid.
2. **Calibrate** (once per microphone): tell the user in the same message as the command: "Bip sesinden sonra ~20 saniye normal sesinle konuş, bitince sus." Then run `calibrate --lang tr`.
3. **Listen**: in the same message as the command, tell the user to speak after the beep (they cannot see anything while it records; a second beep marks the end). Run `listen --lang tr`. Recording stops after 2.5 s of silence (`--silence` to change). `--max` (default 180 s) is a soft limit: after it, recording ends at the next short pause, never mid-word. Don't lower it for a user who is thinking aloud. Add `--plot` when the user wants to see the curve or for coaching.
4. **Analyse a file** the user shares: `analyze "<path>" --lang tr`. Works on video files too. If someone other than the user speaks in it, add `--no-baseline` (also on `viz`); a clearly different voice is detected anyway (see below).
5. **Respond to the content and the delivery together** (see Interpreting). Quote the specific words and numbers that support what you say.

Use `--lang tr` for Turkish speakers, `--lang en` for English; omit it to auto-detect (less reliable on short clips). Add names Whisper might mishear with `--vocab Claude Unity <name>`.

## Reading the report

```
[ses analizi · 26.8 s · referans: kayıtlı profil (-37.6 dBFS, 115 Hz)]
metin: "... bunun için gerçekten ... Claude diye ..."
kelime               zaman    Δ dB    Δ st  şekil     label
için           11.34-11.64   +16.2   +14.6  düşen     BAĞIRMA, tiz
Claude         20.74-21.32   +15.3    -2.4  düz       BAĞIRMA
olacak         19.82-20.18   -11.5       —  düz       fısıltı
genel: ... · hız 5.4 hece/sn ×1.00 normal · ifade: canlı (σ 4.4 st)
```

- **Δ dB**: loudness vs the user's normal voice. +6 clearly louder, +10 twice as loud, +12 or more is shouting; negative values are quieter.
- **Δ st**: pitch vs normal, in semitones. Excitement and shouting raise pitch; ±3 st is clearly audible.
- **şekil**: intonation across the word: yükselen (rising: question, surprise), düşen (falling: statement, finality), düz.
- **—** in the pitch column means no voice vibration was found. Quiet + no pitch = whisper.
- **genel**: overall loudness, LUFS, pitch, speech rate (×1.00 = the user's normal rate) and expressiveness (dümdüz < 2 st < normal < 4 st < canlı).
- **referans: bu kayıt** means no baseline: judge only contrasts inside the clip, not "louder than usual".
- **not: kayıtlı profil kullanılmadı** means the clip's median pitch is more than 7 semitones from the saved profile (e.g. 251 Hz vs 109 Hz): almost certainly a different speaker, so the clip was compared with itself. Say it is another speaker's voice; do not describe their delivery as "louder/higher than usual".

### Emotion hints

Off by default. With `--emotion` (needs FunASR), the report ends with a `duygu ipuçları` block: one line per phrase with the voice model's top guesses (emotion2vec+) and the phrase's acoustic energy. Use it only when the user asks for it or speaks English; for Turkish, the word table plus the words are more reliable (see [references/interpretation.md](references/interpretation.md), section 6).

```
  7.6- 13.1s  ajanım için kaydediyorum, becerim i…  model: mutlu 0.80, sinirli 0.14   enerji: yüksek (+6.8 dB, +4.6 st)
 20.7- 23.6s  Claude diye gördüğüm zaman beni anl…  model: sinirli 0.89, iğrenme 0.05 enerji: normal (+5.0 dB, -1.1 st)
```

Treat the model column as a weak hint, never as a verdict: on Turkish speech it is often wrong *with high scores* (the second line above was a happy sentence). Trust a reading only when model, energy and words agree. It adds ~15 s.

### Graphs

`listen --viz` (or `viz [session|file]` afterwards) draws five named graphs into the session's `graphs/` folder, PNG + offline HTML, and prints the numbers behind each: **1 Ses Barkodu** (per-word bars), **2 Ses Yörüngesi** (R³ curve t × ΔL × ΔP), **3 Ses Dağları** (spectrogram surface, level curves, harmonics), **4 Ses Parmak İzi** (density of ΔL × ΔP, highest-density contours, correlation, principal axes), **5 Ses Uçuşu R⁴** (ΔL × ΔP × brightness, time as colour/animation). Graphs 3–5 need the audio: it is kept with `--keep` or `config keep on`. The maths and how to read each: `docs/ses-geometrisi.md` in the MySkills repo. Send the PNGs to the user; mention the HTMLs for rotating.

## Interpreting

The numbers measure **energy**, not emotion. Loud + high pitch + fast can be anger *or* excitement; the words, context and conversation decide which. There is **no reliable acoustic signature** that separates joy from anger: on this skill's author, two tests showed joy raising pitch most and anger raising volume most, and a third showed the opposite (acted anger at +19 dB *and* +13.5 st; joy at +15 dB with only +3 st). Read [references/interpretation.md](references/interpretation.md) before drawing emotional conclusions.

- State what you measured, then your reading, with appropriate confidence: "'Claude' kelimesinde normalinden 15 dB yüksek bağırdın, cümlenin geri kalanı sakin. Dikkatimi çekmek istedin galiba."
- Never claim certainty about feelings from audio alone.
- If the user shouts in frustration, acknowledge it briefly and focus on fixing the problem; do not lecture about tone.

## Privacy

Recordings stay on this machine under `~/.audiocore/sessions/` and the audio is deleted after analysis unless `--keep` is passed. Only the text report reaches the conversation. Never upload recordings or commit them to a repository.

## Troubleshooting

- `error: the audiocore package is not installed` → `pip install -e "packages/audiocore[all]"` from the MySkills repo, then `voice.py setup --python <venv python path>` if it is in a virtualenv.
- `no speech heard` or `baseline NOT saved` → run `meter` while the user counts aloud: it lists input devices and prints the level every 0.5 s. Speech should read around -50 to -20 dBFS; ~-90 throughout means muted or blocked by Windows microphone privacy settings.
- Cues: a rising two-note sound means "start talking", a falling one means "recording stopped". If the user cannot hear them, tell them to start talking as soon as the command runs.
- Slow first run (~20 s): model loading. A GPU is used automatically when available.
