"""Computed-tone rule-check evaluator — synthetic rows only.

Rows are hand-built (canonical paradigm syllables; placeholder word
keys); no corpus text is used and pythainlp is not imported.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import eval_thai_tone_rule as er  # noqa: E402

REPO = Path(__file__).resolve().parent.parent


def _mk(segments: dict[str, list[str]]):
    def syllabify(word: str) -> list[str]:
        return segments.get(word, [])
    return syllabify


def test_defect_rows_are_excluded_and_counted() -> None:
    rows = [
        {"word": "dup", "phonemic": "k a \u02e7 . k a \u02e7"},
        {"word": "dot", "phonemic": "k a \u02e7 . . k a \u02e7"},
        {"word": "lead", "phonemic": "\u02e7 k a"},
    ]
    segs = _mk({"dup": ["กะ", "กะ"], "dot": ["กะ", "กะ"], "lead": ["กะ"]})
    v = er.score_rows(rows, segs, meta=None)
    p = v["primary"]
    assert p["rows"] == 3
    assert p["defect_rows"] == 3
    assert p["eligible_rows"] == 0
    assert p["scored_syllables"] == 0
    assert v["gold_totals"]["defect_rows"] == {
        "duplicate_syllable": 1, "empty_syllable": 1, "leading_tone": 1,
    }


def test_agree_disagree_and_exclusions() -> None:
    rows = [
        {"word": "w_ok", "phonemic": "k a\u02d0 \u02e7"},
        {"word": "w_bad", "phonemic": "k a \u02e7"},          # mid dead_short: rule low
        {"word": "w_mis", "phonemic": "s a\u02d0 \u02e7"},     # onset k != s
        {"word": "w_una", "phonemic": "k a\u02d0 \u02e7"},     # 2 ortho vs 1 gold
        {"word": "w_non", "phonemic": "k a\u02d0 \u02e7\u02e9"},  # non-canonical tone
        {"word": "w_unt", "phonemic": "k a\u02d0"},            # gold untone
        {"word": "w_mul", "phonemic": "k a\u02d0 \u02e7 \u02e7"},  # two tones
    ]
    segs = _mk({
        "w_ok": ["กา"],
        "w_bad": ["กะ"],
        "w_mis": ["กา"],
        "w_una": ["กา", "กา"],
        "w_non": ["กา"],
        "w_unt": ["กา"],
        "w_mul": ["กา"],
    })
    v = er.score_rows(rows, segs)
    p = v["primary"]
    assert p["eligible_rows"] == 7
    assert p["aligned_rows"] == 6
    assert p["unaligned_rows"] == 1
    assert p["aligned_by"] == {"pronunciate": 6}
    assert p["aligned_syllables"] == 6
    assert p["onset_verified_syllables"] == 5
    assert p["excluded"]["onset_mismatch"] == 1
    assert p["gold_untone_syllables"] == 1
    assert p["gold_multi_tone_syllables"] == 1
    assert p["gold_noncanonical_tone_syllables"] == 1
    assert p["scored_syllables"] == 2
    assert p["agree"] == 1 and p["disagree"] == 1
    assert p["agreement"] == 0.5
    assert p["cells"]["mid|none|live"] == {"n": 1, "agree": 1, "rate": 1.0}
    assert p["cells"]["mid|none|dead_short"] == {"n": 1, "agree": 0, "rate": 0.0}
    assert p["top_error_cells"] == [
        {"cell": "mid|none|dead_short->computed:low,gold:mid", "n": 1}
    ]


def test_dict_fallback_and_dict_only_report() -> None:
    rows = [{"word": "w1", "phonemic": "k a\u02d0 \u02e7"}]
    pron = _mk({"w1": ["กา", "กา"]})  # wrong count
    dict_s = _mk({"w1": ["กา"]})
    v = er.score_rows(rows, pron, dict_s)
    assert v["primary"]["aligned_by"] == {"syllable_dict": 1}
    assert v["primary"]["agree"] == 1
    assert v["dict_only"]["aligned_rows"] == 1
    assert v["dict_only"]["agreement"] == 1.0


def test_empty_gold_phonemic_rows_are_blank() -> None:
    v = er.score_rows([{"word": "x", "phonemic": ""}], _mk({}))
    assert v["gold_totals"]["rows"] == 0
    assert v["primary"]["rows"] == 0


def test_anchor_matches_results_heading() -> None:
    heading = None
    for line in (REPO / "docs" / "RESULTS.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("## WO82 Thai computed-tone rule check"):
            heading = line
            break
    assert heading is not None, "RESULTS.md WO82 computed-tone heading missing"
    slug = []
    for ch in heading.lstrip("#").strip().lower():
        if ch.isalnum() or ch in ("-", "_"):
            slug.append(ch)
        elif ch == " ":
            slug.append("-")
    expected = "interscript/interscript-models docs/RESULTS.md#" + "".join(slug)
    assert expected == er.ANCHOR
