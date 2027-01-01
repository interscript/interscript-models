"""HomoRich disjoint-split builder — synthetic rows only (no corpus text)."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import build_persian_disjoint_split as bds  # noqa: E402

W40 = "w" * 40


def _split() -> dict[str, list[dict[str, str]]]:
    test_rows = [
        {"src": "hello world", "tgt": "h e l o w r l d"},   # exact hit
        {"src": W40 + "X", "tgt": "w x"},                   # window-only hit
        {"src": "free distinct", "tgt": "f r"},             # overlap-free
        {"src": "hello world", "tgt": "h e l o w r l d"},   # duplicate exact
        {"src": "caf\u00e9", "tgt": "k f"},                 # NFC exact hit
        {"src": W40 + "Y", "tgt": "w y"},                   # same window hit
    ]
    train_rows = [
        {"src": "hello world", "tgt": "x"},
        {"src": W40, "tgt": "x"},
        {"src": "cafe\u0301", "tgt": "x"},
        {"src": "unrelated train row", "tgt": "x"},
    ]
    return {
        "val": [{"src": "val row", "tgt": "v"}],
        "test": test_rows,
        "train": train_rows,
    }


def _expected_for(split: dict) -> dict:
    test_rows, train_rows = split["test"], split["train"]
    expected = {
        "test_sha256": bds.hash_rows(test_rows)["sha256"],
        "test_bytes": bds.hash_rows(test_rows)["bytes"],
        "test_rows": len(test_rows),
        "train_sha256": bds.hash_rows(train_rows)["sha256"],
        "train_bytes": bds.hash_rows(train_rows)["bytes"],
        "train_rows": len(train_rows),
        "pairs_after_filter": (
            len(test_rows) + len(train_rows) + len(split["val"])
        ),
    }
    expected.update(bds.classify_overlap(test_rows, train_rows)["counts"])
    return expected


def test_norm_clean_and_windows() -> None:
    assert bds.clean("  a  b\t c ") == "a b c"
    assert bds.clean(None) == ""
    assert bds.norm("  a\u0301  b\n c ") == "\u00e1 b c"
    assert bds.norm(None) == ""
    assert bds.windows("x" * 39) == set()
    assert bds.windows("x" * 40) == {"x" * 40}
    text = "".join(chr(ord("a") + i % 26) for i in range(80))
    assert bds.windows(text) == {text[0:40], text[20:60], text[40:80]}
    assert len(bds.windows(text)) == 3
    # Whitespace-normalized before windowing.
    assert bds.windows("   " + "y" * 40 + "   ") == {"y" * 40}
    # Audit letter stream: non-letter/non-digit runs collapse to one space.
    assert bds.letter_stream("ab!!!cd") == "ab cd"
    assert bds.letter_stream("a1b  c") == "a b c"
    assert bds.letter_stream(None) == ""
    assert bds.windows("a" * 20 + "!" * 20 + "b" * 20) == {"a" * 20 + " " + "b" * 19}


def test_homorich_pairs_filters_rows() -> None:
    pairs = bds.homorich_pairs(
        ["ab", "a", "", None, "x" * 513, "  ef  ", "gh"],
        ["cd", "cd", "cd", "cd", "cd", "i j", "kl"],
    )
    assert pairs == [
        {"src": "ab", "tgt": "cd"},
        {"src": "ef", "tgt": "i j"},
        {"src": "gh", "tgt": "kl"},
    ]


def test_split_homorich_deterministic_and_sizes() -> None:
    pairs = [{"src": f"row{i}", "tgt": f"t{i}"} for i in range(100)]
    first = bds.split_homorich(pairs)
    again = bds.split_homorich(pairs)
    assert first == again
    assert {k: len(v) for k, v in first.items()} == {
        "val": 2, "test": 2, "train": 96,
    }
    flat = first["val"] + first["test"] + first["train"]
    assert sorted(r["src"] for r in flat) == sorted(r["src"] for r in pairs)
    other = bds.split_homorich(pairs, seed=1)
    assert other["test"] != first["test"]


def test_classify_overlap_counts_and_sets() -> None:
    split = _split()
    result = bds.classify_overlap(split["test"], split["train"])
    counts = result["counts"]
    assert counts == {
        "test_rows": 6,
        "test_unique_graphemes": 5,
        "test_rows_with_duplicate_grapheme": 1,
        "exact_hit_rows": 3,
        "exact_hit_rate": 0.5,
        "exact_hit_unique_graphemes": 2,
        "grapheme_disjoint_rows": 3,
        "grapheme_disjoint_rate": 0.5,
        "window_hit_rows": 2,
        "window_hit_rate": 0.333333,
        "window_hit_windows": 1,
        "window_only_rows": 2,
        "overlap_union_rows": 5,
        "overlap_free_rows": 1,
        "overlap_free_rate": 0.166667,
    }
    sets = result["sets"]
    assert sets["exact_hits"] == {0, 3, 4}
    assert sets["window_hits"] == {1, 5}
    assert sets["window_only"] == {1, 5}
    assert sets["grapheme_disjoint"] == {1, 2, 5}
    assert sets["overlap_free"] == {2}


def test_fetch_parquet_verifies_sha(tmp_path: Path) -> None:
    src = tmp_path / "source.bin"
    src.write_bytes(b"hello parquet")
    sha = hashlib.sha256(b"hello parquet").hexdigest()
    dest = tmp_path / "dest.bin"
    got = bds.fetch_parquet(dest, url=src.as_uri(), expected_sha256=sha)
    assert got == dest
    assert dest.read_bytes() == b"hello parquet"
    with pytest.raises(SystemExit):
        bds.fetch_parquet(tmp_path / "bad.bin", url=src.as_uri(),
                          expected_sha256="0" * 64)


def test_build_from_split_writes_files_and_manifest(tmp_path: Path) -> None:
    split = _split()
    expected = _expected_for(split)
    dst = tmp_path / "out"
    manifest = bds.build_from_split(
        split, dst, pairs_after_filter=11, expected=expected,
        generator="test-generator", generator_sha256="0" * 64,
        created_utc="2027-01-01T00:00:00+00:00", wall_s=0.5,
    )
    assert (dst / bds.TEST_FILE).exists()
    assert (dst / bds.DISJOINT_FILE).exists()
    assert (dst / bds.OVERLAPFREE_FILE).exists()
    assert (dst / "manifest.json").exists()
    assert (dst / "SHA256SUMS.txt").exists()
    on_disk = json.loads((dst / "manifest.json").read_text(encoding="utf-8"))
    assert on_disk == manifest
    counts = manifest["counts"]
    assert counts["exact_hit_rows"] == 3
    assert counts["grapheme_disjoint_rows"] == 3
    assert counts["overlap_free_rows"] == 1
    assert counts["window_only_rows"] == 2
    assert manifest["files"]["test"]["sha256"] == expected["test_sha256"]
    assert manifest["files"]["test"]["rows"] == 6
    assert manifest["files"]["subsets"]["grapheme_disjoint"]["rows"] == 3
    assert manifest["files"]["subsets"]["overlap_free"]["rows"] == 1
    assert manifest["audit_cross_check"]["match"] is False
    assert manifest["corpus_text_logged"] is False

    disjoint_lines = (dst / bds.DISJOINT_FILE).read_text(
        encoding="utf-8").splitlines()
    assert [json.loads(line)["i"] for line in disjoint_lines] == [1, 2, 5]
    assert [json.loads(line)["src"] for line in disjoint_lines] == [
        W40 + "X", "free distinct", W40 + "Y",
    ]
    overlapfree_lines = (dst / bds.OVERLAPFREE_FILE).read_text(
        encoding="utf-8").splitlines()
    assert [json.loads(line)["i"] for line in overlapfree_lines] == [2]
    assert json.loads(overlapfree_lines[0])["tgt"] == "f r"

    sums = {}
    for line in (dst / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        sha, name = line.split("  ", 1)
        sums[name] = sha
    assert sums[bds.TEST_FILE] == bds.sha256_file(dst / bds.TEST_FILE)
    assert sums[bds.DISJOINT_FILE] == bds.sha256_file(dst / bds.DISJOINT_FILE)
    assert sums[bds.OVERLAPFREE_FILE] == bds.sha256_file(
        dst / bds.OVERLAPFREE_FILE)
    assert sums["manifest.json"] == bds.sha256_file(dst / "manifest.json")


def test_build_from_split_aborts_before_writing_on_checks(tmp_path: Path) -> None:
    split = _split()
    expected = _expected_for(split)
    bad_count = dict(expected)
    bad_count["exact_hit_rows"] = 99
    with pytest.raises(SystemExit):
        bds.build_from_split(split, tmp_path / "out-count",
                             pairs_after_filter=11, expected=bad_count)
    assert not (tmp_path / "out-count").exists()

    bad_sha = dict(expected)
    bad_sha["test_sha256"] = "0" * 64
    with pytest.raises(SystemExit):
        bds.build_from_split(split, tmp_path / "out-sha",
                             pairs_after_filter=11, expected=bad_sha)
    assert not (tmp_path / "out-sha").exists()

    bad_pairs = dict(expected)
    bad_pairs["pairs_after_filter"] = 12
    with pytest.raises(SystemExit):
        bds.build_from_split(split, tmp_path / "out-pairs",
                             pairs_after_filter=11, expected=bad_pairs)
    assert not (tmp_path / "out-pairs").exists()
