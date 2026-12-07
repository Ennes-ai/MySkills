"""Cut picking and review rules, no video files needed."""

import numpy as np
import pytest

from audiocore.review import CutCheck, click_at
from audiocore.video import pick_cuts

FPS = 30


def scores_with(spikes, base=0.02, n=300, motion=None):
    s = np.full(n, base)
    if motion:
        a, b, level = motion
        s[a:b] = level
    for i, v in spikes.items():
        s[i] = v
    return np.arange(n) / FPS, s


def test_low_score_cut_between_similar_shots_is_found():
    t, s = scores_with({90: 0.18})  # 0.18 would be missed by a fixed 0.3 threshold
    assert pick_cuts(t, s) == [pytest.approx(3.0)]


def test_sustained_camera_motion_is_not_a_cut():
    t, s = scores_with({}, motion=(60, 150, 0.25))  # 3 s of fast camera movement
    assert pick_cuts(t, s) == []


def test_cut_during_motion_still_found_if_it_spikes():
    t, s = scores_with({100: 0.9}, motion=(60, 150, 0.15))
    assert pick_cuts(t, s) == [pytest.approx(100 / FPS, abs=0.002)]  # times rounded to ms


def test_two_frame_burst_counts_once():
    t, s = scores_with({90: 0.30, 91: 0.35})
    assert pick_cuts(t, s) == [pytest.approx(91 / FPS, abs=0.002)]


def test_picture_cut_inside_word_with_continuous_sound_is_fine():
    # Voice-over keeps going while the picture cuts: not a sound problem.
    c = CutCheck(t=1.0, speech_jump_db=0.8, bg_jump_db=0.5, mid_word="kullanarak", click=False)
    assert c.issues == []


def test_normal_narration_variation_is_not_flagged():
    # Sentence ends are a few dB quieter than emphasised words: natural.
    assert CutCheck(1.0, speech_jump_db=-4.5, bg_jump_db=None, mid_word=None, click=False).issues == []
    assert CutCheck(1.0, speech_jump_db=9.0, bg_jump_db=None, mid_word=None,
                    click=False).issues == ["jump_strong"]


def test_cut_where_sound_changes_is_flagged():
    # Background jumps (e.g. cut to a meme clip) and the cut chops a word.
    c = CutCheck(t=1.0, speech_jump_db=1.0, bg_jump_db=9.0, mid_word="Biz", click=False)
    assert c.issues == ["jump_strong", "mid_word"]
    assert c.jump_db == 9.0


SR = 16_000


def _sine(freq, dur, amp=0.3, phase=0.0):
    t = np.arange(int(dur * SR)) / SR
    return amp * np.sin(2 * np.pi * freq * t + phase)


def test_hard_edit_discontinuity_is_a_click():
    # Two sine pieces joined with a quarter-period phase jump: the first ends
    # at 0, the second starts at its peak, so the waveform steps instantly.
    y = np.concatenate([_sine(200, 0.5), _sine(200, 0.5, phase=np.pi / 2)])
    assert click_at(y, SR, 0.5)


def test_smooth_speech_like_onset_is_not_a_click():
    # Silence, then a tone that fades in over 25 ms (like a vowel onset).
    tone = _sine(200, 0.5)
    tone[: int(0.025 * SR)] *= np.linspace(0, 1, int(0.025 * SR))
    y = np.concatenate([np.zeros(int(0.5 * SR)), tone])
    assert not click_at(y, SR, 0.5)


def test_continuous_tone_is_not_a_click():
    assert not click_at(_sine(200, 1.0), SR, 0.5)


def test_click_marks_audio_edit():
    c = CutCheck(t=1.0, speech_jump_db=None, bg_jump_db=None, mid_word="ve", click=True)
    assert c.issues == ["mid_word", "click"]


def _noise_frames(n=20, h=80, w=45, seed=0):
    rng = np.random.default_rng(seed)
    return rng.integers(30, 220, size=(n, h, w)).astype(np.uint8)


def test_full_frame_footage_is_not_a_screen_recording():
    from audiocore.video import content_layout
    assert content_layout(_noise_frames())["kind"] == "full"


def test_frozen_app_ui_around_preview_is_framed():
    from audiocore.video import content_layout
    f = _noise_frames()
    f[:, :14, :] = 40           # top toolbar: grey, never changes
    f[:, 60:66, :] = 55         # a fixed button row under the preview
    lay = content_layout(f)
    assert lay["kind"] == "framed" and lay["frozen"] >= 0.2


def test_black_bars_are_letterbox_not_screen_recording():
    from audiocore.video import content_layout
    f = _noise_frames()
    f[:, :10, :] = 0
    f[:, -10:, :] = 0
    lay = content_layout(f)
    assert lay["kind"] == "letterbox" and lay["bars"] == pytest.approx(0.25, abs=0.02)
