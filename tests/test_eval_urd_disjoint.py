"""Skeleton-disjoint re-evaluation helpers — synthetic data only."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import eval_urd_disjoint as etd  # noqa: E402

REPO = Path(__file__).resolve().parent.parent


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
        encoding="utf-8",
    )


def _make_split(tmp_path: Path, *, full_rows: int = 4, indices: list[int] | None = None):
    """Synthetic pinned split: 4-row test file, subset = rows [1, 3]."""
    indices = [1, 3] if indices is None else indices
    split_dir = tmp_path / "urd-dia-evaldisjoint"
    split_dir.mkdir(parents=True)
    full_rows_list = [
        {"src": "a", "tgt": "x"},
        {"src": "b", "tgt": "y"},
        {"src": "c", "tgt": "z"},
        {"src": "d", "tgt": "w"},
    ][:full_rows]
    full_path = tmp_path / "test.jsonl"
    _write_jsonl(full_path, full_rows_list)
    full_lines = full_path.read_text(encoding="utf-8").splitlines()
    subset_path = split_dir / "urd-dia-test-disjoint.jsonl"
    subset_path.write_text(
        "".join(full_lines[i] + "\n" for i in indices), encoding="utf-8"
    )
    indices_path = split_dir / "urd-dia-test-disjoint.indices.json"
    indices_path.write_text(
        json.dumps({
            "split_id": etd.SPLIT_ID,
            "source": "data-diacrit/test.jsonl",
            "source_sha256": etd.sha256_file(full_path),
            "source_rows": len(full_rows_list),
            "rows": len(indices),
            "indices": indices,
        }, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    manifest = {
        "split_id": etd.SPLIT_ID,
        "sources": {"eval": {"sha256": etd.sha256_file(full_path)}},
        "counts": {
            "eval_rows": len(full_rows_list),
            "free_rows": len(indices),
        },
        "outputs": {
            "disjoint_split": {
                "file": subset_path.name,
                "rows": len(indices),
                "sha256": etd.sha256_file(subset_path),
            },
            "indices": {
                "file": indices_path.name,
                "rows": len(indices),
                "sha256": etd.sha256_file(indices_path),
            },
        },
    }
    (split_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return split_dir, full_path, manifest


def test_lev_and_row_cer() -> None:
    assert etd.lev("abc", "adc") == 1
    assert etd.lev("", "abc") == 3
    assert etd.lev("abc", "abc") == 0
    assert etd.row_cer("abc", "abc") == 0.0
    assert etd.row_cer("adc", "abc") == pytest.approx(1 / 3)
    assert etd.row_cer("ab", "") == 2.0
    assert etd.row_cer("", "") == 0.0


def test_summarize_cers_full_disjoint_and_overlap() -> None:
    cers = {0: 0.1, 1: 0.2, 2: 0.3, 3: 0.4}
    summary = etd.summarize_cers(cers, [1, 3], rows=4)
    assert summary["full_split"]["rows"] == 4
    assert summary["full_split"]["cer"] == 0.25
    assert summary["full_split"]["cer_pct"] == 25.0
    assert summary["full_split"]["exact_rows"] == 0
    assert summary["full_split"]["rows_excluded_from_disjoint"] == 2
    assert summary["disjoint_subset"] == {
        "rows": 2, "cer": 0.3, "cer_pct": 30.0, "exact_rows": 0,
    }
    assert summary["overlap_only"] == {
        "rows": 2, "cer": 0.2, "cer_pct": 20.0, "exact_rows": 0,
    }

    subset_only = etd.summarize_cers(cers, [1, 3], rows=None)
    assert set(subset_only) == {"disjoint_subset"}
    assert subset_only["disjoint_subset"]["cer"] == 0.3

    exact = etd.summarize_cers({0: 0.0, 1: 0.0, 2: 0.5, 3: 1.0}, [0, 2], rows=4)
    assert exact["disjoint_subset"]["exact_rows"] == 1
    assert exact["full_split"]["exact_rows"] == 2


def test_load_progress_cer_filters_lang_and_validates(tmp_path: Path) -> None:
    p = tmp_path / "eval_progress.jsonl"
    _write_jsonl(p, [
        {"lang": "he", "i": 0, "pred": "dummy"},
        {"lang": "ur", "i": 0, "cer": 0.1},
        {"lang": "ur", "i": 1, "cer": 0.0},
    ])
    assert etd.load_progress_cer(p, "ur", rows=2) == {0: 0.1, 1: 0.0}

    plain = tmp_path / "plain.jsonl"
    _write_jsonl(plain, [{"i": 0, "cer": 0.25}, {"i": 1, "cer": 0.5}])
    assert etd.load_progress_cer(plain, None, rows=2) == {0: 0.25, 1: 0.5}

    with pytest.raises(SystemExit):
        etd.load_progress_cer(plain, None, rows=3)

    dup = tmp_path / "dup.jsonl"
    _write_jsonl(dup, [{"i": 0, "cer": 0.1}, {"i": 0, "cer": 0.2}])
    with pytest.raises(SystemExit):
        etd.load_progress_cer(dup, None, rows=2)

    gap = tmp_path / "gap.jsonl"
    _write_jsonl(gap, [{"i": 0, "cer": 0.1}, {"i": 2, "cer": 0.2}])
    with pytest.raises(SystemExit):
        etd.load_progress_cer(gap, None, rows=2)


def test_load_split_and_verify_subset(tmp_path: Path) -> None:
    split_dir, full_path, manifest = _make_split(tmp_path)
    loaded_manifest, indices, meta = etd.load_split(split_dir)
    assert loaded_manifest == manifest
    assert indices == [1, 3]
    assert meta["split_id"] == etd.SPLIT_ID
    assert meta["rows_full"] == 4
    assert meta["rows_disjoint"] == 2
    assert meta["manifest_sha256"] == etd.sha256_file(split_dir / "manifest.json")
    assert meta["indices_sha256"] == manifest["outputs"]["indices"]["sha256"]
    assert meta["disjoint_sha256"] == manifest["outputs"]["disjoint_split"]["sha256"]

    assert etd.verify_disjoint_subset(
        split_dir, manifest, full_path, indices
    ) == 2

    # Tampered indices file fails the manifest sha check.
    idx_path = split_dir / manifest["outputs"]["indices"]["file"]
    idx_obj = json.loads(idx_path.read_text(encoding="utf-8"))
    idx_obj["indices"] = [1, 2]
    idx_path.write_text(json.dumps(idx_obj), encoding="utf-8")
    with pytest.raises(SystemExit):
        etd.load_split(split_dir)


def test_verify_subset_rejects_mismatched_and_nonidentical(tmp_path: Path) -> None:
    split_dir, full_path, manifest = _make_split(tmp_path)
    indices = [1, 3]

    other_full = tmp_path / "other.jsonl"
    other_full.write_text('{"src": "a", "tgt": "x"}\n', encoding="utf-8")
    with pytest.raises(SystemExit):
        etd.verify_disjoint_subset(split_dir, manifest, other_full, indices)
    bad_full = tmp_path / "bad_full.jsonl"
    bad_full.write_text(full_path.read_text(encoding="utf-8") + "{}", encoding="utf-8")
    with pytest.raises(SystemExit):
        etd.verify_disjoint_subset(split_dir, manifest, bad_full, indices)

    # Byte-identical check: replace subset line with another valid test row and
    # update the manifest sha so only the identity check can catch it.
    subset_path = split_dir / manifest["outputs"]["disjoint_split"]["file"]
    subset_path.write_text('{"src": "a", "tgt": "x"}\n{"src": "b", "tgt": "y"}\n',
                           encoding="utf-8")
    manifest["outputs"]["disjoint_split"]["sha256"] = etd.sha256_file(subset_path)
    with pytest.raises(SystemExit):
        etd.verify_disjoint_subset(split_dir, manifest, full_path, indices)


def test_subset_rows_and_test_rows(tmp_path: Path, monkeypatch) -> None:
    split_dir, full_path, manifest = _make_split(tmp_path)
    rows = etd.subset_rows(split_dir, manifest, [1, 3])
    assert rows == [(1, "b", "y"), (3, "d", "w")]

    monkeypatch.setattr(etd, "FULL_TEST_ROWS", 4)
    assert etd.test_rows(full_path) == [
        ("a", "x"), ("b", "y"), ("c", "z"), ("d", "w"),
    ]
    monkeypatch.setattr(etd, "FULL_TEST_ROWS", 5)
    with pytest.raises(SystemExit):
        etd.test_rows(full_path)


def test_use_existing_progress_reproduces_and_subsets(tmp_path: Path) -> None:
    root = tmp_path / "ckpt"
    root.mkdir()
    _write_jsonl(root / "p.jsonl", [
        {"i": 0, "cer": 0.1}, {"i": 1, "cer": 0.2},
        {"i": 2, "cer": 0.3}, {"i": 3, "cer": 0.4},
    ])
    spec = {
        "file": "p.jsonl", "lang": None, "rows": 4,
        "full_cer_expected": 0.25, "decode_source": "synthetic",
    }
    split_meta = {
        "split_id": etd.SPLIT_ID, "manifest_sha256": "m" * 64,
        "indices_sha256": "i" * 64, "disjoint_sha256": "d" * 64,
    }
    verdict = etd.use_existing_progress(
        "urd-vocalized-2.0", spec, root, [1, 3], split_meta, script_sha="s" * 64,
    )
    assert verdict["model"] == "urd-vocalized-2.0"
    assert verdict["metric"] == etd.METRIC
    assert verdict["source_file"] == "isx-training:/p.jsonl"
    assert verdict["source_sha256"] == etd.sha256_file(root / "p.jsonl")
    assert verdict["full_split"]["cer"] == 0.25
    assert verdict["disjoint_subset"]["cer"] == 0.3
    assert verdict["overlap_only"]["cer"] == 0.2
    assert verdict["full_split_verdict_reproduced"] == 0.25
    assert verdict["full_split_verdict_match"] is True
    assert verdict["evaluation_script_sha256"] == "s" * 64
    assert "corpus" not in json.dumps(verdict).lower()

    with pytest.raises(SystemExit):
        etd.use_existing_progress(
            "m", {**spec, "full_cer_expected": 0.30}, root, [1, 3], split_meta,
            script_sha="s" * 64,
        )


def test_artifact_verdict_full_and_disjoint_scope() -> None:
    spec = {"zip": "m.zip", "url": "https://example.invalid/m.zip",
            "sha256": "a" * 64, "size": 123}
    split_meta = {
        "split_id": etd.SPLIT_ID, "manifest_sha256": "m" * 64,
        "indices_sha256": "i" * 64, "disjoint_sha256": "d" * 64,
    }
    cers = {0: 0.1, 1: 0.2, 2: 0.3, 3: 0.4}
    full = etd.artifact_verdict(
        "urd-vocalized-2.1", spec, cers, 4, "full", [1, 3], split_meta,
        script_sha="s" * 64,
    )
    assert full["model"] == "urd-vocalized-2.1"
    assert full["artifact_file"] == "m.zip"
    assert full["artifact_sha256"] == "a" * 64
    assert full["decode_scope"] == "full"
    assert full["full_split"]["cer"] == 0.25
    assert full["disjoint_subset"]["cer"] == 0.3
    assert full["overlap_only"]["cer"] == 0.2

    dis = etd.artifact_verdict(
        "urd-vocalized-2.1", spec, cers, 2, "disjoint", [1, 3], split_meta,
        script_sha="s" * 64,
    )
    assert dis["decode_scope"] == "disjoint"
    assert dis["disjoint_subset"]["cer"] == 0.3
    assert "full_split" not in dis
    assert "overlap_only" not in dis


def test_artifact_specs_resolve_from_models_yaml() -> None:
    specs = etd.load_artifact_specs(REPO / "models.yaml")
    assert set(specs) == set(etd.ARTIFACT_MODELS)
    assert set(etd.PROGRESS) <= set(etd.ARTIFACT_MODELS)
    for model, spec in specs.items():
        assert spec["zip"].endswith(".zip"), model
        assert spec["url"].startswith(
            "https://github.com/interscript/interscript-models/releases/download/"
        ), model
        assert len(spec["sha256"]) == 64, model
        assert spec["size"] > 0, model
    assert specs["urd-vocalized-1.0"]["zip"] == "urd-diac-1.0-fp32.zip"
    assert specs["urd-vocalized-2.1"]["sha256"] == (
        "993a441144342db400f9db912f133cb992f9c593710d1e78d111729c6c8f5525"
    )
    assert specs["multi-vocalized-base-1.0-ur"]["zip"] == (
        "multi-vocalized-base-1.0-ur-int8-r2.zip"
    )


def test_artifact_specs_missing_model_raises(tmp_path: Path) -> None:
    path = tmp_path / "models.yaml"
    path.write_text("version: 1\nmodels:\n  urd-vocalized-1.0: {}\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        etd.load_artifact_specs(path)
