"""Synthetic unit tests for scripts/portfolio_overlap_audit.py (issue #612).

All strings here are hand-built dummies; no corpus text.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import portfolio_overlap_audit as audit  # noqa: E402

REPO = Path(__file__).resolve().parent.parent


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def _pair(eval_rows: list[dict], train_rows: list[dict], tmp_path: Path, **kw) -> dict:
    ev = tmp_path / "eval.jsonl"
    tr = tmp_path / "train.jsonl"
    _write_jsonl(ev, eval_rows)
    _write_jsonl(tr, train_rows)
    pair = {
        "id": "synthetic",
        "family": "synthetic",
        "models": [],
        "eval_label": "synthetic eval",
        "eval": [{"path": str(ev), "format": "jsonl", "src_field": "src"}],
        "train": [{"path": str(tr), "format": "jsonl", "src_field": "src"}],
        "unit": "line",
        "strip": "none",
    }
    pair.update(kw)
    return pair


def _manifest(*pairs: dict) -> dict:
    return {"audit": "synthetic", "issue": "612", "pairs": list(pairs)}


# --- normalization ---------------------------------------------------------


def test_strip_marks_per_language() -> None:
    # Arabic fatha U+064E is stripped; bare letters survive.
    assert audit.strip_marks("a\u064eb\u064ec", "ara") == "abc"
    # Fas strips U+0670; Urd keeps U+0654 (hamza above stays in the skeleton).
    assert audit.strip_marks("a\u0670b", "fas") == "ab"
    assert audit.strip_marks("a\u0654b", "urd") == "a\u0654b"
    # Hebrew: maqaf U+05BE stripped, qamats qatan U+05C7 stays.
    assert audit.strip_marks("a\u05beb", "heb") == "ab"
    assert audit.strip_marks("a\u05c7b", "heb") == "a\u05c7b"
    # Thai untouched.
    assert audit.strip_marks("\u0e01\u0e48", "none") == "\u0e01\u0e48"
    with pytest.raises(ValueError):
        audit.strip_marks("x", "klingon")


def test_normalize_row_key_and_letter_stream() -> None:
    key, letter = audit.normalize_row("  Abc,  def! 12 ghi\n", "none")
    assert key == "Abc, def! 12 ghi"
    assert letter == "Abc def ghi"
    # Marks stripped before both keys.
    key2, letter2 = audit.normalize_row("a\u064eb  c\u064ed", "ara")
    assert key2 == "ab cd"
    assert letter2 == "ab cd"


def test_windows_of_short_and_long() -> None:
    assert audit.windows_of("x" * 39) == ()
    assert audit.windows_of("x" * 40) == ("x" * 40,)
    s = "".join(chr(ord("a") + (i % 26)) for i in range(100))
    wins = audit.windows_of(s)
    # offsets 0, 20, 40, 60 -> 4 windows
    assert len(wins) == 4
    assert all(len(w) == 40 for w in wins)


# --- manifest run ----------------------------------------------------------


def test_run_manifest_line_pair_counts(tmp_path: Path) -> None:
    core = "shared core abcd efgh ijkl mnop qrst uvwx yz"
    assert len(core) == 44
    eval_rows = [
        {"src": "alpha beta gamma delta epsilon zeta eta theta iota kappa", "tgt": "x"},
        {"src": core, "tgt": "x"},
        {"src": "unique zzz", "tgt": "x"},
    ]
    train_rows = [
        {"src": "alpha beta gamma delta epsilon zeta eta theta iota kappa", "tgt": "x"},
        {"src": core + " tail", "tgt": "x"},
        {"src": "something else entirely", "tgt": "x"},
    ]
    pair = _pair(eval_rows, train_rows, tmp_path)
    out = audit.run_manifest(_manifest(pair), log=lambda *_: None)
    entry = out["pairs"][0]
    ov = entry["overlap"]
    assert entry["status"] == "OK"
    assert entry["eval_rows"] == 3
    assert entry["train"]["rows"] == 3
    # exact-row: only the first eval row is verbatim in train
    assert ov["exact_row"]["hits"] == 1
    assert ov["exact_row"]["rows_free"] == 2
    assert ov["exact_row"]["eval_unique_keys"] == 3
    assert ov["exact_row"]["unique_keys_hit"] == 1
    assert ov["exact_row"]["rows_with_duplicate_key"] == 0
    assert ov["exact_row"]["hit_row_letter_len"]["40_79"] == 1
    assert ov["exact_row"]["hit_row_letter_len_max"] == 56
    # windows: eval row 0 (56 chars, 1 window) and row 1 (44 chars, 1 window)
    win = ov["window_40_stride_20"]
    assert win["eval_windows"] == 2
    assert win["hit_windows"] == 2
    assert win["window_hit_rate"] == 1.0
    assert win["rows_hit"] == 2
    assert win["rows_free"] == 1
    assert win["rows_by_hit_windows"] == {"1": 2, "2_3": 0, "4_9": 0, "ge10": 0}
    assert win["max_hit_windows_per_row"] == 1
    # word overlap: 21 eval token occurrences / 21 unique types; 19 each hit
    w = ov["word"]
    assert w["eval_word_tokens"] == 21
    assert w["word_tokens_hit"] == 19
    assert w["eval_word_types"] == 21
    assert w["word_types_hit"] == 19
    assert w["rows_with_word_hit"] == 2
    # overlap-free: only row 2 (no exact hit, no window)
    assert ov["overlap_free_rows"] == 1
    assert ov["overlap_free_rate"] == 0.333333


def test_run_manifest_duplicate_eval_keys(tmp_path: Path) -> None:
    eval_rows = [{"src": "same row"}, {"src": "same row"}, {"src": "other row"}]
    train_rows = [{"src": "same row"}]
    pair = _pair(eval_rows, train_rows, tmp_path)
    out = audit.run_manifest(_manifest(pair), log=lambda *_: None)
    ov = out["pairs"][0]["overlap"]
    assert ov["exact_row"]["hits"] == 2
    assert ov["exact_row"]["eval_unique_keys"] == 2
    assert ov["exact_row"]["rows_with_duplicate_key"] == 1
    assert ov["exact_row"]["unique_keys_hit"] == 1


def test_run_manifest_per_train_file_attribution(tmp_path: Path) -> None:
    ev = tmp_path / "eval.jsonl"
    t1 = tmp_path / "first.jsonl"
    t2 = tmp_path / "second.jsonl"
    _write_jsonl(ev, [{"src": "alpha row"}, {"src": "beta row"}, {"src": "gamma row"}])
    _write_jsonl(t1, [{"src": "alpha row"}])
    _write_jsonl(t2, [{"src": "beta row"}])
    pair = {
        "id": "two-files",
        "family": "synthetic",
        "models": [],
        "eval_label": "synthetic",
        "eval": [{"path": str(ev), "format": "jsonl", "src_field": "src"}],
        "train": [
            {"path": str(t1), "format": "jsonl", "src_field": "src"},
            {"path": str(t2), "format": "jsonl", "src_field": "src"},
        ],
        "unit": "line",
        "strip": "none",
    }
    out = audit.run_manifest(_manifest(pair), log=lambda *_: None)
    entry = out["pairs"][0]
    by_file = entry["train_first_hit_by_file"]
    assert by_file["first.jsonl"]["exact_rows_first_hit"] == 1
    assert by_file["second.jsonl"]["exact_rows_first_hit"] == 1
    assert entry["overlap"]["exact_row"]["hits"] == 2


def test_run_manifest_word_pair(tmp_path: Path) -> None:
    eval_rows = [
        {"word": "aa", "phonemic": "p"},
        {"word": "bb", "phonemic": "p"},
        {"word": "cc", "phonemic": "p"},
    ]
    train_rows = [{"word": "aa", "phonemic": "p"}, {"word": "dd", "phonemic": "p"}]
    pair = _pair(eval_rows, train_rows, tmp_path, unit="word")
    pair["eval"][0]["src_field"] = "word"
    pair["train"][0]["src_field"] = "word"
    out = audit.run_manifest(_manifest(pair), log=lambda *_: None)
    ov = out["pairs"][0]["overlap"]
    assert ov["exact_row"]["hits"] == 1
    assert ov["window_40_stride_20"] is None
    assert ov["word"]["word_types_hit"] == 1
    assert ov["word"]["eval_word_types"] == 3
    assert ov["overlap_free_rows"] == 2


def test_run_manifest_dedupes_repeated_train_hits(tmp_path: Path) -> None:
    eval_rows = [{"src": "only row"}, {"src": "second row"}]
    train_rows = [{"src": "only row"}, {"src": "only row"}, {"src": "other"}]
    pair = _pair(eval_rows, train_rows, tmp_path)
    out = audit.run_manifest(_manifest(pair), log=lambda *_: None)
    assert out["pairs"][0]["overlap"]["exact_row"]["hits"] == 1


def test_run_manifest_gated_pair(tmp_path: Path) -> None:
    ev = tmp_path / "eval.jsonl"
    _write_jsonl(ev, [{"src": "a"}, {"src": "b"}])
    pair = {
        "id": "gated",
        "family": "g",
        "models": [],
        "eval_label": "gated eval",
        "eval": [{"path": str(ev), "format": "jsonl", "src_field": "src"}],
        "train": [],
        "unit": "line",
        "strip": "none",
        "gate": "no train file",
    }
    out = audit.run_manifest(_manifest(pair), log=lambda *_: None)
    entry = out["pairs"][0]
    assert entry["status"] == "GATED"
    assert entry["eval_rows"] == 2
    assert entry["gate"] == "no train file"
    assert "overlap" not in entry


def test_iter_rows_split_newlines_and_alternates(tmp_path: Path) -> None:
    jl = tmp_path / "a.jsonl"
    _write_jsonl(jl, [{"text": "para one\n\npara two"}])
    rows = list(
        audit.iter_rows(
            {"path": str(jl), "format": "jsonl", "src_field": "text", "split_newlines": True}
        )
    )
    assert rows == ["para one", "para two"]

    tx = tmp_path / "b.diac"
    tx.write_text("aa/bb cc/dd\n\nee ff\n", encoding="utf-8")
    rows = list(audit.iter_rows({"path": str(tx), "format": "txt", "alternates": "first"}))
    assert rows == ["aa cc", "ee ff"]


def test_output_contains_counts_only(tmp_path: Path) -> None:
    marker = "sentinelwordsalpha"
    pair = _pair([{"src": marker}], [{"src": marker}], tmp_path)
    out = audit.run_manifest(_manifest(pair), log=lambda *_: None)
    blob = json.dumps(out)
    assert marker not in blob
    summary = audit.summary_text(out)
    assert marker not in summary
    assert "synthetic" in summary


def test_file_records_carry_sha_and_bytes(tmp_path: Path) -> None:
    pair = _pair([{"src": "a"}], [{"src": "a"}], tmp_path)
    out = audit.run_manifest(_manifest(pair), log=lambda *_: None)
    for role in ("eval", "train"):
        rec = out["pairs"][0][role]["files"][0]
        assert rec["exists"] is True
        assert len(rec["sha256"]) == 64
        assert rec["bytes"] > 0


# --- HomoRich split --------------------------------------------------------


def test_homorich_pairs_filters_and_split() -> None:
    graphemes = ["ab", "cd", "", "efg", "x"] * 20
    phonemes = ["p1", "p2", "p3", "p4", "p5"] * 20
    pairs = audit.homorich_pairs(graphemes, phonemes)
    # rows with empty grapheme or 1-char grapheme are dropped
    assert len(pairs) == 60
    a = audit.split_homorich(pairs)
    b = audit.split_homorich(pairs)
    assert {k: len(v) for k, v in a.items()} == {"train": 58, "val": 1, "test": 1}
    assert a == b
    assert all(set(r) == {"src", "tgt"} for v in a.values() for r in v)


def test_homorich_split_fractions() -> None:
    pairs = [{"src": f"w{i}", "tgt": f"t{i}"} for i in range(250)]
    split = audit.split_homorich(pairs)
    assert {k: len(v) for k, v in split.items()} == {"train": 240, "val": 5, "test": 5}
    assert len({(r["src"], r["tgt"]) for v in split.values() for r in v}) == 250


# --- default manifest coverage ---------------------------------------------


def test_default_manifest_covers_every_models_yaml_entry() -> None:
    data = yaml.safe_load((REPO / "models.yaml").read_text(encoding="utf-8"))
    all_models = set(data["models"].keys())
    mentioned: set[str] = set()
    ids: set[str] = set()
    for pair in audit.DEFAULT_PORTFOLIO["pairs"]:
        assert pair["id"] not in ids, f"duplicate pair id {pair['id']}"
        ids.add(pair["id"])
        mentioned.update(pair["models"])
        if pair.get("gate"):
            assert pair["gate"]
        else:
            assert pair["eval"], pair["id"]
            assert pair["train"], pair["id"]
        for spec in pair.get("eval", []) + pair.get("train", []):
            assert spec["path"].startswith("/") or spec["path"].startswith(str(REPO))
            assert spec.get("format") in ("jsonl", "txt", "parquet")
    assert mentioned == all_models, sorted(all_models - mentioned)


def test_default_manifest_strip_sets_valid() -> None:
    for pair in audit.DEFAULT_PORTFOLIO["pairs"]:
        assert pair["strip"] in audit._MARK_SETS
        assert pair["unit"] in ("line", "word")


def test_write_word_jsonl_skips_empty_and_null(tmp_path: Path) -> None:
    dest = tmp_path / "words.jsonl"
    n = audit.write_word_jsonl(["aa", None, "", "  ", "bb"], dest)
    assert n == 2
    rows = [json.loads(line) for line in dest.read_text(encoding="utf-8").splitlines()]
    assert rows == [{"word": "aa"}, {"word": "bb"}]


def test_inspect_spec_reports_keys_only(tmp_path: Path) -> None:
    jl = tmp_path / "a.jsonl"
    _write_jsonl(jl, [{"src": "secretvalue", "tgt": "other"}])
    info = audit.inspect_spec({"path": str(jl), "format": "jsonl"})
    assert info["keys"] == ["src", "tgt"]
    assert info["src_field"] == "src"
    assert "secretvalue" not in json.dumps(info)
