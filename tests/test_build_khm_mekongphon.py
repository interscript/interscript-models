"""MekongPhon ingest builder — synthetic rows only (no corpus text)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import build_khm_mekongphon as bmp  # noqa: E402


def _lexicon() -> list[tuple[str, str]]:
    return [("w1", "i1"), ("w2", "i2"), ("w3", "i3"), ("w4", "i4")]


def test_strip_prefix() -> None:
    assert bmp.strip_prefix("<ipa> w1") == "w1"
    assert bmp.strip_prefix("<latn> w2") == "w2"
    assert bmp.strip_prefix("w3") == "w3"


def test_read_csv_pairs_requires_expected_header(tmp_path: Path) -> None:
    good = tmp_path / "lex.csv"
    good.write_text("orth,pron_no_tones\nw1,i1\nw2,i2\n", encoding="utf-8")
    assert bmp.read_csv_pairs(good) == [("w1", "i1"), ("w2", "i2")]
    bad = tmp_path / "bad.csv"
    bad.write_text("orth,ipa\nw1,i1\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        bmp.read_csv_pairs(bad)


def test_decontaminate_exact_word_match() -> None:
    all_rows, train, test, excluded = bmp.decontaminate(
        _lexicon(), our_eval={"w2"}, upstream_eval_orth={"w3"})
    assert len(all_rows) == 4
    assert [r["src"] for r in train] == ["<ipa> w1", "<ipa> w4"]
    assert [r["src"] for r in test] == ["<ipa> w3"]
    assert [r["src"] for r in excluded] == ["<ipa> w2"]
    assert all(r["split"] == "train" for r in train)
    assert all(r["split"] == "test" for r in test)
    assert all(r["split"] == "excluded" for r in excluded)
    # upstream eval takes precedence over our-eval overlap
    _, _, test2, excluded2 = bmp.decontaminate(
        _lexicon(), our_eval={"w3"}, upstream_eval_orth={"w3"})
    assert [r["src"] for r in test2] == ["<ipa> w3"]
    assert excluded2 == []


def test_decontaminate_rejects_duplicates() -> None:
    with pytest.raises(SystemExit):
        bmp.decontaminate([("w1", "i1"), ("w1", "i2")], set(), set())


def test_combine_appends_mekong_rows_after_multi_train() -> None:
    multi_train = [
        {"src": "<latn> w1", "tgt": "r1"},
        {"src": "<ipa> w2", "tgt": "i2"},
    ]
    train_rows = [{"src": "<ipa> w3", "tgt": "i3", "split": "train"}]
    combined = bmp.combine(multi_train, train_rows)
    assert combined == [
        {"src": "<latn> w1", "tgt": "r1"},
        {"src": "<ipa> w2", "tgt": "i2"},
        {"src": "<ipa> w3", "tgt": "i3"},
    ]
