"""Phrase chunking and energy labels. No model needed."""

from types import SimpleNamespace as W

from audiocore.emotion import Phrase, phrases_from_units


def words(*spec):
    return [W(text=t, start=s, end=e) for t, s, e in spec]


def test_pause_splits_phrases():
    ws = words(("bir", 0.0, 0.5), ("iki", 0.5, 1.2), ("üç", 1.9, 2.4), ("dört", 2.4, 3.2))
    groups = phrases_from_units(ws, 4.0)
    assert [[w.text for w in g] for _, _, g in groups] == [["bir", "iki"], ["üç", "dört"]]


def test_sentence_end_splits_phrases():
    ws = words(("Merhaba.", 0.0, 1.1), ("Nasılsın", 1.15, 2.3))
    assert len(phrases_from_units(ws, 3.0)) == 2


def test_short_pause_inside_short_phrase_does_not_split():
    ws = words(("ne", 0.0, 0.3), ("haber", 0.7, 1.2))  # 0.4 s gap but phrase < 1 s
    assert len(phrases_from_units(ws, 2.0)) == 1


def test_long_speech_is_capped():
    ws = words(*[(f"w{i}", i * 0.5, i * 0.5 + 0.5) for i in range(20)])  # 10 s, no pauses
    groups = phrases_from_units(ws, 10.0)
    assert all(end - start <= 6.5 for start, end, _ in groups)
    assert len(groups) == 2


def test_short_tail_merged():
    ws = words(("uzun", 0.0, 1.5), ("cümle.", 1.5, 2.0), ("evet", 2.5, 2.8))
    groups = phrases_from_units(ws, 3.0)
    assert len(groups) == 1


def test_energy_labels():
    assert Phrase(0, 1, "", "neutral", {}, delta_db=8.0, pitch_st=0.0).energy == "high"
    assert Phrase(0, 1, "", "neutral", {}, delta_db=1.0, pitch_st=5.0).energy == "high"
    assert Phrase(0, 1, "", "neutral", {}, delta_db=-7.0, pitch_st=0.0).energy == "low"
    assert Phrase(0, 1, "", "neutral", {}, delta_db=0.0, pitch_st=0.0).energy == "normal"
