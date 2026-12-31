"""Tone-supply audit — synthetic rows only (no corpus text)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import audit_thai_tone_supply as audit  # noqa: E402


def test_audit_counts_tones_and_defects() -> None:
    rows = [
        # clean two-syllable row, both canonical tones
        {"word": "กก", "phonemic": "k a \u02e7 . m a\u02d0 j \u02e6\u02e5", "source": "s1"},
        # tone mark in the word but no phonemic tone
        {"word": "ก\u0e48", "phonemic": "k a\u02d0", "source": "s1"},
        # duplicate-syllable defect row (2 tones)
        {"word": "ก", "phonemic": "k a \u02e7 . k a \u02e7"},
        # dot-run defect row
        {"word": "ก", "phonemic": "k a \u02e7 . . k a \u02e7"},
        # non-canonical tone token + mixed token + multi-tone syllable
        {"word": "ก", "phonemic": "k a\u02d0 \u02e7\u02e9 . k a\u02d0 \u02e7 \u02e7"},
        {"word": "", "phonemic": "k a \u02e7"},
    ]
    out = audit.audit_rows(rows)
    assert out["rows"] == 5
    assert out["blank_rows"] == 1
    assert out["distinct_words"] == 3
    assert out["sources"] == {"s1": 2}
    assert out["syllables"] == 10
    assert out["toned_syllables"] == 7
    assert out["untone_syllables"] == 1
    assert out["multi_tone_syllables"] == 1
    assert out["empty_syllables"] == 1
    assert out["tone_tokens_total"] == 9
    assert out["canonical_tone_tokens"] == {"mid": 7, "low": 0, "falling": 0,
                                            "high": 1, "rising": 0}
    assert out["noncanonical_tone_tokens"] == 1
    assert out["rows_with_orthographic_tone_mark"] == 1
    assert out["rows_tone_mark_but_no_phonemic_tone"] == 1
    assert out["defect"]["repeated_syllable_rows"] == 1
    assert out["defect"]["repeated_syllable_row_tones"] == 2
    assert out["defect"]["empty_syllable_rows"] == 1
    assert out["defect"]["empty_syllable_row_tones"] == 2
    assert out["non_defect"]["rows"] == 3
    assert out["non_defect"]["syllables"] == 5
    assert out["syllables_by_type"]["live"] >= 1
    assert out["syllables_by_type"]["dead_short"] >= 1
    assert out["leading_tone_segments"] == 0


def test_audit_leading_tone_segment() -> None:
    out = audit.audit_rows([{"word": "ก", "phonemic": "\u02e7 k a"}])
    assert out["leading_tone_segments"] == 1
    assert out["syllables"] == 1
    assert out["toned_syllables"] == 1
