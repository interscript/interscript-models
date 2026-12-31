import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from eval_thai_ipa_layer import (  # noqa: E402
    METRIC_NAME,
    is_pure_tone_token,
    levenshtein,
    score_pairs,
    toneless_tokens,
)


def test_pure_tone_tokens_removed():
    assert toneless_tokens("k a \u02e7 t \u02e8\u02e9") == ["k", "a", "t"]
    assert toneless_tokens("k a \u02e7") == ["k", "a"]
    assert toneless_tokens("\u02e7") == []


def test_mixed_tone_codepoints_stripped():
    assert toneless_tokens("a\u02e7 b") == ["a", "b"]
    assert is_pure_tone_token("\u02e8\u02e9")


def test_separators_kept():
    assert toneless_tokens("k a \u02e7 . t a \u02e8") == ["k", "a", ".", "t", "a"]


def test_levenshtein_empty_and_unit():
    assert levenshtein([], []) == 0
    assert levenshtein(["a"], []) == 1
    assert levenshtein(["a", "b"], ["a", "c"]) == 1


def test_score_pairs_counts():
    pairs = [("k a \u02e7", "k a \u02e8"), ("k a", "k a")]
    v = score_pairs(pairs)
    assert v["metric"] == METRIC_NAME
    assert v["rows"] == 2
    assert v["gold_tokens"] == 4
    assert v["token_errors"] == 0
    assert v["per"] == 0.0
    assert v["string_cer"] == 0.0


def test_score_pairs_one_error():
    v = score_pairs([("k o \u02e7", "k a \u02e8")])
    assert v["gold_tokens"] == 2
    assert v["token_errors"] == 1
    assert v["per"] == 0.5
