"""Disjoint Thai split builder — synthetic rows only (no corpus text)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import build_thai_disjoint_split as bds  # noqa: E402


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
        encoding="utf-8",
    )


def _segment(word: str) -> list[str]:
    """Deterministic test segmenter (two characters per syllable)."""
    return [word[i:i + 2] for i in range(0, len(word), 2)]


def _fixture(tmp_path: Path) -> tuple[Path, Path, Path]:
    clean_rows = [
        {"word": "abcd", "source": "s", "phonemic": "a b . c d \u02e7"},
        {"word": "ef", "source": "s", "phonemic": "e f"},          # lexicon hit
        {"word": "ghijkl", "source": "s", "phonemic": "g h . i j k l"},
        {"word": "", "source": "s", "phonemic": "x"},              # unloadable
        {"word": "mn", "source": "s", "phonemic": "m n \u02e6\u02e5"},
    ]
    lex_rows = [
        {"word": "ef", "phonemic": "e f"},
        {"word": "ef", "phonemic": "e f"},                         # duplicate
        {"word": "other", "phonemic": "o"},
        {"word": "", "phonemic": "z"},                             # unloadable
    ]
    clean = tmp_path / "clean.jsonl"
    lex = tmp_path / "lex.jsonl"
    ref = tmp_path / "ref.jsonl"
    _write_jsonl(clean, clean_rows)
    _write_jsonl(lex, lex_rows)
    ref_rows = []
    for row in clean_rows:
        out = dict(row)
        if row["word"]:
            out["word"] = "|".join(_segment(row["word"]))
        ref_rows.append(out)
    _write_jsonl(ref, ref_rows)
    return clean, lex, ref


def test_mark_word_boundaries_and_round_trip() -> None:
    assert bds.mark_word("abcd", _segment) == ("ab|cd", 1)
    assert bds.mark_word("ab", _segment) == ("ab", 0)
    with pytest.raises(SystemExit):
        bds.mark_word("a|b", _segment)
    with pytest.raises(SystemExit):
        bds.mark_word("ab", lambda w: ["x"])
    with pytest.raises(SystemExit):
        bds.mark_word("ab", lambda w: [])


def test_lexicon_word_set_skips_unloadable_rows(tmp_path: Path) -> None:
    _, lex_path, _ = _fixture(tmp_path)
    words, rows, unloadable = bds.lexicon_word_set(lex_path)
    assert words == {"ef", "other"}
    assert rows == 3
    assert unloadable == 1


def test_build_disjoint_keeps_only_novel_rows(tmp_path: Path) -> None:
    clean, lex, ref = _fixture(tmp_path)
    dst = tmp_path / "out"
    manifest = bds.build_disjoint(clean, lex, ref, dst, _segment,
                                  pythainlp_version="5.3.5")

    counts = manifest["counts"]
    assert counts["clean_rows"] == 5
    assert counts["clean_loadable_rows"] == 4
    assert counts["clean_unloadable_rows"] == 1
    assert counts["clean_unique_words"] == 4
    assert counts["lexicon_entries"] == 2
    assert counts["lexicon_hit_rows"] == 1
    assert counts["disjoint_rows"] == 3
    assert counts["disjoint_gold_tokens"] == 16
    assert counts["disjoint_gold_pure_tone_tokens"] == 2
    assert manifest["cross_check"]["mismatches"] == 0

    raw_lines = (dst / bds.RAW_REL).read_text(encoding="utf-8").splitlines()
    marked_lines = (dst / bds.MARKED_REL).read_text(encoding="utf-8").splitlines()
    assert len(raw_lines) == len(marked_lines) == 3
    assert [json.loads(x)["word"] for x in raw_lines] == ["abcd", "ghijkl", "mn"]
    assert [json.loads(x)["word"] for x in marked_lines] == [
        "ab|cd", "gh|ij|kl", "mn"]
    for raw_line, marked_line in zip(raw_lines, marked_lines, strict=True):
        raw_row = json.loads(raw_line)
        marked_row = json.loads(marked_line)
        assert marked_row["phonemic"] == raw_row["phonemic"]
        assert marked_row["source"] == raw_row["source"]
    marked = manifest["splits"]["marked"]
    assert marked["rows_with_boundary"] == 2
    assert marked["total_boundaries"] == 3
    assert marked["total_syllables"] == 6
    assert marked["round_trip_exact_rows"] == 3
    assert manifest["splits"]["raw"]["sha256"] == bds.sha256_file(dst / bds.RAW_REL)
    assert marked["sha256"] == bds.sha256_file(dst / bds.MARKED_REL)
    assert (dst / "manifest.json").exists()
    assert (dst / "SHA256SUMS.txt").exists()


def test_build_disjoint_aborts_before_writing_on_checks(tmp_path: Path) -> None:
    clean, lex, ref = _fixture(tmp_path)

    with pytest.raises(SystemExit):
        bds.build_disjoint(clean, lex, ref, tmp_path / "out-sha", _segment,
                           expected={"clean_sha256": "0" * 64})
    assert not (tmp_path / "out-sha").exists()

    with pytest.raises(SystemExit):
        bds.build_disjoint(clean, lex, ref, tmp_path / "out-count", _segment,
                           expected={"hit_rows": 99})
    assert not (tmp_path / "out-count").exists()

    lines = ref.read_text(encoding="utf-8").splitlines()
    first = json.loads(lines[0])
    first["word"] = "zz"
    lines[0] = json.dumps(first, ensure_ascii=False)
    bad_ref = tmp_path / "bad-ref.jsonl"
    bad_ref.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        bds.build_disjoint(clean, lex, bad_ref, tmp_path / "out-ref", _segment)
    assert not (tmp_path / "out-ref").exists()
