"""Specs for the WO69 B8a loop-guard fix in ``imf.export._loop_detected``.

The greedy KV self-check helper must stop true degenerate echoes but not
cut legitimate outputs whose phrases reappear later (ByT5 tokens are
bytes: a 24-token window is ~16 Vietnamese characters).
"""

from __future__ import annotations

from imf.export import _loop_detected


def _bytes_tokens(text: str) -> list[int]:
    return [b + 3 for b in text.encode("utf-8")]


def test_consecutive_window_repeat_is_a_loop():
    seq = [10, 11, 12, 13] * 20  # period 4 -> consecutive 24-windows match
    assert _loop_detected(seq) is True


def test_reappearing_phrase_not_consecutive_is_not_a_loop():
    a = list(range(10, 34))  # 24 tokens
    b = [90, 91, 92, 93, 94]  # 5 tokens
    seq = a + b + a
    # no prefix of the sequence is flagged
    assert not any(_loop_detected(seq[:k]) for k in range(1, len(seq) + 1))


def test_consecutive_text_echo_is_a_loop():
    phrase = "0123456789abcdef"  # 16 chars
    seq = _bytes_tokens(phrase * 3)  # 48 tokens, ends with suffix*3
    assert _loop_detected(seq) is True


def test_non_consecutive_text_echo_is_not_a_loop():
    phrase = "0123456789abcdef"
    text = phrase + "aa" + phrase + "bb" + phrase  # suffix occurs 3x, apart
    seq = _bytes_tokens(text)
    assert not any(_loop_detected(seq[:k]) for k in range(1, len(seq) + 1))


def test_short_generation_never_flagged():
    assert all(_loop_detected([7] * k) is False for k in range(48))
    assert _loop_detected([7] * 48) is True
