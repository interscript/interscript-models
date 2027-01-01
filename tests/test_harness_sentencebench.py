"""Unit tests for the SentenceBench Persian G2P harness (`src/harness/sentencebench.py`).

All strings here are hand-built dummies; no corpus text. Two opt-in
conformance tests run when pointing at the real pinned files:
  - SENTENCEBENCH_CSV=<path> checks the pinned CSV invariants;
  - SENTENCEBENCH_HOMOGE2PE_PREDS=<path> (+ SENTENCEBENCH_CSV) asserts the
    official Homo-GE2PE predictions reproduce the published notebook rows
    (PER 3.9804 / Homograph 76.8868).
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import harness.sentencebench as sb  # noqa: E402


def _row(
    dataset: str, grapheme: str, phoneme: str, homograph: str = "", pron: str = ""
) -> sb.SentenceBenchRow:
    return sb.SentenceBenchRow(
        dataset=dataset,
        grapheme=grapheme,
        phoneme=phoneme,
        homograph=homograph,
        pronunciation=pron,
    )


def _bench(gold: str, homograph: str = "", pron: str = "") -> sb.BenchmarkRow:
    return sb.BenchmarkRow(
        grapheme="x",
        phoneme=gold,
        homograph=homograph,
        pronunciation=pron,
        dataset="homograph" if homograph else "mana-tts",
    )


# --- text cleaning ----------------------------------------------------------


def test_get_word_only_text_preserves_ascii_question_mark() -> None:
    assert sb.get_word_only_text("?ab? cd") == "?ab? cd"


def test_get_word_only_text_rejects_punctuation_and_collapses() -> None:
    # comma/period -> space, collapsed and stripped
    assert sb.get_word_only_text(" ab, cd.  ef ") == "ab cd ef"


def test_get_word_only_text_unicode_word_chars_kept() -> None:
    # Persian/Arabic letters are Unicode \w; ZWNJ (Cf) becomes a space.
    assert sb.get_word_only_text("می\u200cکنیم") == "می کنیم"


def test_clean_phoneme_text_glues_hyphen_ezafe() -> None:
    # notebook: o.replace('-', '') happens before word-only cleaning
    assert sb.clean_phoneme_text("man qadr-e to") == "man qadre to"
    assert sb.clean_phoneme_text("ketAb-hA-ye ?ali") == "ketAbhAye ?ali"


def test_clean_phoneme_text_drops_dashes_in_spaced_forms() -> None:
    assert sb.clean_phoneme_text("mi- dAnam") == "mi dAnam"


# --- edit distance / per-row CER --------------------------------------------


def test_lev_basic() -> None:
    assert sb.lev("kitten", "sitting") == 3
    assert sb.lev("abc", "abc") == 0
    assert sb.lev("", "abc") == 3
    assert sb.lev("abc", "") == 3


def test_row_per_denominator_is_the_prediction_length() -> None:
    # jiwer.cer(pred_clean, gold_clean) -> Lev(pred, gold) / len(pred)
    assert sb.row_per("abc", "abcdef") == 1.0  # 3 edits / 3 pred chars
    assert sb.row_per("abcdef", "abc") == 0.5  # 3 edits / 6 pred chars
    assert sb.row_per("a b", "a c") == pytest.approx(1 / 3)


def test_row_per_counts_spaces() -> None:
    # single internal space in the prediction is a character (deleted here)
    assert sb.row_per("a b c", "abc") == pytest.approx(2 / 5)
    assert sb.row_per("a b", "ab") == pytest.approx(1 / 3)
    # get_word_only_text collapses runs of whitespace before scoring
    assert sb.row_per("a  b", "a b") == 0.0


def test_row_per_empty_side_returns_none() -> None:
    assert sb.row_per("", "abc") is None
    assert sb.row_per("abc", "") is None
    assert sb.row_per("---", "abc") is None


def test_row_per_hyphen_removed_from_both_sides() -> None:
    assert sb.row_per("man qadre to", "man qadr-e to") == 0.0


# --- benchmark construction -------------------------------------------------


def test_benchmark_rows_order_and_homograph_fields() -> None:
    rows = [
        _row("homograph", "h1", "p1", "hg1", "pr1"),
        _row("mana-tts", "m1", "p2"),
        _row("commonvoice", "c1", "p3"),
        _row("homograph", "h2", "p4", "hg2", "pr2"),
    ]
    bench = sb.benchmark_rows(rows)
    assert [r.dataset for r in bench] == ["mana-tts", "commonvoice", "homograph", "homograph"]
    assert [r.grapheme for r in bench] == ["m1", "c1", "h1", "h2"]
    assert bench[0].homograph == "" and bench[0].pronunciation == ""
    assert bench[2].homograph == "hg1" and bench[2].pronunciation == "pr1"


def test_benchmark_rows_truncates_at_400() -> None:
    rows = [_row("mana-tts", f"m{i}", "p") for i in range(450)]
    assert len(sb.benchmark_rows(rows)) == 400
    assert len(sb.benchmark_rows(rows, limit=10)) == 10


def test_verify_rows_rejects_drift() -> None:
    with pytest.raises(ValueError):
        sb.verify_rows([_row("mana-tts", "x", "p")])


# --- scores -----------------------------------------------------------------


def test_per_mean_and_empty_drop() -> None:
    bench = [_bench("abc"), _bench("abc"), _bench("")]
    preds = ["abc", "abd", "abc"]
    out = sb.per(preds, bench)
    assert out["n_scored"] == 2
    assert out["n_excluded_empty"] == 1
    assert out["per_pct"] == pytest.approx((0.0 + 1 / 3) / 2 * 100, abs=1e-3)


def test_homograph_accuracy_substring_containment() -> None:
    bench = [
        _bench("man qadr-e to rA", "قدر", "qadr"),
        _bench("man karam-e xodA", "کرم", "karam"),
        _bench("other"),
    ]
    preds = ["man qadre to rA", "man kerm xodA", "anything"]
    out = sb.homograph_accuracy(preds, bench)
    # "qadr" in "man qadre..." -> hit; "karam" not in "man kerm..." -> miss
    assert out["homograph_total"] == 2
    assert out["homograph_correct"] == 1
    assert out["homograph_acc_pct"] == 50.0


def test_homograph_accuracy_uses_whole_output() -> None:
    bench = [_bench("x", "w", "w")]  # degenerate dummy: pronunciation anywhere
    assert sb.homograph_accuracy(["w"], bench)["homograph_correct"] == 1
    assert sb.homograph_accuracy(["z"], bench)["homograph_correct"] == 0


def test_score_shape() -> None:
    bench = [_bench("abc"), _bench("abc z", "w", "w")]
    preds = ["abc", "abc w"]
    out = sb.score(preds, bench)
    assert set(out) >= {
        "n_rows",
        "per_pct",
        "n_scored",
        "n_excluded_empty",
        "homograph_acc_pct",
        "homograph_correct",
        "homograph_total",
    }
    assert out["n_rows"] == 2
    assert out["homograph_total"] == 1


def test_score_subset_selects_rows_and_reuses_protocol() -> None:
    bench = [_bench("abc"), _bench("abc z", "w", "w"), _bench("xyz")]
    preds = ["abc", "abc w", "xyq"]
    out = sb.score_subset(preds, bench, [0, 2])
    assert out["n_rows"] == 2
    assert out["homograph_total"] == 0
    assert out["per_pct"] == pytest.approx(
        sb.score(["abc", "xyq"], [bench[0], bench[2]])["per_pct"]
    )
    assert out["per_pct"] == pytest.approx(round((0.0 + 1 / 3) / 2 * 100, 4))


def test_score_subset_homograph_rows_only_when_selected() -> None:
    bench = [_bench("abc"), _bench("abc z", "w", "w")]
    preds = ["abc", "abc w"]
    full = sb.score(preds, bench)
    hom_only = sb.score_subset(preds, bench, [1])
    assert full["homograph_total"] == 1 and full["homograph_correct"] == 1
    assert hom_only["n_rows"] == 1
    assert hom_only["homograph_total"] == 1
    assert hom_only["homograph_correct"] == 1
    assert hom_only["homograph_acc_pct"] == 100.0


def test_restrict_preserves_order_and_rejects_bad_indices() -> None:
    bench = [_bench("a"), _bench("b"), _bench("c")]
    sub_preds, sub_bench = sb.restrict(["a", "b", "c"], bench, [2, 0])
    assert sub_preds == ["c", "a"]
    assert [r.phoneme for r in sub_bench] == ["c", "a"]
    with pytest.raises(ValueError):
        sb.restrict(["a", "b", "c"], bench, [3])
    with pytest.raises(ValueError):
        sb.restrict(["a", "b", "c"], bench, [-1])
    with pytest.raises(ValueError):
        sb.restrict(["a"], bench, [0])


def test_apply_ge2pe_mapping() -> None:
    # repr-2 -> repr-1 map from the official notebook (a->A applies everywhere)
    assert sb.apply_ge2pe_mapping("t/bdil @in 1 $ahr c") == "tabdil ?in  SAhr C"
    assert sb.apply_ge2pe_mapping("a") == "A"


def test_row_verdicts_alignment() -> None:
    bench = [_bench("abc"), _bench("abc", "w", "w")]
    rows = sb.row_verdicts(["abc", "abc w"], bench)
    assert [r["i"] for r in rows] == [0, 1]
    assert rows[0]["homograph_hit"] is False
    assert rows[1]["homograph_hit"] is True


# --- opt-in conformance on the real pinned files ----------------------------

CSV_PATH = os.environ.get("SENTENCEBENCH_CSV")


@pytest.mark.skipif(not CSV_PATH, reason="set SENTENCEBENCH_CSV to the pinned SentenceBench.csv")
def test_pinned_gold_conformance() -> None:
    import hashlib

    path = Path(CSV_PATH)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == sb.SENTENCEBENCH_CSV_SHA256
    rows = sb.read_rows(path)
    assert sb.verify_rows(rows) == sb.SENTENCEBENCH_SUBSETS
    bench = sb.benchmark_rows(rows)
    assert len(bench) == 400
    transitions = [
        r.dataset for i, r in enumerate(bench) if i == 0 or r.dataset != bench[i - 1].dataset
    ]
    assert transitions == ["mana-tts", "commonvoice", "homograph"]
    assert sum(1 for r in bench if r.homograph) == 212
    assert all(r.pronunciation for r in bench if r.homograph)


PREDS_PATH = os.environ.get("SENTENCEBENCH_HOMOGE2PE_PREDS")


@pytest.mark.skipif(
    not (CSV_PATH and PREDS_PATH),
    reason="set SENTENCEBENCH_CSV + SENTENCEBENCH_HOMOGE2PE_PREDS for the reproduction test",
)
def test_homoge2pe_published_notebook_row_reproduces() -> None:
    bench = sb.benchmark_rows(sb.read_rows(Path(CSV_PATH)))
    preds = []
    with Path(PREDS_PATH).open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                preds.append(json.loads(line)["prediction"])
    out = sb.score(preds, bench)
    assert abs(out["per_pct"] - sb.HOMOGE2PE_RUN["per_pct"]) <= 0.01, out
    assert (
        abs(out["homograph_acc_pct"] - sb.HOMOGE2PE_RUN["homograph_acc_pct"]) <= 0.01
    ), out
