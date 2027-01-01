"""Unit tests for the PyThaiNLP thai-g2p-v4 harness (`src/harness/thai_g2p_v4.py`).

All strings are hand-built dummies. Opt-in conformance checks:
  - THAI_CLEAN_V1_JSONL=<path>: tokenizer reproduces the 3,210-row clean-v1
    gold whitespace tokens exactly;
  - THAI_G2P_V4_TEST_PARQUET=<path>: pinned test parquet sha/rows/noise.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import harness.thai_g2p_v4 as thai  # noqa: E402


def _row(word: str, ipa: str) -> thai.ThaiG2PRow:
    return thai.ThaiG2PRow(word=word, pronunciation=word, ipa=ipa)


def test_strip_wrappers() -> None:
    assert thai.strip_wrappers("/kop̚˨˩/") == "kop̚˨˩"
    assert thai.strip_wrappers("kop̚˨˩") == "kop̚˨˩"
    assert thai.strip_wrappers("/") == "/"


def test_tokenize_ipa_simple_syllable() -> None:
    assert thai.tokenize_ipa("kop̚˨˩") == ["k", "o", "p̚", "˨˩"]


def test_tokenize_ipa_syllables_and_aspirates() -> None:
    toks = thai.tokenize_ipa("ka˨˩.bin˧.tʰɔːn˧")
    assert toks == ["k", "a", "˨˩", ".", "b", "i", "n", "˧", ".", "tʰ", "ɔː", "n", "˧"]
    assert "".join(toks) == "ka˨˩.bin˧.tʰɔːn˧"


def test_tokenize_ipa_mixed_tone_coda_token() -> None:
    toks = thai.tokenize_ipa("raː˧\u031a˦˥")
    assert toks == ["r", "aː", "˧\u031a", "˦˥"]
    assert "".join(toks) == "raː˧\u031a˦˥"


def test_tokenize_ipa_unknown_char_becomes_own_token() -> None:
    assert thai.tokenize_ipa("kกa") == ["k", "ก", "a"]


def test_prediction_string_and_tokens() -> None:
    assert thai.prediction_string("k a ˨˩ . k aː ˧") == "ka˨˩.kaː˧"
    assert thai.prediction_tokens("k a ˨˩") == ["k", "a", "˨˩"]
    # whitespace tokens are the model's token protocol (no re-tokenization)
    assert thai.prediction_tokens("ka˨˩") == ["ka˨˩"]
    assert thai.prediction_tokens("") == []


def test_score_exact_and_metrics() -> None:
    rows = [_row("กบ", "/kop̚˨˩/"), _row("ก่อ", "/kɔː˨˩/")]
    preds = ["k o p̚ ˨˩", "k ɔː ˧"]
    out = thai.score(preds, rows)
    assert out["n_rows"] == 2
    assert out["exact_match"] == 1
    assert out["exact_match_pct"] == 50.0
    # row 2: gold tokens k ɔː ˨˩; pred tokens k ɔː ˧ -> one token edit
    assert out["token_edits"] == 1
    assert out["gold_tokens"] == 7
    assert out["token_per_corpus_pct"] == pytest.approx(1 / 7 * 100, abs=1e-3)
    # row 2 chars: "kɔː˨˩" vs "kɔː˧" -> 2 edits (substitute ˨, delete ˩)
    assert out["char_edits"] == 2
    assert out["gold_chars"] == 11


def test_score_rejects_length_mismatch() -> None:
    with pytest.raises(ValueError):
        thai.score(["a"], [])


def test_normalize_word_nfc_collapse_trim() -> None:
    assert thai.normalize_word("  e\u0301  x  ") == "\u00e9 x"
    assert thai.normalize_word("  word\tword ") == "word word"
    assert thai.normalize_word(None) == ""


def test_lexicon_word_set_filters_unloadable_and_normalizes(tmp_path: Path) -> None:
    lex = tmp_path / "lex.jsonl"
    lex.write_text(
        "\n".join(
            [
                json.dumps({"word": "  e\u0301a ", "phonemic": "e a"}),
                json.dumps({"word": "e\u0301a", "phonemic": "e a"}),  # same NFC key
                json.dumps({"word": "b", "phonemic": "b"}),
                json.dumps({"word": "", "phonemic": "x"}),  # unloadable
                json.dumps({"word": "c", "phonemic": " "}),  # unloadable
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    words, rows, unloadable = thai.lexicon_word_set(lex)
    assert words == {"\u00e9a", "b"}
    assert rows == 3
    assert unloadable == 2


def test_score_subset_selects_rows_and_reuses_protocol() -> None:
    rows = [_row("กบ", "/kop̚˨˩/"), _row("ก่อ", "/kɔː˨˩/"), _row("ข", "/kʰɔː˩˩˦/")]
    preds = ["k o p̚ ˨˩", "k ɔː ˧", "kʰ ɔː ˩˩˦"]
    out = thai.score_subset(preds, rows, [0, 2])
    assert out["n_rows"] == 2
    assert out["exact_match"] == 2
    assert out["exact_match_pct"] == 100.0
    assert out == thai.score([preds[0], preds[2]], [rows[0], rows[2]])


def test_restrict_preserves_order_and_rejects_bad_indices() -> None:
    rows = [_row("a", "/ka˧/"), _row("b", "/kʰa˧/"), _row("c", "/kaː˧/")]
    sub_preds, sub_rows = thai.restrict(["a", "b", "c"], rows, [2, 0])
    assert sub_preds == ["c", "a"]
    assert [r.word for r in sub_rows] == ["c", "a"]
    with pytest.raises(ValueError):
        thai.restrict(["a", "b", "c"], rows, [3])
    with pytest.raises(ValueError):
        thai.restrict(["a", "b", "c"], rows, [-1])
    with pytest.raises(ValueError):
        thai.restrict(["a"], rows, [0])


def test_dataset_noise_counts() -> None:
    rows = [_row("a", "/kop̚˨˩/"), _row("b", "/ka˨˩.ใหม่/"), _row("c", "/kʰuː˧.son˩˩˦,pʰuː˧/")]
    noise = thai.dataset_noise(rows)
    assert noise["rows"] == 3
    assert noise["thai_script_rows"] == 1
    assert noise["comma_alternate_rows"] == 1
    assert noise["non_canonical_token_rows"] == 2
    assert noise["non_canonical_tokens"] == 5


CLEAN_V1 = os.environ.get("THAI_CLEAN_V1_JSONL")


@pytest.mark.skipif(not CLEAN_V1, reason="set THAI_CLEAN_V1_JSONL to the clean-v1 Thai split")
def test_clean_v1_tokenizer_conformance() -> None:
    rows = [
        json.loads(line)
        for line in Path(CLEAN_V1).read_text(encoding="utf-8").splitlines()
        if line
    ]
    assert len(rows) == 3210
    bad = 0
    for row in rows:
        gold = row["phonemic"].split()
        if thai.tokenize_ipa("".join(gold)) != gold:
            bad += 1
    assert bad == 0


TEST_PARQUET = os.environ.get("THAI_G2P_V4_TEST_PARQUET")


@pytest.mark.skipif(
    not TEST_PARQUET, reason="set THAI_G2P_V4_TEST_PARQUET to the pinned test parquet"
)
def test_pinned_test_split_conformance() -> None:
    path = Path(TEST_PARQUET)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == thai.split_sha256("test")
    rows = thai.read_split(path)
    assert len(rows) == 8076
    noise = thai.dataset_noise(rows)
    assert noise["thai_script_rows"] == 12
    assert noise["comma_alternate_rows"] == 1
    assert noise["non_canonical_token_rows"] == 13
    assert noise["non_canonical_tokens"] == 47
