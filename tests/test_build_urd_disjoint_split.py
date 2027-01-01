"""Skeleton-disjoint urd-dia split builder — synthetic rows only (no corpus text)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import build_urd_disjoint_split as bds  # noqa: E402
import portfolio_overlap_audit as audit  # noqa: E402

# Synthetic Urdu-script fragments: base letters + haraqat marks.
BAA = "\u0628"                    # beh
BAA_FATHA = "\u0628\u064e"        # beh + fatha (U+064E is stripped)
BAA_DAMMA = "\u0628\u064f"        # beh + damma (U+064F is stripped)
TAA = "\u062a"                    # teh
TAA_HAMZA = "\u062a\u0654"        # teh + hamza above (U+0654 NOT stripped)
PEH = "\u067e"                    # peh
PEH_FATHA = "\u067e\u064e"        # peh + fatha


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
        encoding="utf-8",
    )


def _fixture(tmp_path: Path) -> tuple[Path, Path]:
    train_rows = [
        {"src": BAA_FATHA, "tgt": "t0"},
        {"src": TAA, "tgt": "t1"},
        {"src": BAA, "tgt": "t0"},  # duplicate train key
    ]
    test_rows = [
        {"src": BAA, "tgt": "g0"},            # hit (train BAA_FATHA strips)
        {"src": PEH, "tgt": "g1"},            # free
        {"src": BAA_DAMMA, "tgt": "g2"},      # hit (strips to BAA)
        {"src": TAA_HAMZA, "tgt": "g3"},      # free (U+0654 stays)
        {"src": PEH_FATHA, "tgt": "g4"},      # free (dup key with PEH)
    ]
    train = tmp_path / "train.jsonl"
    test = tmp_path / "test.jsonl"
    _write_jsonl(train, train_rows)
    _write_jsonl(test, test_rows)
    return test, train


def test_normalize_src_uses_audit_urd_mark_set() -> None:
    assert frozenset(chr(c) for c in range(0x064B, 0x0653)) == audit.URD_MARKS
    assert audit.normalize_row(BAA_FATHA, "urd")[0] == BAA
    assert audit.normalize_row(BAA_DAMMA, "urd")[0] == BAA
    assert audit.normalize_row(PEH_FATHA, "urd")[0] == PEH
    # U+0654 (hamza above) is outside U+064B-U+0652 and must survive.
    assert audit.normalize_row(TAA_HAMZA, "urd")[0] == TAA_HAMZA


def test_iter_jsonl_src_matches_audit_iter_rows(tmp_path: Path) -> None:
    rows = [
        {"src": BAA, "tgt": "g0"},
        {"src": PEH, "tgt": "g1"},
    ]
    path = tmp_path / "f.jsonl"
    path.write_text(
        json.dumps(rows[0], ensure_ascii=False) + "\n\n"
        + json.dumps(rows[1], ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    audit_texts = list(audit.iter_rows({"path": str(path), "format": "jsonl"}))
    mine = list(bds.iter_jsonl_src(path))
    assert [t for _raw, t in mine] == audit_texts == [BAA, PEH]
    assert [raw for raw, _t in mine] == [
        json.dumps(rows[0], ensure_ascii=False),
        json.dumps(rows[1], ensure_ascii=False),
    ]


def test_build_disjoint_filters_and_writes_outputs(tmp_path: Path) -> None:
    test, train = _fixture(tmp_path)
    dst = tmp_path / "out"
    manifest = bds.build_disjoint(test, train, dst, script_path=Path(bds.__file__))

    counts = manifest["counts"]
    assert counts["eval_rows"] == 5
    assert counts["eval_rows_skipped_empty"] == 0
    assert counts["rows_with_empty_tgt"] == 0
    assert counts["eval_unique_keys"] == 3
    assert counts["unique_keys_hit"] == 1
    assert counts["rows_with_duplicate_key"] == 2
    assert counts["hit_rows"] == 2
    assert counts["free_rows"] == 3
    assert counts["hit_row_letter_len"] == {
        "lt20": 2, "20_39": 0, "40_79": 0, "ge80": 0,
    }
    assert counts["hit_row_letter_len_max"] == 1
    assert manifest["sources"]["train"]["train_rows"] == 3
    assert manifest["sources"]["train"]["train_unique_keys"] == 2
    assert manifest["corpus_text_logged"] is False

    disjoint = manifest["outputs"]["disjoint_split"]
    indices_meta = manifest["outputs"]["indices"]
    assert disjoint["rows"] == 3
    assert indices_meta["rows"] == 3
    disjoint_path = dst / disjoint["file"]
    indices_path = dst / indices_meta["file"]
    assert bds.sha256_file(disjoint_path) == disjoint["sha256"]
    assert bds.sha256_file(indices_path) == indices_meta["sha256"]
    assert disjoint["bytes"] == disjoint_path.stat().st_size

    source_lines = test.read_text(encoding="utf-8").splitlines()
    subset_lines = disjoint_path.read_text(encoding="utf-8").splitlines()
    assert subset_lines == [source_lines[1], source_lines[3], source_lines[4]]

    indices_obj = json.loads(indices_path.read_text(encoding="utf-8"))
    assert indices_obj["indices"] == [1, 3, 4]
    assert indices_obj["source_rows"] == 5
    assert indices_obj["rows"] == 3

    manifest_text = (dst / "manifest.json").read_text(encoding="utf-8")
    assert manifest_text == json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    for text in (BAA, PEH, TAA, "g0", "g1"):
        assert text not in manifest_text

    sums = (dst / "SHA256SUMS.txt").read_text(encoding="utf-8")
    assert f"{disjoint['sha256']}  {disjoint['file']}" in sums
    assert f"{indices_meta['sha256']}  {indices_meta['file']}" in sums
    assert manifest["provenance"]["generator_sha256"] == bds.sha256_file(
        Path(bds.__file__)
    )


def test_build_disjoint_aborts_before_writing_on_checks(tmp_path: Path) -> None:
    test, train = _fixture(tmp_path)

    with pytest.raises(SystemExit):
        bds.build_disjoint(test, train, tmp_path / "out-sha",
                           expected={"test_sha256": "0" * 64})
    assert not (tmp_path / "out-sha").exists()

    with pytest.raises(SystemExit):
        bds.build_disjoint(test, train, tmp_path / "out-count",
                           expected={"free_rows": 99})
    assert not (tmp_path / "out-count").exists()

    with pytest.raises(SystemExit):
        bds.build_disjoint(test, train, tmp_path / "out-len",
                           expected={"hit_row_letter_len_max": 7})
    assert not (tmp_path / "out-len").exists()


def test_build_disjoint_fails_on_empty_target(tmp_path: Path) -> None:
    test, train = _fixture(tmp_path)
    rows = [json.loads(line) for line in test.read_text(encoding="utf-8").splitlines()]
    rows.append({"src": TAA, "tgt": ""})
    _write_jsonl(test, rows)
    with pytest.raises(SystemExit):
        bds.build_disjoint(test, train, tmp_path / "out",
                           expected={"rows_with_empty_tgt": 0, "eval_rows": 6})
    assert not (tmp_path / "out").exists()
