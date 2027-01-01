"""The protocol as a tool: score any predictions file on SadeedDiac-25
under the campaign's windowed DER-CE convention, with paired
bootstrap against a reference predictions file."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

pytest.importorskip("pyarabic")

from sadeedbench.scoring import (  # noqa: E402
    per_item_counts,
    restrict,
    score_detailed,
    score_predictions,
    score_subset,
    summarize_counts,
)

GT = ["قَوْلُهُ فَحُكْمُهَا"] * 4
STRIPPED = "قوله فحكمها"


def test_perfect_predictions_score_zero() -> None:
    assert score_predictions(GT, GT)["der_ce"] == 0.0


def test_stripped_predictions_score_high() -> None:
    # bare text (all haraqat removed) is the collapse constant
    out = score_predictions(["قوله فحكمها"] * 4, GT)
    assert out["der_ce"] > 50.0
    assert out["n"] == 4


def test_partial_predictions_score_between() -> None:
    perfect = score_predictions(GT, GT)["der_ce"]
    stripped = score_predictions(["قوله فحكمها"] * 4, GT)["der_ce"]
    half = score_predictions([GT[0], "قوله فحكمها", GT[2], "قوله فحكمها"], GT)
    assert perfect < half["der_ce"] < stripped


def test_detailed_matches_score_predictions_der_ce() -> None:
    preds = [GT[0], STRIPPED, GT[2], GT[3]]
    detailed = score_detailed(preds, GT)
    assert detailed["der_ce"] == score_predictions(preds, GT)["der_ce"]
    assert detailed["n"] == 4
    assert detailed["n_scored"] == 4
    assert detailed["n_skipped"] == 0
    assert detailed["der_morph"] <= detailed["der_ce"]


def test_perfect_predictions_have_zero_errors() -> None:
    out = score_detailed(GT, GT)
    assert out["der_ce"] == 0.0
    assert out["der_morph"] == 0.0
    assert out["wer_total"] == 0.0
    assert out["nvwr"] == 0.0
    assert out["words"] > 0 and out["letters"] > 0


def test_per_item_counts_shape_is_numbers_only() -> None:
    counts = per_item_counts([GT[0]], [GT[0]])
    assert counts[0] is not None
    assert set(counts[0]) == {
        "words", "letters", "nvw", "wer_total", "wer_morph", "der_total", "der_morph"
    }
    assert all(isinstance(v, int) for v in counts[0].values())


def test_word_count_mismatch_paragraph_is_skipped() -> None:
    # prediction drops a word -> evaluator's single-item RuntimeError
    preds = [GT[0], "قَوْلُهُ", GT[2], GT[3]]
    counts = per_item_counts(preds, GT)
    assert counts[1] is None
    out = summarize_counts(counts)
    assert out["n"] == 4
    assert out["n_scored"] == 3
    assert out["n_skipped"] == 1
    # aggregate over the other three rows equals scoring them directly
    direct = score_detailed([GT[0], GT[2], GT[3]], [GT[0], GT[2], GT[3]])
    assert out["der_ce"] == direct["der_ce"]
    assert out["der_morph"] == direct["der_morph"]


def test_word_letter_mismatch_paragraph_is_skipped() -> None:
    # same word count, different letters: alef maqsura for alef -> the
    # evaluator's second RuntimeError path
    bad = per_item_counts(["قَوْلُهُ فَحُكْمُهَى"], [GT[0]])
    assert bad[0] is None
    ok = per_item_counts([GT[0]], [GT[0]])
    assert ok[0] is not None


def test_summarize_counts_empty_and_none_safe() -> None:
    out = summarize_counts([None, None])
    assert out["n"] == 2
    assert out["n_scored"] == 0
    assert out["n_skipped"] == 2
    assert out["der_ce"] == 0.0


def test_restrict_selects_and_rejects_bad_indices() -> None:
    items = ["a", "b", "c"]
    assert restrict(items, [2, 0]) == ["c", "a"]
    with pytest.raises(ValueError):
        restrict(items, [3])
    with pytest.raises(ValueError):
        restrict(items, [-1])


def test_score_subset_reuses_full_set_protocol() -> None:
    preds = [GT[0], STRIPPED, GT[2], STRIPPED]
    indices = [0, 2, 3]
    subset = score_subset(preds, GT, indices)
    direct = score_detailed([preds[i] for i in indices], [GT[i] for i in indices])
    assert subset == direct
    assert subset["n"] == 3


def test_score_subset_from_cached_counts_matches() -> None:
    preds = [GT[0], STRIPPED, GT[2], GT[3]]
    counts = per_item_counts(preds, GT)
    indices = [1, 3]
    assert summarize_counts(restrict(counts, indices)) == score_subset(preds, GT, indices)
