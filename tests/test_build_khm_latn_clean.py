"""khm-latn clean corpus builder — synthetic rows only (no corpus text)."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import build_khm_latn_clean as blc  # noqa: E402

# Synthetic Khmer-block words (U+1780..U+17FF only) — never corpus rows.
W1, W2, W3, W4 = "\u1780", "\u1781", "\u1782", "\u1783"
W5, W6, W7, W8 = "\u1784", "\u1785", "\u1786", "\u1787"
W9, W10 = "\u1788", "\u1789"

RAW = [
    (W1, "ka"),        # clean
    (W2, "kha"),       # duplicate_target (shared with W4)
    (W3, "kh"),        # clean (no lexicon entry)
    (W4, "kha"),       # duplicate_target
    (W5, ""),          # empty_target
    (W6, "ab cd"),     # multi_token_target
    (W7 + "a", "chea"),  # non_khmer_source (Latin in source)
    (W8, "Chea"),      # non_latin_target (uppercase)
    (W9, "zzzzzz"),    # ipa_contradicted (lexicon reading is "chh")
    (W10, "nya"),      # clean
]
LEX = {W1: "kaa", W2: "khaa", W9: "chh", W10: "nyaa"}


def _classes() -> tuple[list[str], list[tuple[str, str]]]:
    return blc.classify_rows(RAW, LEX)


def test_norm_and_ipa_fold() -> None:
    assert blc.norm_source(" " + W1 + "\u200b ") == W1
    assert blc.norm_target("  pheasaea  ") == "pheasaea"
    assert blc.norm_target(" a   b ") == "a b"
    assert blc.strip_ipa("kʰaə") == "khaa"
    assert blc.strip_ipa("t ɨ v") == "tiv"
    assert blc.sim("abc", "abc") == 1.0


def test_filter_classes_and_counts() -> None:
    classes, clean = _classes()
    assert classes == [
        "clean",
        "duplicate_target",
        "clean",
        "duplicate_target",
        "empty_target",
        "multi_token_target",
        "non_khmer_source",
        "non_latin_target",
        "ipa_contradicted",
        "clean",
    ]
    assert clean == [(W1, "ka"), (W3, "kh"), (W10, "nya")]
    counts = {c: classes.count(c) for c in blc.FILTER_CLASSES}
    assert counts["clean"] == 3
    assert counts["empty_target"] == 1
    assert counts["multi_token_target"] == 1
    assert counts["non_khmer_source"] == 1
    assert counts["non_latin_target"] == 1
    assert counts["duplicate_target"] == 2
    assert counts["ipa_contradicted"] == 1
    assert sum(counts.values()) == len(RAW)


def test_classify_precedence() -> None:
    # multi-token wins over duplicate/ipa checks; non-Khmer source before
    # the target checks; empty target first
    tc = {"ab cd": 2}
    assert blc.classify(W1, "", tc, LEX) == "empty_target"
    assert blc.classify(W1, "ab cd", tc, LEX) == "multi_token_target"
    assert blc.classify(W1 + "x", "ka", tc, LEX) == "non_khmer_source"
    assert blc.classify(W1, "Ka", tc, LEX) == "non_latin_target"
    assert blc.classify(W1, "ka-", tc, LEX) == "non_latin_target"
    assert blc.classify(W1, "ab cd", {"ab cd": 2}, LEX) == "multi_token_target"
    assert blc.classify(W1, "dup", {"dup": 2}, LEX) == "duplicate_target"
    assert blc.classify(W9, "zzzzzz", {}, LEX) == "ipa_contradicted"
    assert blc.classify(W10, "nya", {}, LEX) == "clean"


def _splits() -> dict[str, list[dict]]:
    return {
        "train": [{"src": W1, "tgt": "ka"}, {"src": W2, "tgt": "kha"}],
        "val": [{"src": W3, "tgt": "kh"}],
        "test": [
            {"src": W10, "tgt": "nya"},
            {"src": W9, "tgt": "zzzzzz"},
            {"src": W5, "tgt": ""},
        ],
    }


def test_build_splits_and_multitest() -> None:
    multi = [
        {"src": f"<latn> {W1}", "tgt": "ka"},
        {"src": f"<latn> {W2}", "tgt": "kha"},
        {"src": f"<ipa> {W10}", "tgt": "nyaa"},
    ]
    result, outputs = blc.build(RAW, LEX, _splits(), multi)
    assert result["classes"]["clean"] == 3
    assert result["clean_rows"] == 3
    assert result["clean_ref_chars"] == sum(len(t) for t in ("ka", "kh", "nya"))
    assert result["splits"]["train"]["rows"] == 1
    assert result["splits"]["val"]["rows"] == 1
    assert result["splits"]["test"]["rows"] == 1
    train = [json.loads(x) for x in
             outputs["khm-latn-clean-train.jsonl"].decode().splitlines()]
    assert train == [{"src": W1, "tgt": "ka"}]
    test = [json.loads(x) for x in
            outputs["khm-latn-clean-test.jsonl"].decode().splitlines()]
    assert test == [{"src": W10, "tgt": "nya"}]
    mt = result["diagnostic_multitest_latn"]
    assert mt["rows"] == 1
    assert mt["classes_over_latn_arm"] == {"duplicate_target": 1, "clean": 1}
    mt_rows = [json.loads(x) for x in
               outputs["khm-latn-clean-multitest-latn.jsonl"].decode().splitlines()]
    assert mt_rows == [{"i": 0, "src": W1, "tgt": "ka"}]
    for name, meta in result["files"].items():
        assert meta["sha256"] == hashlib.sha256(outputs[name]).hexdigest()
        assert meta["bytes"] == len(outputs[name])


def test_build_is_deterministic() -> None:
    a, out_a = blc.build(RAW, LEX, _splits(), [])
    b, out_b = blc.build(RAW, LEX, _splits(), [])
    assert a == b
    assert out_a == out_b


def test_build_rejects_split_drift() -> None:
    splits = _splits()
    splits["train"] = splits["train"][:1]  # drop the duplicate row only
    blc.build(RAW, LEX, splits)  # still covers the clean set exactly (W2 dirty)
    splits_bad = _splits()
    splits_bad["train"] = []
    with pytest.raises(SystemExit):
        blc.build(RAW, LEX, splits_bad)


def _fixture_ckpt(tmp_path: Path) -> Path:
    ckpt = tmp_path / "ckpt"
    (ckpt / "khmer-translit/run-081-recovery").mkdir(parents=True)
    (ckpt / "khmer-mekongphon").mkdir()
    (ckpt / "run-090-khm-multi").mkdir()
    (ckpt / "khmer-translit/data_kh.csv").write_text(
        "\n".join(s for s, _ in RAW) + "\n", encoding="utf-8")
    (ckpt / "khmer-translit/data_rom.csv").write_text(
        "\n".join(t for _, t in RAW) + "\n", encoding="utf-8")
    for name, rows in _splits().items():
        (ckpt / f"khmer-translit/run-081-recovery/{name}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
            encoding="utf-8")
    lex_rows = [{"src": f"<ipa> {w}", "tgt": ipa} for w, ipa in LEX.items()]
    (ckpt / "khmer-mekongphon/mekongphon-ipa-all.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in lex_rows),
        encoding="utf-8")
    multi = [{"src": f"<latn> {W1}", "tgt": "ka"},
             {"src": f"<ipa> {W10}", "tgt": "nyaa"}]
    (ckpt / "run-090-khm-multi/khm-multi-test.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in multi),
        encoding="utf-8")
    return ckpt


def test_main_writes_counts_only_artifacts(tmp_path: Path) -> None:
    ckpt = _fixture_ckpt(tmp_path)
    out = tmp_path / "out"
    rc = blc.main(["--ckpt", str(ckpt), "--out", str(out),
                   "--skip-pins", "--skip-expect"])
    assert rc == 0
    manifest_text = (out / "MANIFEST.json").read_text(encoding="utf-8")
    manifest = json.loads(manifest_text)
    assert manifest["corpus"] == "khm-latn-clean"
    assert manifest["counts_only"] is True
    assert manifest["result"]["clean_rows"] == 3
    # counts only: no corpus target text in the manifest
    assert "zzzzzz" not in manifest_text
    assert "Chea" not in manifest_text
    sums = (out / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
    listed = {line.split("  ", 1)[1] for line in sums}
    assert listed == {
        "khm-latn-clean-train.jsonl",
        "khm-latn-clean-val.jsonl",
        "khm-latn-clean-test.jsonl",
        "khm-latn-clean-multitest-latn.jsonl",
        "MANIFEST.json",
    }
    for line in sums:
        digest, name = line.split("  ", 1)
        data = (out / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest
