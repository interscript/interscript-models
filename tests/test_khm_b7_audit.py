"""secryst latn alignment audit — synthetic rows only (no corpus text)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import audit_khm_latn_corruption as audit  # noqa: E402


def test_strip_ipa_folds_diacritics_and_spaces() -> None:
    assert audit.strip_ipa("kʰaə") == "khaa"
    assert audit.strip_ipa("t ɨ v") == "tiv"
    assert audit._lev("abc", "axc") == 1
    assert audit._lev("", "abc") == 3


def test_analyze_counts_duplicates_and_ipa_contradictions() -> None:
    pairs = [
        ("w1", "aa"),        # unique target, consistent
        ("w2", "bb"),        # duplicated target, consistent
        ("w3", "bb"),        # duplicated target, contradicted
        ("w4", "cc"),        # unique target, no lexicon entry
    ]
    lex = {"w1": "a", "w2": "b", "w3": "zzzzzz"}
    out = audit.analyze(pairs, lex)
    assert out["rows"] == 4
    assert out["distinct_targets"] == 3
    assert out["dup_target_rows"] == 2
    assert out["dup_target_row_share"] == 0.5
    assert out["ipa_overlap_rows"] == 3
    # w3 target "bb" vs stripped ipa "zzzzzz" is below the 0.45 threshold
    assert out["ipa_contradicted_rows"] == 1
    assert out["ipa_contradicted_row_share"] == round(1 / 3, 4)
