"""Thai tone-rule evaluator — synthetic syllable tests only.

Every Thai string here is a hand-built canonical paradigm syllable
(consonant + vowel + optional tone mark); no corpus text is used.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import thai_tone_rules as ttr  # noqa: E402

EK = "\u0e48"
THO = "\u0e49"
TRI = "\u0e4a"
CHATTAWA = "\u0e4b"


def test_consonant_class_partition() -> None:
    assert len(ttr.CONSONANT_CLASS) == 44
    assert len(ttr.MID_CONSONANTS) == 9
    assert len(ttr.HIGH_CONSONANTS) == 11
    assert len(ttr.LOW_CONSONANTS) == 24
    assert set(ttr.MID_CONSONANTS) & set(ttr.HIGH_CONSONANTS) == set()
    assert set(ttr.MID_CONSONANTS) & set(ttr.LOW_CONSONANTS) == set()
    assert set(ttr.HIGH_CONSONANTS) & set(ttr.LOW_CONSONANTS) == set()
    assert set(ttr.CONSONANT_CLASS) == set(ttr.CONSONANT_IPA)
    assert ttr.CONSONANT_CLASS["ก"] == "mid"
    assert ttr.CONSONANT_CLASS["ข"] == "high"
    assert ttr.CONSONANT_CLASS["ค"] == "low"
    assert ttr.CONSONANT_CLASS["อ"] == "mid"
    assert ttr.CONSONANT_CLASS["ฮ"] == "low"


def test_compute_tone_full_standard_table() -> None:
    # no mark, live
    assert ttr.compute_tone("mid", None, True, "long") == "mid"
    assert ttr.compute_tone("high", None, True, "long") == "rising"
    assert ttr.compute_tone("low", None, True, "long") == "mid"
    # length is irrelevant on a live syllable
    assert ttr.compute_tone("low", None, True, "short") == "mid"
    # no mark, dead long
    assert ttr.compute_tone("mid", None, False, "long") == "low"
    assert ttr.compute_tone("high", None, False, "long") == "low"
    assert ttr.compute_tone("low", None, False, "long") == "falling"
    # no mark, dead short
    assert ttr.compute_tone("mid", None, False, "short") == "low"
    assert ttr.compute_tone("high", None, False, "short") == "low"
    assert ttr.compute_tone("low", None, False, "short") == "high"
    # mai ek: low / low / falling, on every syllable type
    for live, length in ((True, "long"), (False, "long"), (False, "short")):
        assert ttr.compute_tone("mid", "ek", live, length) == "low"
        assert ttr.compute_tone("high", "ek", live, length) == "low"
        assert ttr.compute_tone("low", "ek", live, length) == "falling"
    # mai tho: falling / falling / high
    for live, length in ((True, "long"), (False, "long"), (False, "short")):
        assert ttr.compute_tone("mid", "tho", live, length) == "falling"
        assert ttr.compute_tone("high", "tho", live, length) == "falling"
        assert ttr.compute_tone("low", "tho", live, length) == "high"
    # mai tri -> high, mai chattawa -> rising, all classes
    for live, length in ((True, "long"), (False, "long"), (False, "short")):
        for cls in ("mid", "high", "low"):
            assert ttr.compute_tone(cls, "tri", live, length) == "high"
            assert ttr.compute_tone(cls, "chattawa", live, length) == "rising"


def test_compute_tone_rejects_unknowns() -> None:
    for bad in ("foo", None, ""):
        try:
            ttr.compute_tone(bad, None, True, "long")
        except ValueError:
            pass
        else:
            raise AssertionError(f"accepted class {bad!r}")
    try:
        ttr.compute_tone("mid", "bogus", True, "long")
    except ValueError:
        pass
    else:
        raise AssertionError("accepted bogus mark")


def test_chao_tone_round_trip() -> None:
    assert ttr.TONE_CHAO["mid"] == "\u02e7"
    assert ttr.TONE_CHAO["low"] == "\u02e8\u02e9"
    assert ttr.TONE_CHAO["falling"] == "\u02e5\u02e9"
    assert ttr.TONE_CHAO["high"] == "\u02e6\u02e5"
    assert ttr.TONE_CHAO["rising"] == "\u02e9\u02e9\u02e6"
    assert len(ttr.CHAO_TONE) == 5
    assert ttr.CHAO_TONE[ttr.TONE_CHAO["falling"]] == "falling"


def test_pure_tone_token() -> None:
    assert ttr.is_pure_tone_token("\u02e7")
    assert ttr.is_pure_tone_token("\u02e8\u02e9")
    assert ttr.is_pure_tone_token("\u02e9\u02e9\u02e6")
    assert not ttr.is_pure_tone_token("a")
    assert not ttr.is_pure_tone_token(".")
    assert not ttr.is_pure_tone_token("")
    assert not ttr.is_pure_tone_token("\u02e7\u031a")  # mixed token


def test_analyze_phonemic_body_shapes() -> None:
    live_long, err = ttr.analyze_phonemic_body(["k", "a\u02d0"])
    assert err is None and live_long == ttr.PhonemicShape("k", True, "long", "open")

    live_short, err = ttr.analyze_phonemic_body(["k", "a", "n"])
    assert err is None and live_short == ttr.PhonemicShape("k", True, "short", "sonorant")

    dead_stop_long, err = ttr.analyze_phonemic_body(["k", "a\u02d0", "t\u031a"])
    assert err is None and dead_stop_long == ttr.PhonemicShape("k", False, "long", "stop")

    dead_stop_short, err = ttr.analyze_phonemic_body(["k", "a", "t\u031a"])
    assert err is None and dead_stop_short == ttr.PhonemicShape("k", False, "short", "stop")

    dead_glottal, err = ttr.analyze_phonemic_body(["k", "a", "\u0294"])
    assert err is None and dead_glottal == ttr.PhonemicShape("k", False, "short", "glottal")

    glide_live, err = ttr.analyze_phonemic_body(["k", "r", "u", "a\u032f"])
    assert err is None and glide_live == ttr.PhonemicShape("kr", True, "long", "open")

    glide_dead, err = ttr.analyze_phonemic_body(["k", "u", "a\u032f", "k\u031a"])
    assert err is None and glide_dead == ttr.PhonemicShape("k", False, "long", "stop")

    glide_glottal, err = ttr.analyze_phonemic_body(["k", "i", "a\u032f", "\u0294"])
    assert err is None and glide_glottal == ttr.PhonemicShape("k", False, "short", "glottal")

    onset_glottal, err = ttr.analyze_phonemic_body(["\u0294", "a\u02d0"])
    assert err is None and onset_glottal == ttr.PhonemicShape("\u0294", True, "long", "open")


def test_analyze_phonemic_body_errors() -> None:
    assert ttr.analyze_phonemic_body(["k", "a", "\u02e7"]) == (None, "mixed_tone_token")
    assert ttr.analyze_phonemic_body(["k", "\u02e7\u031a"]) == (None, "mixed_tone_token")
    assert ttr.analyze_phonemic_body(["k"]) == (None, "no_vowel")
    assert ttr.analyze_phonemic_body(["k", "a", "n", "a"]) == (None, "multi_nucleus")
    assert ttr.analyze_phonemic_body(["k", "a\u02d0", "i\u02d0"]) == (None, "multi_long_vowel")
    assert ttr.analyze_phonemic_body(["k", "a", "\u0283"]) == (None, "unknown_coda")


def test_analyze_orthographic_syllable_classes_and_marks() -> None:
    mid, err = ttr.analyze_orthographic_syllable("กา")
    assert err is None and mid == ttr.OrthographicShape("mid", None, "k")
    high, err = ttr.analyze_orthographic_syllable("ขา")
    assert err is None and high == ttr.OrthographicShape("high", None, "kʰ")
    low, err = ttr.analyze_orthographic_syllable("คา")
    assert err is None and low == ttr.OrthographicShape("low", None, "kʰ")
    # leading ห = high class, onset is the low sonorant
    leading_ho, err = ttr.analyze_orthographic_syllable("หมา")
    assert err is None and leading_ho == ttr.OrthographicShape("high", None, "m")
    # leading อ = mid class, onset is the low sonorant; tone mark read
    leading_o, err = ttr.analyze_orthographic_syllable("อย่า")
    assert err is None and leading_o == ttr.OrthographicShape("mid", "ek", "j")
    # phinthu marks: leading ห in a pronunciation spelling, and clusters
    phinthu_ho, err = ttr.analyze_orthographic_syllable("หฺวัด")
    assert err is None and phinthu_ho == ttr.OrthographicShape("high", None, "w")
    phinthu_cluster, err = ttr.analyze_orthographic_syllable("คฺรับ")
    assert err is None and phinthu_cluster == ttr.OrthographicShape("low", None, "kʰr")
    cluster, err = ttr.analyze_orthographic_syllable("ปฺระ")
    assert err is None and cluster == ttr.OrthographicShape("mid", None, "pr")
    plain_cluster, err = ttr.analyze_orthographic_syllable("กร")
    assert err is None and plain_cluster == ttr.OrthographicShape("mid", None, "kr")
    for syl, mark in (("ก่า", "ek"), ("ก้า", "tho"), ("ก๊า", "tri"), ("ก๋า", "chattawa")):
        shape, err = ttr.analyze_orthographic_syllable(syl)
        assert err is None and shape.tone_mark == mark
    # a syllable with no Thai consonant (e.g. vowel-only) and a
    # multi-mark syllable are rejected
    assert ttr.analyze_orthographic_syllable("ฤๅ") == (None, "no_consonant_class")
    assert ttr.analyze_orthographic_syllable("ก" + EK + THO + "า") == (None, "multi_mark")


def test_onset_compatible() -> None:
    assert ttr.onset_compatible("ʔ", "ʔ")
    assert ttr.onset_compatible("ʔ", "")
    assert ttr.onset_compatible("kʰ", "kʰ")
    assert ttr.onset_compatible("kr", "kr")
    assert not ttr.onset_compatible("kʰ", "k")
    assert not ttr.onset_compatible("sw", "s")


def test_parse_phonemic_syllables() -> None:
    parsed = ttr.parse_phonemic_syllables("k a\u02d0 \u02e7 . m a\u02d0 j \u02e6\u02e5 .")
    assert parsed == [
        (["k", "a\u02d0"], ["\u02e7"], None),
        (["m", "a\u02d0", "j"], ["\u02e6\u02e5"], None),
    ]
    empty_mid = ttr.parse_phonemic_syllables("k a \u02e7 . . k a \u02e7")
    assert [a for _, _, a in empty_mid] == [None, "empty", None]
    leading = ttr.parse_phonemic_syllables("\u02e7 k a")
    assert leading == [(["k", "a"], ["\u02e7"], "leading_tone")]
    multi = ttr.parse_phonemic_syllables("k a \u02e7 \u02e7")
    assert multi == [(["k", "a"], ["\u02e7", "\u02e7"], None)]
