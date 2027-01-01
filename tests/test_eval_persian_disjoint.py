"""Persian disjoint-split eval script — synthetic rows/files only."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import build_persian_disjoint_split as bds  # noqa: E402
import eval_persian_disjoint as epd  # noqa: E402

W40 = "w" * 40


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
        encoding="utf-8",
    )


def _synthetic_split() -> dict[str, list[dict[str, str]]]:
    test_rows = [
        {"src": "gold row one", "tgt": "abcd"},   # exact hit
        {"src": W40 + "Z", "tgt": "abcd"},        # window-only hit
        {"src": "novel row a", "tgt": "abcd"},
        {"src": "novel row b", "tgt": "abcd"},
        {"src": "gold row two", "tgt": "abcd"},   # exact hit
        {"src": "novel row c", "tgt": "abcd"},
        {"src": "novel row d", "tgt": "abcd"},
        {"src": "novel row e", "tgt": "abcd"},
        {"src": "novel row f", "tgt": "abcd"},
        {"src": "novel row g", "tgt": "abcd"},
        {"src": "novel row h", "tgt": "abcd"},
        {"src": "novel row i", "tgt": "abcd"},
    ]
    train_rows = [
        {"src": "gold row one", "tgt": "x"},
        {"src": W40, "tgt": "x"},
        {"src": "gold row two", "tgt": "x"},
    ]
    return {"val": [], "test": test_rows, "train": train_rows}


def _expected_for(split: dict) -> dict:
    test_rows, train_rows = split["test"], split["train"]
    expected = {
        "test_sha256": bds.hash_rows(test_rows)["sha256"],
        "test_bytes": bds.hash_rows(test_rows)["bytes"],
        "test_rows": len(test_rows),
        "train_sha256": bds.hash_rows(train_rows)["sha256"],
        "train_bytes": bds.hash_rows(train_rows)["bytes"],
        "train_rows": len(train_rows),
        "pairs_after_filter": len(test_rows) + len(train_rows),
    }
    expected.update(bds.classify_overlap(test_rows, train_rows)["counts"])
    return expected


def test_first_alternates_and_lev() -> None:
    assert epd.first_alternates("a/b c d/e") == "a c d"
    assert epd.first_alternates("plain") == "plain"
    assert epd.lev("kitten", "sitting") == 3
    assert epd.lev("", "abc") == 3
    assert epd.lev("abc", "abc") == 0


def test_partition_shard_and_filename() -> None:
    assert epd.partition_shard(10, 0, 2) == (0, 5)
    assert epd.partition_shard(10, 1, 2) == (5, 10)
    assert epd.partition_shard(10576, 0, 2) == (0, 5288)
    assert epd.partition_shard(10576, 1, 2) == (5288, 10576)
    ranges = [epd.partition_shard(10, k, 3) for k in range(3)]
    assert ranges == [(0, 3), (3, 6), (6, 10)]
    assert ranges[0][1] == ranges[1][0] and ranges[1][1] == ranges[2][0]
    with pytest.raises(SystemExit):
        epd.partition_shard(10, 2, 2)
    with pytest.raises(SystemExit):
        epd.partition_shard(10, 0, 0)
    assert epd.preds_filename(0, 2) == "preds-shard-00-of-02.jsonl"
    assert epd.preds_filename(1, 2) == "preds-shard-01-of-02.jsonl"


def test_score_rows_protocol() -> None:
    rows = [
        {"src": "s0", "tgt": "abcd"},
        {"src": "s1", "tgt": "abcd"},
        {"src": "s2", "tgt": "abc"},
        {"src": "", "tgt": "abc"},
    ]
    preds = {0: "abcd", 1: "abce", 2: "abcde", 3: "abc"}
    score = epd.score_rows(rows, preds, range(4))
    assert score["rows"] == 3
    assert score["skipped_empty"] == 1
    assert score["char_edits_total"] == 3
    assert score["gold_chars_total"] == 11
    assert score["cer"] == round((0 + 0.25 + 2 / 3) / 3, 4)
    assert score["word_acc"] == round(1 / 3, 4)
    assert score["exact_match_rows"] == 1
    assert score["corpus_cer"] == round(3 / 11, 4)


def test_read_shard_preds_resume_and_torn_line(tmp_path: Path) -> None:
    path = tmp_path / "shard.jsonl"
    path.write_text(
        json.dumps({"i": 0, "prediction": "a"}) + "\n"
        + json.dumps({"i": 1, "prediction": "b"}) + "\n"
        + '{"i": 2, "pred',  # torn final line ignored
        encoding="utf-8",
    )
    assert epd.read_shard_preds(path, 0, 4) == {0: "a", 1: "b"}
    epd.write_preds_file(path, {0: "a", 1: "b"})
    assert epd.read_shard_preds(path, 0, 4) == {0: "a", 1: "b"}
    epd.write_preds_file(path, {})
    assert path.read_text(encoding="utf-8") == ""
    assert epd.read_shard_preds(path, 0, 4) == {}

    bad_range = tmp_path / "range.jsonl"
    _write_jsonl(bad_range, [{"i": 4, "prediction": "x"}])
    with pytest.raises(SystemExit):
        epd.read_shard_preds(bad_range, 0, 4)
    dupe = tmp_path / "dupe.jsonl"
    _write_jsonl(dupe, [{"i": 0, "prediction": "x"},
                        {"i": 0, "prediction": "y"}])
    with pytest.raises(SystemExit):
        epd.read_shard_preds(dupe, 0, 4)
    shape = tmp_path / "shape.jsonl"
    _write_jsonl(shape, [{"i": 0, "prediction": 3}])
    with pytest.raises(SystemExit):
        epd.read_shard_preds(shape, 0, 4)


def test_merge_shard_preds(tmp_path: Path) -> None:
    rows = 5
    _write_jsonl(tmp_path / epd.preds_filename(0, 2),
                 [{"i": 0, "prediction": "a"}, {"i": 1, "prediction": "b"}])
    _write_jsonl(tmp_path / epd.preds_filename(1, 2),
                 [{"i": 2, "prediction": "c"}, {"i": 3, "prediction": "d"},
                  {"i": 4, "prediction": "e"}])
    dest, sha = epd.merge_shard_preds(tmp_path, 2, rows)
    assert dest.name == "preds.jsonl"
    assert sha == epd.sha256_file(dest)
    lines = epd.read_jsonl(dest)
    assert [r["i"] for r in lines] == [0, 1, 2, 3, 4]
    assert [r["prediction"] for r in lines] == ["a", "b", "c", "d", "e"]

    incomplete = tmp_path / "incomplete"
    incomplete.mkdir()
    _write_jsonl(incomplete / epd.preds_filename(0, 2),
                 [{"i": 0, "prediction": "a"}])
    _write_jsonl(incomplete / epd.preds_filename(1, 2),
                 [{"i": 2, "prediction": "c"}, {"i": 3, "prediction": "d"},
                  {"i": 4, "prediction": "e"}])
    with pytest.raises(SystemExit):
        epd.merge_shard_preds(incomplete, 2, rows)

    missing = tmp_path / "missing"
    missing.mkdir()
    _write_jsonl(missing / epd.preds_filename(0, 2),
                 [{"i": 0, "prediction": "a"}, {"i": 1, "prediction": "b"}])
    with pytest.raises(SystemExit):
        epd.merge_shard_preds(missing, 2, rows)


def test_read_subset_verifies_membership(tmp_path: Path) -> None:
    test_rows = [
        {"src": "aa", "tgt": "t0"},
        {"src": "bb", "tgt": "t1"},
        {"src": "cc", "tgt": "t2"},
    ]
    subset = tmp_path / "subset.jsonl"
    _write_jsonl(subset, [
        {"i": 0, "src": "aa", "tgt": "t0"},
        {"i": 2, "src": "cc", "tgt": "t2"},
    ])
    meta = {"sha256": epd.sha256_file(subset), "rows": 2}
    assert epd.read_subset(subset, test_rows, meta) == {0, 2}

    with pytest.raises(SystemExit):
        epd.read_subset(subset, test_rows, dict(meta, sha256="0" * 64))
    with pytest.raises(SystemExit):
        epd.read_subset(subset, test_rows, dict(meta, rows=3))
    bad_src = tmp_path / "bad-src.jsonl"
    _write_jsonl(bad_src, [{"i": 0, "src": "zz", "tgt": "t0"}])
    with pytest.raises(SystemExit):
        epd.read_subset(bad_src, test_rows,
                        {"sha256": epd.sha256_file(bad_src)})
    unordered = tmp_path / "unordered.jsonl"
    _write_jsonl(unordered, [
        {"i": 2, "src": "cc", "tgt": "t2"},
        {"i": 0, "src": "aa", "tgt": "t0"},
    ])
    with pytest.raises(SystemExit):
        epd.read_subset(unordered, test_rows,
                        {"sha256": epd.sha256_file(unordered)})
    dup = tmp_path / "dup.jsonl"
    _write_jsonl(dup, [
        {"i": 1, "src": "bb", "tgt": "t1"},
        {"i": 1, "src": "bb", "tgt": "t1"},
    ])
    with pytest.raises(SystemExit):
        epd.read_subset(dup, test_rows, {"sha256": epd.sha256_file(dup)})


def test_finalize_end_to_end_synthetic(tmp_path: Path) -> None:
    split = _synthetic_split()
    expected = _expected_for(split)
    root = tmp_path
    data_dir = "run"
    data_path = root / data_dir
    manifest = bds.build_from_split(
        split, data_path, pairs_after_filter=len(split["test"]) + len(split["train"]),
        expected=expected, generator="test", generator_sha256="0" * 64,
        created_utc="2027-01-01T00:00:00+00:00", wall_s=0.1,
    )
    assert manifest["counts"]["exact_hit_rows"] == 2
    assert manifest["counts"]["grapheme_disjoint_rows"] == 10
    assert manifest["counts"]["window_only_rows"] == 1
    assert manifest["counts"]["overlap_free_rows"] == 9

    predictions = {
        i: "abcd" if i in (0, 4) else "abce" for i in range(12)
    }
    for k in range(2):
        start, end = epd.partition_shard(12, k, 2)
        _write_jsonl(
            data_path / epd.preds_filename(k, 2),
            [{"i": i, "prediction": predictions[i]} for i in range(start, end)],
        )
    summary = epd.finalize(
        root=root, data_dir=data_dir, out_dir=data_path, shard_count=2,
        job_ids={"decode": ["job-a", "job-b"]},
        expected_sha256=expected["test_sha256"], expected_rows=12,
        expected_subsets={"grapheme_disjoint": 10, "overlap_free": 9,
                          "train_overlap": 2, "window_only": 1},
        full_alignment={"rows": 12, "cer": 0.2083, "word_acc": 0.1667},
    )
    assert summary["alignment"]["match"] is True
    verdict = json.loads((data_path / "verdict.json").read_text(encoding="utf-8"))
    splits = verdict["splits"]
    assert splits["full"] == {
        "rows": 12, "skipped_empty": 0, "cer": 0.2083, "cer_pct": 20.83,
        "word_acc": 0.1667, "exact_match_rows": 2, "char_edits_total": 10,
        "gold_chars_total": 48, "corpus_cer": 0.2083,
    }
    assert splits["grapheme_disjoint"]["rows"] == 10
    assert splits["grapheme_disjoint"]["cer"] == 0.25
    assert splits["grapheme_disjoint"]["word_acc"] == 0.0
    assert splits["overlap_free"]["rows"] == 9
    assert splits["overlap_free"]["cer"] == 0.25
    assert splits["train_overlap"]["rows"] == 2
    assert splits["train_overlap"]["cer"] == 0.0
    assert splits["train_overlap"]["word_acc"] == 1.0
    assert splits["window_only"]["rows"] == 1
    assert splits["window_only"]["cer"] == 0.25
    assert verdict["deltas_cer_pp"] == {
        "train_overlap_minus_grapheme_disjoint": -25.0,
        "grapheme_disjoint_minus_full": 4.17,
        "overlap_free_minus_full": 4.17,
        "window_only_minus_overlap_free": 0.0,
    }
    assert verdict["preds"]["rows"] == 12
    assert verdict["preds"]["file"] == "preds.jsonl"
    assert verdict["preds"]["sha256"] == epd.sha256_file(
        data_path / "preds.jsonl")
    assert len(epd.read_jsonl(data_path / "preds.jsonl")) == 12
    assert verdict["alignment_check"]["match"] is True
    assert verdict["corpus_text_logged"] is False
    sums = {}
    for line in (data_path / "SHA256SUMS.txt").read_text(
        encoding="utf-8").splitlines():
        sha, name = line.split("  ", 1)
        sums[name] = sha
    assert sums["preds.jsonl"] == verdict["preds"]["sha256"]
    assert sums["verdict.json"] == epd.sha256_file(data_path / "verdict.json")


def test_finalize_rejects_tampered_inputs(tmp_path: Path) -> None:
    split = _synthetic_split()
    expected = _expected_for(split)
    data_path = tmp_path / "run"
    bds.build_from_split(
        split, data_path, pairs_after_filter=len(split["test"]) + len(split["train"]),
        expected=expected, generator="test", generator_sha256="0" * 64,
        created_utc="2027-01-01T00:00:00+00:00", wall_s=0.1,
    )
    for k in range(2):
        start, end = epd.partition_shard(12, k, 2)
        _write_jsonl(
            data_path / epd.preds_filename(k, 2),
            [{"i": i, "prediction": "abcd"} for i in range(start, end)],
        )
    kwargs = {
        "root": tmp_path, "data_dir": "run", "out_dir": data_path, "shard_count": 2,
        "expected_sha256": expected["test_sha256"], "expected_rows": 12,
        "expected_subsets": {"grapheme_disjoint": 10, "overlap_free": 9,
                             "train_overlap": 2, "window_only": 1},
        "full_alignment": {"rows": 12, "cer": 0.0, "word_acc": 1.0},
    }
    # Wrong subset count expectation aborts.
    with pytest.raises(SystemExit):
        epd.finalize(**dict(kwargs, expected_subsets={
            "grapheme_disjoint": 9, "overlap_free": 9,
            "train_overlap": 3, "window_only": 0,
        }))
    # Tampered subset file fails the manifest sha.
    subset = data_path / bds.DISJOINT_FILE
    original = subset.read_text(encoding="utf-8")
    subset.write_text(original.replace('"novel row a"', '"novel row X"'),
                      encoding="utf-8")
    with pytest.raises(SystemExit):
        epd.finalize(**kwargs)
    subset.write_text(original, encoding="utf-8")
    # Wrong test sha fails.
    with pytest.raises(SystemExit):
        epd.finalize(**dict(kwargs, expected_sha256="0" * 64))
