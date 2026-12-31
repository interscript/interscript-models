import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from eval_thai_lexicon_first import (  # noqa: E402
    build_lexicon,
    levenshtein,
    score_pairs,
)


def test_build_lexicon_first_wins():
    lex = build_lexicon([("a", "x"), ("a", "y"), ("b", "z")])
    assert lex == {"a": "x", "b": "z"}


def test_score_pairs_basic():
    v = score_pairs([("k a", "k a"), ("k b", "k a")])
    assert v["rows"] == 2
    assert v["phoneme_tokens"] == 4
    assert v["token_errors"] == 1
    assert v["per"] == 0.25


def test_levenshtein():
    assert levenshtein([], []) == 0
    assert levenshtein(["a"], ["b"]) == 1
    assert levenshtein(["a", "b"], ["a", "b", "c"]) == 1
