"""Disjoint-split eval script — synthetic manifest/files only."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import eval_thai_disjoint as etd  # noqa: E402


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
        encoding="utf-8",
    )


def _manifest_and_split(tmp_path: Path) -> tuple[Path, Path, dict]:
    data = tmp_path / "run-080-thai-evaldisjoint"
    (data / "test-syllable").mkdir(parents=True)
    raw_rows = [
        {"word": "ab", "source": "s", "phonemic": "a b"},
        {"word": "cd", "source": "s", "phonemic": "c d \u02e7"},
    ]
    raw_path = data / "tha-phonemic-test.jsonl"
    marked_path = data / "test-syllable" / "tha-phonemic-test.jsonl"
    _write_jsonl(raw_path, raw_rows)
    _write_jsonl(marked_path, [
        {**r, "word": r["word"][0] + "|" + r["word"][1]} for r in raw_rows
    ])
    manifest = {
        "split_id": "test-disjoint-v1",
        "filter": "test filter",
        "sources": {
            "clean_split": {"file": "clean.jsonl", "sha256": "a" * 64},
            "lexicon": {"file": "lex.jsonl", "sha256": "b" * 64, "entries": 10},
        },
        "counts": {"lexicon_hit_rows": 2},
        "splits": {
            "raw": {
                "file": "tha-phonemic-test.jsonl",
                "rows": 2,
                "sha256": etd.sha256_file(raw_path),
                "input_transform": "none",
            },
            "marked": {
                "file": "test-syllable/tha-phonemic-test.jsonl",
                "rows": 2,
                "sha256": etd.sha256_file(marked_path),
                "input_transform": "marked",
                "marker": "|",
                "pythainlp_version": "5.3.5",
                "engine": "dict",
                "segmenter": "seg",
            },
        },
    }
    manifest_path = data / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return data, manifest_path, manifest


def test_resolve_path_relative_and_absolute() -> None:
    root = Path("/ckpt")
    assert etd.resolve_path(root, "run-080-thai-evaldisjoint") == (
        Path("/ckpt/run-080-thai-evaldisjoint"))
    assert etd.resolve_path(root, "/tmp/out.json") == Path("/tmp/out.json")


def test_resolve_and_verify_split(tmp_path: Path) -> None:
    data, manifest_path, _ = _manifest_and_split(tmp_path)
    split_path, meta, manifest = etd.resolve_split(manifest_path, data, "raw")
    assert split_path == data / "tha-phonemic-test.jsonl"
    assert manifest["split_id"] == "test-disjoint-v1"
    sha, rows = etd.verify_split_file(split_path, meta)
    assert sha == meta["sha256"]
    assert rows == [("ab", "a b"), ("cd", "c d \u02e7")]

    with pytest.raises(SystemExit):
        etd.verify_split_file(split_path, dict(meta, sha256="0" * 64))
    with pytest.raises(SystemExit):
        etd.verify_split_file(split_path, dict(meta, rows=3))
    with pytest.raises(SystemExit):
        etd.resolve_split(manifest_path, data, "missing")


def test_build_meta_records_transform_and_provenance(tmp_path: Path) -> None:
    data, manifest_path, manifest = _manifest_and_split(tmp_path)
    split_path, meta, _ = etd.resolve_split(manifest_path, data, "marked")
    sha, rows = etd.verify_split_file(split_path, meta)
    ckpt_dir = tmp_path / "run-080-thai-lex-v6a"
    ckpt_dir.mkdir()

    built = etd.build_meta(
        data_dir=data.name, manifest=manifest, kind="marked", split_meta=meta,
        split_sha=sha, rows=len(rows), ckpt_dir=ckpt_dir,
        latest_name="oepoch-3", model_label="tha-phonemic-1.0",
        script_path=Path(etd.__file__),
    )
    assert built["split"] == f"{data.name}/test-syllable/tha-phonemic-test.jsonl"
    assert built["split_kind"] == "marked"
    assert built["split_rows"] == 2
    assert built["split_sha256"] == sha
    assert built["disjoint_filter"] == "test filter"
    assert built["lexicon_entries"] == 10
    assert built["input_transform"] == "marked"
    assert built["marker"] == "|"
    assert built["pythainlp_version"] == "5.3.5"
    assert built["checkpoint"] == "oepoch-3"
    assert len(built["evaluation_script_sha256"]) == 64
    assert len(built["tone_metric_script_sha256"]) == 64

    raw_meta = manifest["splits"]["raw"]
    raw_built = etd.build_meta(
        data_dir=data.name, manifest=manifest, kind="raw", split_meta=raw_meta,
        split_sha=raw_meta["sha256"], rows=2, ckpt_dir=ckpt_dir,
        latest_name="oepoch-3", model_label="tha-phonemic-1.0",
        script_path=Path(etd.__file__),
    )
    assert raw_built["input_transform"] == "none"
    assert "marker" not in raw_built


def test_score_pairs_from_tone_metric_is_reused() -> None:
    verdict = etd.score_pairs([
        ("a b", "a b"),
        ("a c \u02e7", "a c \u02e7"),
        ("a d \u02e6", "a d \u02e8"),
    ])
    assert verdict["metric"] == "skeleton_aligned_tone_accuracy_v1"
    assert verdict["rows"] == 3
    assert verdict["phoneme_tokens"] == 8
    assert verdict["token_errors"] == 1
    assert verdict["per"] == 0.125
    assert verdict["tone"]["aligned_pairs"] == 6
    assert verdict["tone"]["tone_accuracy"] == round(5 / 6, 4)
    assert verdict["tone"]["gold_toned_pairs"] == 2
    assert verdict["tone"]["tone_accuracy_gold_toned"] == 0.5
