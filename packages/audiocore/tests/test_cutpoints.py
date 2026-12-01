"""Cut points from narration: scoring, tightening, timecodes, fillers."""

import numpy as np
import pytest

from audiocore.cutpoints import (KEEP_AFTER_S, KEEP_BEFORE_S, keep_intervals, plan_cuts, score_cut,
                                 tighten_interval, timecode)
from audiocore.transcribe import Word

SR = 16_000


def tone(dur, amp=0.1):
    t = np.arange(int(dur * SR)) / SR
    return (amp * np.sin(2 * np.pi * 150 * t)).astype(np.float32)


def quiet(dur):
    return np.zeros(int(dur * SR), dtype=np.float32)


def test_sentence_end_with_long_pause_beats_short_gap():
    assert score_cut(0.5, 30, ".") > score_cut(0.5, 30, ",") > score_cut(0.5, 30, "")
    assert score_cut(0.5, 30, "") > score_cut(0.08, 30, "")
    assert score_cut(0.5, 30, ".") == pytest.approx(1.0)


def test_tightening_keeps_breathing_room():
    assert tighten_interval(1.0, 1.5) is None  # 0.5 s: fine for Reels
    a, b = tighten_interval(1.0, 3.0)
    assert a == pytest.approx(1.0 + KEEP_AFTER_S)
    assert b == pytest.approx(3.0 - KEEP_BEFORE_S)


def test_keep_intervals_are_the_complement():
    keep = keep_intervals(10.0, [(2.0, 3.0), (6.0, 7.5)])
    assert keep == [(0.0, 2.0), (3.0, 6.0), (7.5, 10.0)]
    assert sum(b - a for a, b in keep) == pytest.approx(10.0 - 2.5)


def test_timecode_format():
    assert timecode(0) == "00:00:00:00"
    assert timecode(12.5, fps=30) == "00:00:12:15"
    assert timecode(3725.0, fps=30) == "01:02:05:00"


def test_cut_lands_in_the_quiet_gap_not_in_a_word():
    # "bir" 0-0.5 s, 0.8 s silence, "iki." 1.3-1.8, 2 s silence, "üç" 3.8-4.3
    y = np.concatenate([tone(0.5), quiet(0.8), tone(0.5), quiet(2.0), tone(0.5)])
    words = [Word("bir", 0.0, 0.5, 1.0), Word("iki.", 1.3, 1.8, 1.0), Word("üç", 3.8, 4.3, 1.0)]
    plan = plan_cuts(y, SR, words, language="tr")
    assert len(plan.cuts) == 2
    for c in plan.cuts:
        assert c.gap_start <= c.t <= c.gap_end
    assert plan.cuts[1].punct == "." and plan.cuts[1].strength == "strong"
    # Both pauses are longer than 0.6 s, so both are tightened.
    assert len(plan.trims) == 2
    # Pause edges come from 10 ms energy frames, so allow a couple of frames.
    assert plan.saved_s == pytest.approx((0.8 - 0.25) + (2.0 - 0.25), abs=0.06)


def test_pause_found_even_when_word_timings_cover_it():
    # Real failure: the recogniser stretched a word over a 5 s pause, so word
    # timestamps showed no gap. The energy shows it.
    y = np.concatenate([tone(0.5), quiet(2.0), tone(0.5)])
    words = [Word("uzun", 0.0, 2.3, 1.0), Word("sonra", 2.5, 3.0, 1.0)]  # "uzun" wrongly ends at 2.3
    plan = plan_cuts(y, SR, words, language="tr")
    assert any(c.gap_end - c.gap_start > 1.5 for c in plan.cuts)
    assert plan.saved_s > 1.5


def test_breath_inside_a_pause_gives_one_candidate():
    # 100 ms of breath noise (~ -40 dBFS) in the middle of a 0.9 s pause.
    breath = (0.01 * np.random.default_rng(1).standard_normal(int(0.1 * SR))).astype(np.float32)
    y = np.concatenate([tone(0.5), quiet(0.4), breath, quiet(0.4), tone(0.5)])
    words = [Word("bir.", 0.0, 0.5, 1.0), Word("iki", 1.4, 1.9, 1.0)]
    plan = plan_cuts(y, SR, words, language="tr")
    assert len(plan.cuts) == 1
    assert plan.cuts[0].after == "iki"


def test_leading_and_trailing_silence_trimmed():
    y = np.concatenate([quiet(1.0), tone(0.5), quiet(3.0)])
    words = [Word("tek", 1.0, 1.5, 1.0)]
    plan = plan_cuts(y, SR, words, language="tr")
    assert plan.trims[0].start == 0.0 and plan.trims[0].end == pytest.approx(0.85)
    assert plan.trims[-1].start == pytest.approx(1.65) and plan.trims[-1].end == pytest.approx(4.5)


def test_stop_consonant_silence_inside_word_is_not_a_cut():
    # "kapak": ~80 ms of closure silence in the middle of one word.
    y = np.concatenate([tone(0.3), quiet(0.08), tone(0.3)])
    words = [Word("kapak", 0.0, 0.68, 1.0)]
    assert plan_cuts(y, SR, words, language="tr").cuts == []


def test_fillers_found_and_isolation():
    y = np.concatenate([tone(0.4), quiet(0.3), tone(0.3), tone(0.4)])
    words = [Word("Şey,", 0.0, 0.4, 1.0), Word("yani", 0.7, 1.0, 1.0), Word("oyun", 1.0, 1.4, 1.0)]
    plan = plan_cuts(y, SR, words, language="tr")
    assert [f.word for f in plan.fillers] == ["Şey,", "yani"]
    assert plan.fillers[0].isolated  # 0.3 s pause after it
    assert plan.fillers[1].isolated  # 0.3 s pause before it
