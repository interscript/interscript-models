"""Unit tests for the MILIM-Bench Hebrew G2P harness (`src/harness/milim.py`).

All sentences and phoneme strings here are hand-built dummies; no corpus
text is used. The optional conformance test at the bottom asserts our port
reproduces the public leaderboard scores on the shipped `predictions.tsv`
when `MILIM_BENCH_DIR` points at a clone/download of the dataset files.
"""

from __future__ import annotations

import csv
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import harness.milim as M  # noqa: E402


def _row(category: str, label: str, text: str = "אב גד") -> M.MilimRow:
    return M.MilimRow(category=category, text=text, label=label)


# --- normalization and labels -----------------------------------------------


def test_normalize_phonemes_translates_and_filters() -> None:
    assert M.normalize_phonemes("xargan") == "χaʁɡan"
    assert M.normalize_phonemes("tʃ'ik!") == "tʃik"
    assert M.normalize_phonemes("ʃalˈom.") == "ʃalˈom"


def test_parse_label_preserves_order_and_normalizes() -> None:
    targets = M.parse_label("1=ʔelˈajiχ 4=gibˈalt")
    assert list(targets) == [1, 4]
    assert targets[4] == "ɡibˈalt"


def test_reference_joins_targets_in_label_order() -> None:
    assert M.reference("1=ʔelˈajiχ 4=kibˈalt") == "ʔelˈajiχ kibˈalt"


def test_format_targets_roundtrips_parse_label() -> None:
    targets = {3: "ʔitˈaχ", 5: "bafˈoal"}
    assert M.format_targets(targets) == "3=ʔitˈaχ 5=bafˈoal"
    assert M.parse_label(M.format_targets(targets)) == targets


# --- hypothesis extraction (both submission forms) --------------------------


def test_hypothesis_indexed_cell() -> None:
    assert M.hypothesis("1=a 4=b", "1=a 4=b") == "a b"
    assert M.hypothesis("1=a 4=b", "1=a") == "a "


def test_hypothesis_token_list_form() -> None:
    # whole-sentence token list: pick the label indexes
    assert M.hypothesis("1=ab 2=ef", "x ab ef") == "ab ef"
    assert M.hypothesis("1=ab 2=ef", "x") == " "
    # non-phoneme characters are stripped by the normalizer
    assert M.hypothesis("1=ab 2=ef", "x ab e!f") == "ab ef"


def test_hypothesis_missing_index_is_empty() -> None:
    assert M.hypothesis("0=ab", "") == ""


# --- scoring -----------------------------------------------------------------


def test_lev() -> None:
    assert M.lev("kitten", "sitting") == 3
    assert M.lev(["ab", "cd"], ["ab", "ce"]) == 1
    assert M.lev("", "abc") == 3


def test_score_perfect_is_zero_error() -> None:
    rows = [_row("a", "0=ʔitˈaχ"), _row("a", "1=leχˈa"), _row("b", "0=ʃalˈom")]
    cells = [M.format_targets(r.targets) for r in rows]
    out = M.score(rows, cells)
    assert out["micro"]["wer"] == 0.0
    assert out["micro"]["cer"] == 0.0
    assert out["micro"]["exact"] == 1.0
    assert out["macro"]["wer"] == 0.0
    assert out["categories"]["a"]["items"] == 2


def test_score_wer_cer_and_exact_rates() -> None:
    rows = [_row("a", "0=ab 1=ef")]
    out = M.score(rows, ["0=ab 1=ed"])
    micro = out["micro"]
    assert micro["items"] == 1
    assert micro["word_refs"] == 2
    assert micro["char_refs"] == 5  # "ab ef"
    assert micro["wer"] == pytest.approx(1 / 2)
    assert micro["cer"] == pytest.approx(1 / 5)
    assert micro["exact"] == 0.0


def test_score_missing_target_counts_as_error() -> None:
    rows = [_row("a", "0=ab 1=ef")]
    out = M.score(rows, ["0=ab"])
    assert out["micro"]["word_refs"] == 2
    assert out["micro"]["wer"] == pytest.approx(1 / 2)  # one word deleted of two


def test_score_macro_is_mean_over_categories() -> None:
    rows = [
        _row("a", "0=ab"),  # perfect
        _row("a", "0=ab"),  # perfect
        _row("b", "0=ab"),  # wrong
    ]
    cells = ["0=ab", "0=ab", "0=eg"]
    out = M.score(rows, cells)
    assert out["micro"]["wer"] == pytest.approx(1 / 3)
    assert out["macro"]["wer"] == pytest.approx(0.5)  # (0 + 1) / 2
    assert out["categories"]["a"]["wer"] == 0.0
    assert out["categories"]["b"]["wer"] == 1.0


def test_score_length_mismatch_raises() -> None:
    with pytest.raises(ValueError):
        M.score([_row("a", "0=ab")], [])


def test_strip_stress_view_removes_only_the_stress_mark() -> None:
    rows = [_row("a", "0=ʃalˈom")]
    cells = ["0=ʃalom"]
    plain = M.score(rows, cells)
    assert plain["micro"]["cer"] == pytest.approx(1 / 6)
    assert plain["micro"]["exact"] == 0.0
    stripped = M.score(rows, cells, strip_stress=True)
    assert stripped["micro"]["cer"] == 0.0
    assert stripped["micro"]["exact"] == 1.0


# --- optional conformance against the public leaderboard data ---------------

# Public renikud/MILIM-Bench revision 8bf223bf: our port recomputed from
# data/gold.tsv + data/predictions.tsv (all 1,653 rows, meta row skipped).
MILIM_PUBLIC_SCORES = {
    "renikud": {
        "wer": 0.2643086816720257,
        "cer": 0.07828448766811233,
        "exact": 0.5450695704779189,
    },
    "phonikud": {
        "wer": 0.34662379421221867,
        "cer": 0.10312349410785474,
        "exact": 0.43315184513006655,
    },
}


@pytest.mark.skipif(
    not os.environ.get("MILIM_BENCH_DIR"),
    reason="set MILIM_BENCH_DIR to a directory with MILIM-Bench gold.tsv and predictions.tsv",
)
def test_reproduces_milim_leaderboard_scores() -> None:
    root = Path(os.environ["MILIM_BENCH_DIR"])
    rows = M.load_gold(root / "gold.tsv")
    assert len(rows) == M.MILIM_GOLD_ROWS
    with (root / "predictions.tsv").open(encoding="utf-8-sig", newline="") as fh:
        raw = list(csv.DictReader(fh, delimiter="\t"))
    pred_rows = [r for r in raw if not r.get("renikud", "").startswith("#meta")]
    assert len(pred_rows) == len(rows)
    for column, expected in MILIM_PUBLIC_SCORES.items():
        out = M.score(rows, [r[column] for r in pred_rows])["micro"]
        assert out["wer"] == pytest.approx(expected["wer"], abs=1e-9), (column, out)
        assert out["cer"] == pytest.approx(expected["cer"], abs=1e-9), (column, out)
        assert out["exact"] == pytest.approx(expected["exact"], abs=1e-9), (column, out)
