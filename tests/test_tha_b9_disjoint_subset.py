"""tha_b9_disjoint_subset + tha_b9_overlap_audit helpers — synthetic rows only."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
for extra in (REPO / "src", REPO / "tools"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import tha_b9_disjoint_subset as ds  # noqa: E402
import tha_b9_overlap_audit as audit  # noqa: E402

import harness.thai_g2p_v4 as thai  # noqa: E402


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _row(word: str, ipa: str) -> thai.ThaiG2PRow:
    return thai.ThaiG2PRow(word=word, pronunciation="", ipa=ipa)


def test_partition_indices_splits_by_normalized_word() -> None:
    rows = [_row("e\u0301", "/ka˧/"), _row("b", "/ka˧/"), _row("c d", "/ka˧/")]
    keep, overlap = ds.partition_indices(rows, {"\u00e9", "c d"})
    assert keep == [1]
    assert overlap == [0, 2]


def test_detect_train_corpus_pins_v1_and_v5() -> None:
    assert audit.detect_train_corpus(audit.V1_TRAIN_SHA256)["name"] == "v1"
    v5 = audit.detect_train_corpus(audit.V5_TRAIN_SHA256)
    assert v5["name"] == "v5"
    assert v5["rows"] == 92669
    with pytest.raises(ValueError):
        audit.detect_train_corpus("0" * 64)


def test_audit_split_counts_overlap_and_convention() -> None:
    rows = [
        _row("e\u0301", "/ka˧/"),  # NFC-normalized hit, identical target
        _row("b", "/ka˧/"),  # hit, different target
        _row("c", "/ka˧/"),  # disjoint
    ]
    train_map = {"\u00e9": ["ka˧"], "b": ["kb˧"]}
    out = audit.audit_split(rows, train_map)
    assert out["rows"] == 3
    assert out["words_in_train"] == 2
    assert out["words_in_train_pct"] == pytest.approx(66.67, abs=0.01)
    assert out["identical_target_rows"] == 1
    assert out["identical_target_pct_of_overlap"] == 50.0
    # b: "kb˧" vs "ka˧" -> 1 edit / 3 chars; mean over both hits
    assert out["convention_cer_mean_on_overlap"] == pytest.approx((0 + 1 / 3) / 2, abs=1e-4)


def _preds_fixture(
    tmp_path: Path, rows: list[thai.ThaiG2PRow], preds: list[str]
) -> tuple[Path, str]:
    path = tmp_path / "preds.jsonl"
    lines = []
    for i, (row, pred) in enumerate(zip(rows, preds, strict=True)):
        rec = {
            "i": i,
            "word": row.word,
            "gold_ipa": row.ipa,
            "gold_tokens": thai.tokenize_ipa(row.gold),
            "prediction": pred,
        }
        lines.append(json.dumps(rec, ensure_ascii=False))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path, _sha(path)


def test_read_predictions_verifies_alignment_and_sha(tmp_path: Path) -> None:
    rows = [_row("a", "/ka˧/"), _row("b", "/kʰa˧/")]
    path, sha = _preds_fixture(tmp_path, rows, ["k a ˧", "kʰ a ˧"])
    raw, preds = ds.read_predictions(path, rows, sha)
    assert len(raw) == 2
    assert preds == ["k a ˧", "kʰ a ˧"]
    with pytest.raises(SystemExit):
        ds.read_predictions(path, rows, "0" * 64)
    with pytest.raises(SystemExit):
        ds.read_predictions(path, [_row("a", "/ka˧/"), _row("x", "/kʰa˧/")], sha)
    with pytest.raises(SystemExit):
        ds.read_predictions(path, rows[:1], sha)


def test_overlap_audit_norm_matches_harness() -> None:
    assert audit.norm("  e\u0301  ") == thai.normalize_word("e\u0301")
