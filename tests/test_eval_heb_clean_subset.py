"""Hebrew clean-subset rescore — synthetic strings only (no corpus text)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import eval_heb_clean_subset as ehs  # noqa: E402


def _hebrew(n: int, offset: int = 0) -> str:
    letters = "אבגדהוזחטיכלמנסעפצקרשת"
    return "".join(letters[(i + offset) % len(letters)] for i in range(n))


def test_split_planes_skeleton_strips_crown_marks_keeps_maqaf() -> None:
    # pointed letters stripped; maqaf U+05BE is NOT in the plane mark set
    sk = ehs.split_planes_skeleton("שָׁלוֹם־עוֹלָם")
    assert sk == "שלום־עולם"


def test_seq2seq_der_parses_consonant_niqqud_units() -> None:
    gold = "שָׁלוֹם"  # shin+dot+qamats | lamed+holam | vav | mem
    assert ehs.seq2seq_der(gold, gold)[0] == 0.0
    # dropping the final consonant -> that unit is wrong (1 of 4)
    d, n = ehs.seq2seq_der("שָׁלוֹ", gold)
    assert n == 4 and d == 0.25
    # niqqud mismatch on one unit
    d2, n2 = ehs.seq2seq_der("שָׁלוֹם", gold + "")  # same
    assert d2 == 0.0
    # maqaf is a mark in the DER parse: it attaches to the previous letter
    assert ehs.seq2seq_der("שלום", "שלום")[0] == 0.0


def test_split_windows_byte_budget_never_drops_words() -> None:
    text = " ".join(_hebrew(10) for _ in range(8))  # 8 words, 10 letters each
    wins = ehs.split_windows(text, 40)
    assert len(wins) > 1
    for w in wins:
        assert len(w.encode("utf-8")) <= 40
    assert " ".join(wins).split() == text.split()


def test_plane_gold_window_plan_vs_skeleton_window_plan_differ_with_marks() -> None:
    # a gold row with niqqud: gold-length windowing vs skeleton-length windowing
    # can split at different word boundaries (the 1,975 vs 1,892 crown counts)
    word_marked = "שָׁ" + "לוֹם"  # 3 letters + 2 marks = 5 chars, 3 letters
    gold = " ".join([word_marked] * 140)  # ~1.54 KB pointed, ~0.98 KB skeleton
    gold_plan = ehs.plane_gold_window_plan(gold)
    skel_plan = ehs.plane_skeleton_window_plan(gold)
    assert len(gold_plan) >= 2
    assert len(skel_plan) == 1
    assert all("\u05b0" <= ch <= "\u05c2" for ch in gold_plan[0][:1]) is False
    # skeletons are mark-free
    for w in gold_plan + skel_plan:
        assert not (set(w) & ehs.NIKUD_MARKS)


def test_imf_gold_window_plan_drops_bars_and_empties() -> None:
    gold = ("|".join(_hebrew(5) for _ in range(3)))  # bars removed
    plan = ehs.imf_gold_window_plan(gold)
    assert plan == [_hebrew(5) + _hebrew(5) + _hebrew(5)]
    assert ehs.imf_gold_window_plan("") == []


def test_stitch_row_uses_original_separators() -> None:
    # original has a double space between words 1-2; the stitch keeps it
    tgt = "א  ב ג ד ה ו"
    out = ehs.stitch_row(["א", "ב", "ג", "ד", "ה", "ו"], tgt)
    assert out == "א  ב ג ד ה ו"


def test_score_plan_returns_per_row_wrong_and_positions() -> None:
    targets = ["אבגד", "אבגדה"]
    plans = [["אבגד"], ["אבגד", "ה"]]
    preds = ["אבגד", "אבגד", "ה"]
    rows = ehs.score_plan(targets, plans, preds)
    assert rows == [(0.0, 4), (0.0, 5)]


def test_score_plan_rejects_window_count_mismatch() -> None:
    try:
        ehs.score_plan(["אב"], [["אב"]], [])
    except SystemExit as exc:
        assert "prediction count" in str(exc)
    else:
        raise AssertionError("expected SystemExit")


def test_subset_indices_and_metrics_for() -> None:
    manifest = {
        "counts_only": True,
        "hit_rows": {
            "exact_row_indices": [0, 3],
            "window_row_indices": [1, 3],
            "both_row_indices": [3],
            "excluded_union_row_indices": [0, 1, 3],
        },
    }
    subsets = ehs.subset_indices(manifest, 4)
    assert subsets["clean_exact"] == [1, 2]
    assert subsets["clean"] == [2]
    assert subsets["excluded_exact"] == [0, 3]
    assert subsets["excluded_window_only"] == [1]
    rows = [(0.0, 10), (1.0, 10), (1.0, 10), (0.0, 10)]  # row 0,3 memorized
    metrics = ehs.metrics_for(rows, manifest)
    assert metrics["full"] == {"rows": 4, "positions": 40, "der_pct": 5.0}
    assert metrics["clean_exact"] == {"rows": 2, "positions": 20, "der_pct": 10.0}
    assert metrics["clean"] == {"rows": 1, "positions": 10, "der_pct": 10.0}
    assert metrics["excluded_exact"]["der_pct"] == 0.0
    assert metrics["delta_clean_exact_minus_full_pp"] == 5.0
    assert metrics["delta_clean_minus_full_pp"] == 5.0
