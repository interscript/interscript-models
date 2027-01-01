"""Synthetic unit tests for scripts/eval_ara_sadeed_clean.py (issue #622).

All strings here are hand-built dummies; no corpus text.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "src"))

import eval_ara_sadeed_clean as ev  # noqa: E402

COUNT = {
    "words": 3,
    "letters": 10,
    "nvw": 0,
    "wer_total": 0,
    "wer_morph": 0,
    "der_total": 2,
    "der_morph": 1,
}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_split(tmp_path: Path, rows_r5: int = 3, rows_r7: int = 2) -> Path:
    out = tmp_path / "split"
    out.mkdir()
    outputs = {}
    subsets = {}
    for subset, rows in (("r5", rows_r5), ("r7", rows_r7)):
        indices = list(range(rows))
        name = f"clean-indices-{subset}.json"
        (out / name).write_text(
            json.dumps({"indices": indices, "rows": rows}) + "\n", encoding="utf-8"
        )
        outputs[f"clean_indices_{subset}"] = {
            "file": name,
            "rows": rows,
            "sha256": _sha(out / name),
        }
        subsets[subset] = {"subset": f"ara-sadeed-vs-{subset}", "clean_rows": rows}
    manifest = {
        "split_id": ev.SPLIT_ID,
        "sources": {"eval": {"rows": 4}},
        "outputs": outputs,
        "subsets": subsets,
    }
    (out / "manifest.json").write_text(json.dumps(manifest) + "\n", encoding="utf-8")
    return out


def test_load_split_verifies_manifest_and_indices(tmp_path: Path) -> None:
    split_dir = _write_split(tmp_path)
    manifest, subsets, manifest_sha = ev.load_split(split_dir)
    assert manifest["split_id"] == ev.SPLIT_ID
    assert manifest_sha == _sha(split_dir / "manifest.json")
    assert subsets["r5"]["clean_indices"] == [0, 1, 2]
    assert subsets["r5"]["clean_rows"] == 3
    assert subsets["r7"]["clean_indices"] == [0, 1]
    assert len(subsets["r5"]["excluded_indices"]) == 4 - 3
    # tampered indices file is refused
    (split_dir / "clean-indices-r5.json").write_text(
        json.dumps({"indices": [0, 1], "rows": 2}) + "\n", encoding="utf-8"
    )
    with pytest.raises(SystemExit):
        ev.load_split(split_dir)


def test_score_blocks_partitions_rows(tmp_path: Path) -> None:
    split_dir = _write_split(tmp_path, rows_r5=2, rows_r7=1)
    _, subsets, _ = ev.load_split(split_dir)
    counts = [COUNT, COUNT, None, {**COUNT, "der_total": 0}]
    blocks = ev.score_blocks(counts, subsets["r5"])
    full = blocks["full_set"]
    clean = blocks["clean_subset"]
    excluded = blocks["excluded_subset"]
    assert full["n"] == 4 and full["n_scored"] == 3 and full["n_skipped"] == 1
    assert clean["n"] == 2
    assert excluded["n"] == 2
    # clean is rows [0, 1] -> both non-None; excluded rows [2, 3] -> one None
    assert clean["n_scored"] == 2
    assert excluded["n_scored"] == 1
    assert clean["der_ce"] == 20.0  # 2 errors / 10 letters * 100
    assert excluded["der_ce"] == 0.0


def test_record_roundtrip_and_load_counts_file(tmp_path: Path) -> None:
    path = tmp_path / "counts.jsonl"
    records = [ev._record_of(0, COUNT), ev._record_of(1, None)]
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    loaded = ev.load_counts_file(path)
    assert loaded[0] == COUNT
    assert loaded[1] is None
    assert ev.load_counts_file(tmp_path / "missing.jsonl") == {}


def test_record_skips_are_numbers_only() -> None:
    rec = ev._record_of(7, None)
    assert rec == {"i": 7, "skipped": True}
    rec2 = ev._record_of(3, COUNT)
    assert rec2["i"] == 3 and rec2["der_total"] == 2
    assert set(rec2) == {"i", *ev.COUNT_FIELDS}


def test_read_frontier_predictions_alignment(tmp_path: Path) -> None:
    inputs = ["ا", "ب"]
    path = tmp_path / "preds.jsonl"
    path.write_text(
        "".join(
            json.dumps({"idx": i, "src": src, "student": f"p{i}", "teacher": f"t{i}"})
            + "\n"
            for i, src in enumerate(inputs)
        ),
        encoding="utf-8",
    )
    assert ev.read_frontier_predictions(path, "student", inputs, expected_rows=2) == [
        "p0",
        "p1",
    ]
    assert ev.read_frontier_predictions(path, "teacher", inputs, expected_rows=2) == [
        "t0",
        "t1",
    ]
    # wrong src fails alignment without printing corpus text
    with pytest.raises(SystemExit):
        ev.read_frontier_predictions(path, "student", ["ج", "ب"], expected_rows=2)
    # truncated file fails the row count check
    with pytest.raises(SystemExit):
        ev.read_frontier_predictions(path, "student", inputs, expected_rows=3)


def test_artifact_subset_map_covers_models_yaml() -> None:
    specs = ev.load_artifact_specs(REPO / "models.yaml")
    assert set(specs) == set(ev.ARTIFACT_SUBSETS)
    assert len(specs) == 16
    assert specs["ara-vocalized-plane-1.0"]["kind"] == "plane"
    assert specs["ara-vocalized-small-2.1"]["kind"] == "imf-v1"
    assert specs["ara-vocalized-1.0"]["parts"], "split teacher artifact"
    assert specs["ara-vocalized-1.0"]["subset"] == "r5"
    assert specs["ara-vocalized-2.0"]["subset"] == "r7"
    assert specs["ara-vocalized-plane-large-1.0"]["subset"] == "r7"
    assert specs["ara-vocalized-small-2.0-int8"]["subset"] == "r5"


def test_workers_for_bounds_large_artifacts() -> None:
    assert ev.workers_for({"size": 200_000_000}, 24) == 24
    assert ev.workers_for({"size": 200_000_000, "kind": "plane"}, 24) == 8
    assert ev.workers_for({"size": 1_400_000_000}, 24) == 24
    assert ev.workers_for({"size": 2_780_000_000}, 24) == 16
    assert ev.workers_for({"size": 2_780_000_000}, 4) == 4


def test_reuse_systems_are_pinned_to_assets() -> None:
    assets = {spec["asset"]: spec["sha256"] for spec in ev.REUSE_SYSTEMS.values()}
    assert len(assets) == 4
    assert len({s["sha256"] for s in ev.REUSE_SYSTEMS.values()}) == 4
    for spec in ev.REUSE_SYSTEMS.values():
        assert spec["subset"] in ("r5", "r7")
        assert spec["key"] in ("student", "teacher")
        assert spec["expected_full"]


def test_teacher_checkpoints_pinned() -> None:
    import eval_ara_sadeed_teachers as teachers

    assert set(teachers.TEACHERS) == {"ara-vocalized-1.0", "ara-vocalized-2.0"}
    assert teachers.TEACHERS["ara-vocalized-1.0"]["subset"] == "r5"
    assert teachers.TEACHERS["ara-vocalized-2.0"]["subset"] == "r7"
    assert teachers.TEACHERS["ara-vocalized-1.0"]["checkpoint"] == "run-006-morph"
    assert teachers.TEACHERS["ara-vocalized-2.0"]["checkpoint"] == "run-007-news"
    for spec in teachers.TEACHERS.values():
        assert len(spec["parts"]) == 2
        assert sum(int(p["size"]) for p in spec["parts"]) > 2_000_000_000
        assert all(len(p["sha256"]) == 64 for p in spec["parts"])
