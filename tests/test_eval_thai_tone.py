"""Skeleton-aligned Thai tone accuracy — synthetic-string tests only.

All phonemic strings here are hand-built dummies (generic consonant and
vowel symbols plus Chao tone letters); no corpus text is used.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import eval_thai_tone as ett  # noqa: E402

MID = "\u02e7"          # ˧  mid
LOW = "\u02e8\u02e9"    # ˨˩ low
HIGH = "\u02e5\u02e9"   # ˥˩ high
FALLING = "\u02e9\u02e9\u02e6"  # ˩˩˦


def test_pure_tone_classification() -> None:
    assert ett.is_pure_tone_token(MID)
    assert ett.is_pure_tone_token(LOW)
    assert ett.is_pure_tone_token(FALLING)
    assert not ett.is_pure_tone_token("a")
    assert not ett.is_pure_tone_token(".")
    assert not ett.is_pure_tone_token("")
    # mixed token: tone codepoint plus a base codepoint is skeleton
    assert not ett.is_pure_tone_token(MID + "k")


def test_split_skeleton_attaches_tone_to_preceding_base() -> None:
    units, orphans = ett.split_skeleton(["k", "h", "a\u02d0", "w", LOW])
    assert units == [
        ("k", ()),
        ("h", ()),
        ("a\u02d0", ()),
        ("w", (LOW,)),
    ]
    assert orphans == []


def test_split_skeleton_separator_is_skeleton_and_keeps_later_tones() -> None:
    units, orphans = ett.split_skeleton(
        ["k", "h", "a\u02d0", "w", LOW, ".", "m", "a\u02d0", MID])
    assert [b for b, _ in units] == ["k", "h", "a\u02d0", "w", ".", "m", "a\u02d0"]
    assert units[3] == ("w", (LOW,))
    assert units[4] == (".", ())
    assert units[-1] == ("a\u02d0", (MID,))
    assert orphans == []


def test_split_skeleton_multi_tone_run_attaches_as_ordered_group() -> None:
    units, orphans = ett.split_skeleton(["k", "a", MID, LOW])
    assert units == [("k", ()), ("a", (MID, LOW))]
    assert orphans == []


def test_split_skeleton_leading_tone_is_orphan() -> None:
    units, orphans = ett.split_skeleton([LOW, "k", "a", MID])
    assert units == [("k", ()), ("a", (MID,))]
    assert orphans == [LOW]


def test_token_kind_subtypes() -> None:
    assert ett.token_kind("k") == "phoneme"
    assert ett.token_kind(".") == "separator"
    assert ett.token_kind(MID + "k") == "mixed"


def test_alignment_identical() -> None:
    aln = ett.align_skeletons(["k", "h", "a"], ["k", "h", "a"])
    assert aln["matches"] == [(0, 0), (1, 1), (2, 2)]
    assert (aln["substitutions"], aln["insertions"], aln["deletions"]) == (0, 0, 0)
    assert aln["distance"] == 0


def test_alignment_insertion_and_deletion() -> None:
    ins = ett.align_skeletons(["k", "h", "a", "n"], ["k", "h", "a"])
    assert ins["matches"] == [(0, 0), (1, 1), (2, 2)]
    assert (ins["insertions"], ins["deletions"], ins["substitutions"]) == (1, 0, 0)
    assert ins["distance"] == 1

    dele = ett.align_skeletons(["k", "h"], ["k", "h", "a"])
    assert dele["matches"] == [(0, 0), (1, 1)]
    assert (dele["insertions"], dele["deletions"], dele["substitutions"]) == (0, 1, 0)
    assert dele["distance"] == 1


def test_alignment_substitution() -> None:
    aln = ett.align_skeletons(["k", "h", "a", "t"], ["k", "h", "a", "p"])
    assert aln["matches"] == [(0, 0), (1, 1), (2, 2)]
    assert aln["substitutions"] == 1
    assert (aln["insertions"], aln["deletions"]) == (0, 0)
    assert aln["distance"] == 1


def test_alignment_swap_tie_break_is_deterministic() -> None:
    aln = ett.align_skeletons(["a", "b"], ["b", "a"])
    assert aln["distance"] == 2
    assert aln["matches"] == [(0, 1)]
    assert aln["insertions"] == 1
    assert aln["deletions"] == 1
    assert aln["substitutions"] == 0
    assert ett.align_skeletons(["a", "b"], ["b", "a"]) == aln


def test_perfect_pair() -> None:
    gold = "k h a\u02d0 w " + LOW
    v = ett.score_pairs([(gold, gold)])
    t = v["tone"]
    assert v["per"] == 0.0
    assert v["string_cer"] == 0.0
    assert t["aligned_pairs"] == 4
    assert t["exact_matches"] == 4
    assert t["tone_error_count"] == 0
    assert t["tone_accuracy"] == 1.0
    assert t["gold_toned_pairs"] == 1
    assert t["tone_accuracy_gold_toned"] == 1.0
    assert t["by_gold_tone"] == {"02E8 02E9": {"total": 1, "correct": 1, "wrong": 0}}


def test_wrong_tone_and_reason_breakdown() -> None:
    gold = "k h a\u02d0 w " + LOW
    v = ett.score_pairs([("k h a\u02d0 w " + MID, gold)])
    t = v["tone"]
    assert t["aligned_pairs"] == 4
    assert t["gold_toned_pairs"] == 1
    assert t["exact_toned"] == 0
    assert t["wrong_tone"] == 1
    assert (t["missing_tone"], t["spurious_tone_on_untoned"]) == (0, 0)
    assert t["tone_error_count"] == 1
    assert t["tone_accuracy"] == 0.75
    assert t["tone_accuracy_gold_toned"] == 0.0


def test_missing_tone() -> None:
    gold = "k h a\u02d0 w " + LOW
    v = ett.score_pairs([("k h a\u02d0 w", gold)])
    t = v["tone"]
    assert t["gold_toned_pairs"] == 1
    assert t["missing_tone"] == 1
    assert t["wrong_tone"] == 0
    assert t["tone_error_count"] == 1
    assert t["tone_accuracy"] == 0.75
    assert t["tone_accuracy_gold_toned"] == 0.0


def test_spurious_tone_on_untoned_gold() -> None:
    v = ett.score_pairs([("k h a\u02d0 w " + LOW, "k h a\u02d0 w")])
    t = v["tone"]
    assert t["aligned_pairs"] == 4
    assert t["gold_toned_pairs"] == 0
    assert t["spurious_tone_on_untoned"] == 1
    assert t["tone_error_count"] == 1
    assert t["tone_accuracy"] == 0.75


def test_inserted_base_token_does_not_inflate_tone_score() -> None:
    gold = "k h a\u02d0 w " + LOW
    pred = "k h a\u02d0 w n " + LOW
    v = ett.score_pairs([(pred, gold)])
    t = v["tone"]
    assert v["alignment"]["aligned_base_pairs"] == 4
    assert v["alignment"]["base_insertions"] == 1
    # the predicted tone now attaches to the inserted "n", so the
    # aligned gold-final "w" loses its tone
    assert t["gold_toned_pairs"] == 1
    assert t["missing_tone"] == 1
    assert t["tone_accuracy"] == 0.75
    assert t["by_gold_tone"]["02E8 02E9"] == {"total": 1, "correct": 0, "wrong": 1}


def test_deleted_toned_base_is_excluded_from_tone_scoring() -> None:
    gold = "k h a\u02d0 w " + LOW
    v = ett.score_pairs([("k h a\u02d0", gold)])
    t = v["tone"]
    assert v["alignment"]["aligned_base_pairs"] == 3
    assert v["alignment"]["base_deletions"] == 1
    assert t["gold_toned_pairs"] == 0
    assert t["tone_error_count"] == 0
    assert t["tone_accuracy"] == 1.0
    # PER still records the deleted base and tone tokens
    assert v["token_errors"] == 2


def test_substituted_base_pair_is_excluded_from_tone_scoring() -> None:
    gold = "k h a\u02d0 p " + LOW
    pred = "k h a\u02d0 t " + LOW
    v = ett.score_pairs([(pred, gold)])
    t = v["tone"]
    assert v["alignment"]["aligned_base_pairs"] == 3
    assert v["alignment"]["base_substitutions"] == 1
    assert t["gold_toned_pairs"] == 0
    assert t["tone_error_count"] == 0


def test_multi_tone_prediction_is_wrong_tone() -> None:
    gold = "k h a\u02d0 w " + LOW
    pred = "k h a\u02d0 w " + MID + " " + LOW
    v = ett.score_pairs([(pred, gold)])
    t = v["tone"]
    assert v["pred"]["pure_tone_tokens"] == 2
    assert t["aligned_pairs"] == 4
    assert t["wrong_tone"] == 1
    assert t["tone_error_count"] == 1


def test_orphan_predicted_tone_counted_and_not_scored() -> None:
    gold = "k h a\u02d0 w " + LOW
    pred = LOW + " k h a\u02d0 w"
    v = ett.score_pairs([(pred, gold)])
    t = v["tone"]
    assert v["pred"]["orphan_tone_tokens"] == 1
    assert v["gold"]["orphan_tone_tokens"] == 0
    assert t["aligned_pairs"] == 4
    assert t["gold_toned_pairs"] == 1
    assert t["missing_tone"] == 1


def test_separator_tokens_are_skeleton_and_tone_survives() -> None:
    gold = "k a " + LOW + " . m a " + MID
    v = ett.score_pairs([(gold, gold)])
    t = v["tone"]
    assert v["gold"]["skeleton_tokens"] == 5
    assert v["gold"]["separator_tokens"] == 1
    assert v["gold"]["skeleton_with_tone"] == 2
    assert t["aligned_pairs"] == 5
    assert t["gold_toned_pairs"] == 2
    assert t["tone_accuracy"] == 1.0


def test_mixed_gold_token_is_skeleton_and_its_tone_is_not_extracted() -> None:
    gold = "k a " + MID + "k " + LOW
    v = ett.score_pairs([(gold, gold)])
    assert v["gold"]["mixed_tokens"] == 1
    assert v["gold"]["pure_tone_tokens"] == 1
    assert v["gold"]["skeleton_tokens"] == 3
    assert v["gold"]["skeleton_with_tone"] == 1
    assert v["tone"]["tone_accuracy"] == 1.0


def test_per_is_token_level_and_cer_is_character_level() -> None:
    gold = "a b " + MID
    pred = "a c " + MID
    v = ett.score_pairs([(pred, gold)])
    # 1 token edit over 3 gold tokens; 1 char edit over 5 gold chars
    assert v["token_errors"] == 1
    assert v["phoneme_tokens"] == 3
    assert v["per"] == 0.3333
    assert v["string_cer"] == 0.2


def test_verdict_records_convention_and_scope() -> None:
    v = ett.score_pairs([("a " + MID, "a " + MID)])
    assert v["metric"] == "skeleton_aligned_tone_accuracy_v1"
    conv = v["convention"]
    assert "U+02E5..U+02E9" in conv
    assert "tone_accuracy" in conv
    assert "tone_accuracy_gold_toned" in conv
    assert "excludes" in conv
    assert "syllable-final" in conv
    assert v["tone"]["tone_accuracy"] == 1.0
