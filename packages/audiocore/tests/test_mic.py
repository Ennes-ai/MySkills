"""SilenceDetector tests: synthetic 50 ms blocks, no microphone needed."""

import numpy as np
import pytest

from audiocore.mic import BLOCK_S, SilenceDetector

SR = 16_000
N = int(BLOCK_S * SR)


def noise(amp=0.001):
    return (np.random.default_rng(0).standard_normal(N) * amp).astype(np.float32)


def speech(amp=0.1):
    t = np.arange(N) / SR
    return (amp * np.sin(2 * np.pi * 150 * t)).astype(np.float32)


def run(det, blocks):
    for i, b in enumerate(blocks):
        if det.feed(b):
            return i + 1
    return None


def test_stops_after_speech_then_silence():
    det = SilenceDetector(silence_s=1.0)
    blocks = [noise()] * 10 + [speech()] * 20 + [noise()] * 40  # 0.5 s, 1 s speech, 2 s quiet
    n = run(det, blocks)
    assert det.reason == "silence"
    assert n * BLOCK_S == pytest.approx(2.5)  # stops 1 s after speech ends


def test_short_pause_inside_speech_does_not_stop():
    det = SilenceDetector(silence_s=1.0)
    blocks = [noise()] * 10 + [speech()] * 10 + [noise()] * 10 + [speech()] * 10 + [noise()] * 30
    run(det, blocks)
    assert det.reason == "silence"
    assert det.speech_s == pytest.approx(1.0)


def test_times_out_when_nobody_speaks():
    det = SilenceDetector(start_timeout_s=2.0)
    run(det, [noise()] * 100)
    assert det.reason == "no_speech"


def test_click_is_not_speech():
    det = SilenceDetector(start_timeout_s=2.0)
    run(det, [noise()] * 10 + [speech()] * 2 + [noise()] * 100)  # 0.1 s click
    assert det.reason == "no_speech"


def test_scattered_clicks_do_not_add_up_to_speech():
    # Real failure: in a very quiet room, keyboard clicks summed to "0.3 s of
    # speech", recording started, then stopped before the user said anything.
    det = SilenceDetector(start_timeout_s=3.0)
    blocks = [noise()] * 10 + ([speech()] * 2 + [noise()] * 4) * 12  # 4.1 s > timeout
    run(det, blocks)
    assert det.reason == "no_speech"


def test_very_quiet_room_click_below_floor_is_ignored():
    det = SilenceDetector(start_timeout_s=2.0)
    run(det, [noise(0.00003)] * 10 + [noise(0.0005)] * 100)  # -90 dB room, -66 dB rustle
    assert det.reason == "no_speech"


def test_quiet_speaker_is_still_detected():
    det = SilenceDetector(silence_s=1.0)
    run(det, [noise(0.00003)] * 10 + [speech(0.008)] * 20 + [noise(0.00003)] * 40)  # ~-45 dBFS voice
    assert det.reason == "silence"


def test_limit_waits_for_a_pause_instead_of_cutting_a_word():
    # Real failure: a 90 s hard limit cut the speaker mid-sentence.
    det = SilenceDetector(max_s=3.0)
    blocks = [noise()] * 10 + [speech()] * 70 + [noise()] * 20  # speaks until 4.0 s, then pauses
    n = run(det, blocks)
    assert det.reason == "max_duration"
    assert n * BLOCK_S == pytest.approx(4.0 + 0.4)  # past the limit, ended at the pause


def test_hard_limit_if_speaker_never_pauses():
    det = SilenceDetector(max_s=3.0, hard_extra_s=2.0)
    n = run(det, [noise()] * 10 + [speech()] * 200)
    assert det.reason == "hard_limit"
    assert n * BLOCK_S == pytest.approx(5.0)
