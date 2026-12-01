# Interpreting voice measurements

## Contents
1. What the numbers can and cannot tell you
2. Patterns and likely readings
3. Distinguishing anger from excitement
4. Common false signals
5. Thresholds reference
6. The emotion model: how far to trust it

## 1. What the numbers can and cannot tell you

| Reliable from audio | Not reliable from audio alone |
|---|---|
| Louder / quieter than usual, shouting, whispering | Whether loudness is anger, joy or just distance from the mic |
| Raised or lowered pitch, rising/falling intonation | Sarcasm, irony |
| Fast / slow speech, pauses, hesitation | Positive vs negative feeling (valence) |
| Energy level (arousal): calm ↔ agitated | Specific emotions without the words |

Research on speech emotion recognition consistently finds arousal (energy) easy to read from acoustics, and valence (positive/negative) hard. Combine the acoustics with the words.

## 2. Patterns and likely readings

| Pattern | Likely reading | Check with words |
|---|---|---|
| One word +10 dB or more, rest normal | Calling for attention, emphasis on that word | Is it a name ("Claude!") or a key term? |
| Whole clip +6 dB or more vs baseline, pitch up, fast | High arousal: excitement, urgency or anger | Positive words → excitement; complaints → frustration |
| Burst of loud + high-pitch words mid-sentence, then normal | Spike of excitement or emphasis | Often enthusiasm ("gerçekten çok heyecanlıyım") |
| Quiet, no pitch | Whisper: secret, aside, playful, or not wanting to be overheard | |
| Quiet, low pitch, slow, long pauses | Low energy: tired, sad, hesitant, thinking | |
| Rising intonation at the end | Question or uncertainty, even if the text has no "?" | |
| Monotone (σ < 2 st), normal level | Reading, bored, or very calm | |
| Lively (σ > 4 st) | Animated, engaged storytelling | |

## 3. Distinguishing anger from excitement

Both are loud, high-pitched and fast. Use:
- **Which one rose more, pitch or volume.** In an acted test (one Turkish male speaker, same session, vs his calibrated baseline):

  | Emotion | Loudness Δ dB | Pitch Δ st | Other |
  |---|---|---|---|
  | Joy / enthusiasm | +5 to +12 | **+10 to +14** | voice "thins out" |
  | Anger / annoyance ("yeter artık") | **+12 to +14** | +2 to +7 | voice "hardens" |
  | Surprise ("Oha") | ~+11 | +9 to +12, **rising** | sudden onset |
  | Tiredness ("yordu usta") | mixed | falling word ends | slow, long pauses, sighs ("Ufff" at −17 dB, no pitch) |

  **A third test reversed it**: acted anger ("salak mısın", "çok saçma") reached +19 dB *and* +13.5 st, while joy ("gerçekten çok güzel işler başarıyoruz") was +15 dB with only +2.5 to +4 st. So pitch-vs-volume is **not** a usable rule, even for one speaker. Use the words and the context; the acoustics only tell you how much energy there is.
- **Words**: complaints, negations, swearing vs praise, plans, "çok güzel".
- **Intonation**: anger often has falling, clipped words; excitement more rising contours and laughter.
- **Context**: what just happened in the conversation (a failed build vs a working feature).
- If still unclear, say both are possible and ask, or respond in a way that fits both.

## 4. Common false signals

- **Mic distance**: leaning in reads as louder, turning away as quieter. Sudden whole-clip shifts with normal pitch are often distance, not emotion.
- **Short function words** (ve, bu, için, ile) are naturally quieter; ignore −3 to −5 dB on them.
- **Word boundaries** can be off by ~0.2 s; a loud neighbour can leak into a short word.
- **Unvoiced consonants**: very short words may show no pitch and be mislabelled "fısıltı". Trust whispers only when several consecutive words agree.
- **No baseline** (`referans: bu kayıt`): overall delta is ~0 by definition. Only compare words with each other.
- **Different microphone than the baseline**: levels shift. Recalibrate after changing mic or gain.

## 5. Thresholds reference

| Δ dB vs baseline | Label |
|---|---|
| < −12 (or ≤ −4 without pitch) | fısıltı / whisper |
| −12 to −5 | kısık / quiet |
| −5 to +4 | normal |
| +4 to +8 | vurgu / emphasis |
| +8 to +12 | yüksek / loud |
| ≥ +12 | BAĞIRMA / SHOUT |

Pitch: ±3 semitones → tiz/pes (high/low). Word slope ±2 st → rising/falling. Rate ×1.25 → fast, ×0.80 → slow. Defined in `audiocore/labels.py`.

## 6. The emotion model: how far to trust it

emotion2vec+ large classifies each 1-6 s phrase into angry, disgusted, fearful, happy, neutral, other, sad, surprised. Measured on a real 27 s Turkish recording of an excited, friendly speaker (8 phrases):

| Phrase (words) | Model said | Truth |
|---|---|---|
| calm introduction | neutral 1.00 | ✅ |
| "...gerçekten o kadar çok heyecanlıyım" | happy 0.80 | ✅ |
| "Çünkü gerçekten çok heyecanlıyım" | **sad 0.99** | ❌ excited |
| "Claude diye gördüğüm zaman beni anlayacak" (name shouted) | **angry 0.89** | ❌ calling out, happy |

A second, live test with deliberately acted emotions (12 phrases) went worse: **1 correct, 2 partly correct.** "Harika, grafikler çok iyi" → disgusted 0.85; "Yok abi yeter artık ya" → fearful 0.99; "İyiyim, teşekkür ederim" (calm) → disgusted 0.97. In the same test, loudness and pitch alone separated the emotions well (section 3). That is why the model is off by default (`--emotion` to enable).

Lessons:
- **Scores are not confidence.** 0.99 can be completely wrong.
- **Shouting pulls it towards "angry"**, regardless of the words.
- It is better at *neutral vs not neutral* than at the specific category.
- Decision rule: model + acoustic energy + words all agree → state the reading. Model disagrees with the words → follow the words, and mention the voice only as energy ("yüksek sesle"). Never tell the user they sound angry/sad/disgusted on the model's word alone.
