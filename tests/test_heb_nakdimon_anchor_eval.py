"""Unit tests for the WO70 B9 external-anchor benchmark
(`benchmarks/heb_nakdimon_anchor_eval.py`).

All Hebrew strings here are hand-built dummy forms (generic letters plus
niqqud marks); no corpus text is used. The model download / inference path
needs torch + transformers and is exercised only on HF Jobs.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
for extra in (REPO / "src", REPO / "benchmarks"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import heb_nakdimon_anchor_eval as A  # noqa: E402

import harness.nakdimon as N  # noqa: E402

ALEF = "\u05d0"
BET = "\u05d1"
YOD = "\u05d9"
VAV = "\u05d5"
SHIN = "\u05e9"
LAMED = "\u05dc"
FINAL_MEM = "\u05dd"
DAGESH = "\u05bc"
SHVA = "\u05b0"
QAMATS = "\u05b8"
SHIN_DOT = "\u05c1"
QAMATS_QATAN = "\u05c7"
RAFE = "\u05bf"


def _doc(source: str, name: str, text: str) -> N.GoldDoc:
    return N.GoldDoc(source=source, name=name, text=text)


# --- pinned anchor constants -------------------------------------------------


def test_variant_markers_match_the_documented_predict_arguments() -> None:
    assert A.VARIANT_MARKERS == {"keep-matres": "", "card-default": None}
    assert A.DICTABERT_MODEL_ID == "dicta-il/dictabert-large-char-menaked"
    assert A.DICTABERT_MODEL_SIZE == 1222010788
    assert len(A.DICTABERT_FILES["model.safetensors"]) == 64
    assert A.DICTABERT_WINDOW_CHARS + 2 <= A.DICTABERT_MODEL_MAX_LENGTH


# --- preprocessing -----------------------------------------------------------


def test_remove_nikkud_is_the_model_regex() -> None:
    dotted = BET + DAGESH + QAMATS + LAMED + SHVA + VAV + QAMATS_QATAN + " 123"
    assert A.remove_nikkud(dotted) == BET + LAMED + VAV + " 123"


def test_plan_document_returns_skeleton_and_spans() -> None:
    text = BET + DAGESH + QAMATS + " " + SHIN + SHIN_DOT + QAMATS + FINAL_MEM + "\n"
    doc = _doc("src", "0.txt", text)
    skeleton, spans = A.plan_document(doc)
    assert skeleton == BET + " " + SHIN + FINAL_MEM
    assert spans == [(0, len(skeleton))]


def test_plan_document_rejects_marks_outside_the_model_set() -> None:
    # Rafe is stripped by the protocol skeleton but not by the model's
    # remove_nikkud regex: the pinned gold has none, so this must fail.
    doc = _doc("src", "0.txt", BET + RAFE + " " + LAMED + SHVA)
    with pytest.raises(SystemExit):
        A.plan_document(doc)


# --- windowing ---------------------------------------------------------------


def test_window_spans_single_window_when_within_budget() -> None:
    text = "  " + BET + LAMED + "  " + SHIN + FINAL_MEM + "\n"
    spans = A.window_spans(text, budget=20)
    assert spans == [(2, len(text) - 1)]


def test_window_spans_splits_at_word_boundaries() -> None:
    words = [BET * 5, LAMED * 5, SHIN * 5, FINAL_MEM * 5]
    text = " ".join(words)
    spans = A.window_spans(text, budget=11)
    assert len(spans) == 2
    for start, end in spans:
        assert end - start <= 11
        assert not text[start].isspace() and not text[end - 1].isspace()
    assert spans[0][0] == 0 and spans[-1][1] == len(text)


def test_window_spans_keeps_separators_between_windows() -> None:
    text = BET * 6 + "  \n " + LAMED * 6
    spans = A.window_spans(text, budget=8)
    assert spans == [(0, 6), (10, 16)]
    assert text[spans[0][1] : spans[1][0]] == "  \n "


def test_window_spans_rejects_a_word_over_budget() -> None:
    with pytest.raises(ValueError):
        A.window_spans(BET * 10, budget=5)
    with pytest.raises(ValueError):
        A.window_spans(BET + " " + LAMED, budget=0)


def test_stitch_restores_exact_separators_and_inserts_marks() -> None:
    skeleton = BET + LAMED + "  " + SHIN + FINAL_MEM
    spans = [(0, 2), (4, 6)]
    preds = [BET + QAMATS + LAMED, SHIN + SHIN_DOT + FINAL_MEM]
    assert A.stitch(skeleton, spans, preds) == (
        BET + QAMATS + LAMED + "  " + SHIN + SHIN_DOT + FINAL_MEM
    )
    # Identity predictions round-trip the skeleton byte for byte.
    assert A.stitch(skeleton, spans, [BET + LAMED, SHIN + FINAL_MEM]) == skeleton


def test_stitch_rejects_count_mismatch() -> None:
    with pytest.raises(ValueError):
        A.stitch("ab", [(0, 1), (1, 2)], ["x"])


# --- skeleton preservation ---------------------------------------------------


def test_skeleton_stats_detects_preservation() -> None:
    skeleton = BET + LAMED + VAV
    marked = BET + DAGESH + QAMATS + LAMED + SHVA + VAV + QAMATS_QATAN
    stats = A.skeleton_stats(marked, skeleton)
    assert stats == {
        "preserved": True,
        "length_delta": 0,
        "deleted_chars": 0,
        "inserted_chars": 0,
    }


def test_skeleton_stats_detects_deleted_matres_letter() -> None:
    # Card-default behaviour: the yod is deleted from the output stream.
    skeleton = BET + YOD + LAMED
    pred = BET + QAMATS + LAMED
    assert A.skeleton_stats(pred, skeleton) == {
        "preserved": False,
        "length_delta": -1,
        "deleted_chars": 1,
        "inserted_chars": 0,
    }


def test_skeleton_stats_detects_insertion() -> None:
    stats = A.skeleton_stats(BET + LAMED + VAV, BET + LAMED)
    assert stats["preserved"] is False
    assert stats["inserted_chars"] == 1 and stats["deleted_chars"] == 0


def test_skeleton_report_counts_docs() -> None:
    good = _doc("a", "0.txt", BET + QAMATS + LAMED)
    bad = _doc("a", "1.txt", BET + YOD + LAMED)
    pairs = [
        (good, BET + QAMATS + LAMED),  # same skeleton (unmarked bet)
        (bad, BET + LAMED),  # yod dropped
    ]
    report = A.skeleton_report(pairs)
    assert report == {
        "docs": 2,
        "docs_preserved": 1,
        "docs_altered": 1,
        "deleted_chars": 1,
        "inserted_chars": 0,
    }


# --- qamats qatan fold -------------------------------------------------------


def test_qq_fold_rewrites_only_qamats_qatan() -> None:
    text = BET + QAMATS_QATAN + LAMED + QAMATS + DAGESH
    assert A.qq_fold(text) == BET + QAMATS + LAMED + QAMATS + DAGESH
    assert A.qq_fold(A.qq_fold(text)) == A.qq_fold(text)


def test_qq_report_counts_marks_and_docs() -> None:
    d0 = _doc("a", "0.txt", BET + LAMED)
    d1 = _doc("a", "1.txt", BET + LAMED)
    pairs = [
        (d0, BET + QAMATS_QATAN + LAMED),
        (d1, BET + QAMATS_QATAN + LAMED + QAMATS_QATAN),
    ]
    assert A.qq_report(pairs) == {
        "docs": 2,
        "docs_with_qamats_qatan": 2,
        "qamats_qatan_marks": 3,
    }
    assert A.qq_report([(d0, BET + QAMATS + LAMED)])["qamats_qatan_marks"] == 0


def test_qqfold_path_derives_from_preds_name() -> None:
    assert A.qqfold_path(Path("model.keep-matres.preds.jsonl")) == Path(
        "model.keep-matres.qqfold.preds.jsonl"
    )
    assert A.qqfold_path(Path("dir/model.preds.jsonl")) == Path("dir/model.qqfold.preds.jsonl")
    assert A.qqfold_path(Path("dir/model.jsonl")) == Path("dir/model.qqfold.jsonl")


def test_qamats_qatan_prediction_shifts_zip_until_folded() -> None:
    # The reference parser does not consume U+05C7 as a niqqud mark: the bare
    # prediction gets a standalone item and misaligns the rest of the doc;
    # after qq_fold it compares item-for-item as a perfect prediction.
    gold = BET + QAMATS + LAMED + QAMATS + FINAL_MEM + SHVA
    pred = BET + QAMATS_QATAN + LAMED + QAMATS + FINAL_MEM + SHVA
    raw = N.score_texts(pred, gold)
    assert raw["dec"] < 1.0
    folded = N.score_texts(A.qq_fold(pred), gold)
    assert folded == {"dec": 1.0, "cha": 1.0, "wor": 1.0, "voc": 1.0}


# --- scoring -----------------------------------------------------------------


def test_score_pairs_and_per_source_metrics_on_dummy_docs() -> None:
    text = BET + DAGESH + QAMATS + LAMED + SHVA
    doc_a = _doc("src_a", "0.txt", text)
    doc_b = _doc("src_b", "0.txt", text)
    pairs = [(doc_a, text), (doc_b, BET + QAMATS + LAMED)]  # second doc wrong marks
    macro = A.score_pairs(pairs)
    assert set(macro) == {"dec", "cha", "wor", "voc"}
    # gold: bet has dagesh+qamats, lamed has shva -> 4 decisions; the
    # unmarked prediction gets the two niqqud decisions right and both
    # dagesh decisions wrong (2/4); macro over the two docs averages to 0.75.
    assert macro["dec"] == pytest.approx(0.75)
    assert macro["cha"] == pytest.approx(0.5)
    assert macro["wor"] == pytest.approx(0.5)
    assert macro["voc"] == pytest.approx(0.5)
    per_source = A.per_source_metrics(pairs)
    assert per_source["src_a"]["dec"] == 100.0
    assert per_source["src_b"]["dec"] == 50.0


def test_write_predictions_roundtrip(tmp_path: Path) -> None:
    text = BET + QAMATS + LAMED + " " + SHIN + SHIN_DOT + FINAL_MEM
    docs = [_doc("src", "0.txt", text), _doc("src", "1.txt", BET + LAMED)]
    preds = [(docs[0], text), (docs[1], BET + LAMED)]
    out = tmp_path / "preds.jsonl"
    A.write_predictions(out, preds)

    import json

    rows = [
        json.loads(line)
        for line in out.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert rows == [
        {"source": "src", "name": "0.txt", "text": text},
        {"source": "src", "name": "1.txt", "text": BET + LAMED},
    ]
