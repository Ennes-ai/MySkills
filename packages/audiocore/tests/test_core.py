"""Tests with synthetic signals whose true values are known in advance."""

import numpy as np
import pytest

from audiocore.analysis import analyze, count_syllables
from audiocore.baseline import Baseline
from audiocore.labels import loudness_label
from audiocore.loudness import frame_db, speech_segments
from audiocore.pitch import semitones, track_pitch
from audiocore.transcribe import Word

SR = 16_000


def tone(freq, amp, dur, sr=SR):
    t = np.arange(int(dur * sr)) / sr
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def silence(dur, sr=SR):
    return np.zeros(int(dur * sr), dtype=np.float32)


def test_sine_level_matches_theory():
    # RMS of a sine with amplitude A is A/sqrt(2) -> 20*log10(0.5/sqrt(2)) = -9.03 dBFS
    times, db = frame_db(tone(220, 0.5, 1.0), SR)
    assert np.median(db[10:-10]) == pytest.approx(-9.03, abs=0.1)


def test_double_amplitude_is_plus_six_db():
    _, a = frame_db(tone(220, 0.1, 1.0), SR)
    _, b = frame_db(tone(220, 0.2, 1.0), SR)
    assert np.median(b) - np.median(a) == pytest.approx(6.02, abs=0.1)


def test_pitch_tracks_known_frequency():
    _, f0 = track_pitch(tone(200, 0.3, 1.0), SR)
    assert np.nanmedian(f0) == pytest.approx(200, rel=0.02)


def test_semitones_octave_is_twelve():
    assert semitones(440.0, 220.0) == pytest.approx(12.0)


def test_speech_segments_find_tones_between_silences():
    y = np.concatenate([silence(0.5), tone(200, 0.3, 0.6), silence(0.6), tone(200, 0.3, 0.6), silence(0.5)])
    times, db = frame_db(y, SR)
    segs = speech_segments(times, db)
    assert len(segs) == 2
    assert segs[0][0] == pytest.approx(0.5, abs=0.05)
    assert segs[1][0] == pytest.approx(1.7, abs=0.05)


def test_shouted_word_is_detected_against_baseline():
    # Three "words": normal, +14 dB louder and higher, normal.
    y = np.concatenate([
        silence(0.3), tone(150, 0.05, 0.5), silence(0.3),
        tone(250, 0.25, 0.5), silence(0.3),  # 0.25/0.05 = 5x = +14 dB, ~+8.8 semitones
        tone(150, 0.05, 0.5), silence(0.3),
    ])
    words = [Word("bir", 0.3, 0.8, 1.0), Word("CLAUDE", 1.1, 1.6, 1.0), Word("iki", 1.9, 2.4, 1.0)]
    base = Baseline(level_db=float(20 * np.log10(0.05 / np.sqrt(2))), pitch_hz=150.0, rate_sps=None)
    a = analyze(y, SR, words=words, language="tr", baseline=base)

    shout = a.units[1]
    assert shout.delta_db == pytest.approx(14.0, abs=0.5)
    assert shout.loudness == "shout"
    assert shout.pitch == "high"
    assert a.units[0].loudness == "normal"
    assert a.units[2].loudness == "normal"


def test_word_span_with_leading_silence_is_not_quiet():
    # Speech recognisers often start a word early, inside the preceding pause.
    # The word's level must come from its speech frames, not the silence.
    y = np.concatenate([tone(150, 0.05, 0.5), silence(0.6), tone(150, 0.05, 0.25), silence(0.3)])
    words = [Word("first", 0.0, 0.5, 1.0), Word("the", 0.6, 1.35, 1.0)]  # 0.5 s silence + 0.25 s speech
    base = Baseline(level_db=float(20 * np.log10(0.05 / np.sqrt(2))), pitch_hz=150.0, rate_sps=None)
    a = analyze(y, SR, words=words, baseline=base)
    assert a.units[1].delta_db == pytest.approx(0.0, abs=1.0)
    assert a.units[1].loudness == "normal"


def test_self_baseline_without_profile():
    y = np.concatenate([silence(0.3), tone(150, 0.05, 0.5), silence(0.3), tone(150, 0.05, 0.5), silence(0.3)])
    a = analyze(y, SR)
    assert a.baseline.source == "self"
    assert a.unit_kind == "segment"
    assert all(u.loudness == "normal" for u in a.units)


def test_other_speaker_falls_back_to_self_baseline():
    # Profile recorded by a ~110 Hz voice; the clip is a ~250 Hz voice at the
    # profile's level. Against the profile every word would read as "very high".
    y = np.concatenate([silence(0.3), tone(250, 0.05, 0.5), silence(0.3), tone(250, 0.05, 0.5), silence(0.3)])
    base = Baseline(level_db=-40.0, pitch_hz=110.0, rate_sps=None)
    a = analyze(y, SR, baseline=base)
    assert a.baseline.source == "self"
    assert a.baseline_rejected["diff_st"] == pytest.approx(14.2, abs=0.5)
    assert all(u.loudness == "normal" and u.pitch == "normal" for u in a.units)
    from audiocore.report import to_text
    assert "kayıtlı profil kullanılmadı" in to_text(a)
    # The check can be switched off.
    assert analyze(y, SR, baseline=base, baseline_max_st=None).baseline.source == "profile"


@pytest.mark.parametrize("delta,label", [(-15, "whisper"), (-7, "quiet"), (0, "normal"),
                                         (6, "emphasis"), (10, "loud"), (14, "shout")])
def test_loudness_bands(delta, label):
    assert loudness_label(delta) == label


def test_quiet_unvoiced_word_is_whisper():
    # -6 dB alone is only "quiet"; without pitch it is a whisper.
    assert loudness_label(-6.0, voiced=False) == "whisper"
    assert loudness_label(-6.0, voiced=True) == "quiet"
    assert loudness_label(0.0, voiced=False) == "normal"  # e.g. "ş", "s" sounds


def test_pitch_in_silence_is_masked():
    from audiocore.pitch import mask_silence
    frame_times = np.arange(10) * 0.01
    active = np.array([True] * 5 + [False] * 5)
    f0 = np.full(10, 65.0)  # pYIN stuck at FMIN on background noise
    out = mask_silence(f0, frame_times, frame_times, active)
    assert np.isfinite(out[:5]).all() and np.isnan(out[5:]).all()


def test_turkish_syllables_are_vowels():
    assert count_syllables("merhaba", "tr") == 3
    assert count_syllables("saat", "tr") == 2  # sa-at: two vowels, two syllables
