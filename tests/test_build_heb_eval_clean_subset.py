"""Hebrew crown eval clean-subset builder — synthetic rows only (no corpus text)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import build_heb_eval_clean_subset as bhc  # noqa: E402


def _letter_run(seed: str, n: int) -> str:
    """Deterministic Hebrew-letter string of length n (synthetic)."""
    letters = "אבגדהוזחטיכלמנסעפצקרשת"
    out = "".join(letters[(i * 7 + ord(seed)) % len(letters)] for i in range(n))
    return out


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
        encoding="utf-8",
    )


def test_normalize_row_strips_crown_marks_including_maqaf() -> None:
    # base letters with niqqud, dagesh, shin dot and maqaf (U+05BE)
    key, letter = bhc.normalize_row("שָׁלוֹם־עוֹלָם")
    # maqaf U+05BE is a crown mark: stripped, leaving the consonants joined
    assert key == "שלוםעולם"
    assert letter == "שלוםעולם"


def test_normalize_row_collapses_whitespace_and_nfc() -> None:
    key, _letter = bhc.normalize_row("  א  ב\tג\n")
    assert key == "א ב ג"


def test_windows_of_short_rows_have_no_windows() -> None:
    assert bhc.windows_of("א" * 39) == ()
    assert len(bhc.windows_of("א" * 40)) == 1


def test_windows_of_stride_20_count() -> None:
    # length 60 -> starts 0 and 20 only (stride 20, 40-char window), distinct
    sixty = "א" * 20 + "ב" * 20 + "ג" * 20
    assert len(bhc.windows_of(sixty)) == 2
    # length 80 -> starts 0, 20, 40
    eighty = "א" * 20 + "ב" * 20 + "ג" * 20 + "ד" * 20
    assert len(bhc.windows_of(eighty)) == 3
    # identical-letter repeats collapse to one unique window
    assert len(bhc.windows_of("א" * 60)) == 1


def test_scan_overlap_counts_exact_window_and_free() -> None:
    exact = _letter_run("a", 25)
    long_row = _letter_run("b", 60)  # windows: [0:40], [20:60]
    free_row = _letter_run("c", 50)
    eval_texts = [exact, long_row, free_row, exact]  # last duplicates row 0 key
    train_texts = [
        exact,  # exact-row hit
        long_row[:40],  # 40-char window hit only (window [0:40])
    ]
    scan = bhc.scan_overlap(eval_texts, train_texts)
    assert scan["eval_rows"] == 4
    assert scan["eval_unique_keys"] == 3
    assert scan["rows_with_duplicate_key"] == 1
    assert scan["exact"]["hits"] == 2  # both duplicate rows of `exact`
    assert scan["exact"]["unique_keys_hit"] == 1
    assert scan["exact"]["rows_free"] == 2
    assert scan["exact"]["row_indices"] == [0, 3]
    assert scan["exact"]["row_letter_lens"] == [25, 25]
    assert scan["window"]["hit_windows"] == 1
    assert scan["window"]["row_hit_window_counts"] == [1]
    assert scan["window"]["rows_hit"] == 1
    assert scan["window"]["row_indices"] == [1]
    assert scan["both_exact_and_window"]["count"] == 0
    assert scan["overlap_free_rows"] == 1
    assert scan["overlap_free_row_indices"] == [2]
    assert scan["clean_exact_row_indices"] == [1, 2]
    assert sorted(scan["excluded_union_row_indices"]) == [0, 1, 3]


def test_scan_overlap_row_both_exact_and_window() -> None:
    text = _letter_run("d", 45)
    scan = bhc.scan_overlap([text], [text, text[:40]])
    assert scan["exact"]["row_indices"] == [0]
    assert scan["window"]["row_indices"] == [0]
    assert scan["both_exact_and_window"]["count"] == 1
    assert scan["overlap_free_rows"] == 0


def test_scan_overlap_ignores_marks_on_both_sides() -> None:
    # train has a pointed form; eval is the skeleton -> exact hit
    marked = "שָׁלוֹם"  # shin dot, qamats, holam
    scan = bhc.scan_overlap(["שלום"], [marked])
    assert scan["exact"]["hits"] == 1


def test_len_hist_and_hit_windows_hist_bins() -> None:
    assert bhc.len_hist([3, 19, 20, 39, 40, 79, 80, 111]) == {
        "lt20": 2,
        "20_39": 2,
        "40_79": 2,
        "ge80": 2,
    }
    assert bhc.hit_windows_hist([0, 1, 2, 3, 4, 9, 10]) == {
        "1": 1,
        "2_3": 2,
        "4_9": 2,
        "ge10": 1,
    }


def test_legacy_filter_keeps_only_2_to_512_undiacritized() -> None:
    # txt path: too short (1 letter), good (3 letters), too long (513)
    lines = ["א", "אבג", "ד" * 513]
    path = Path(__file__).resolve().parent / "_legacy_filter_tmp.txt"
    try:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        spec = {"format": "txt"}
        got = bhc.legacy_eval_texts(spec, path)
        assert len(got) == 1
        assert bhc.normalize_row(got[0])[0] == "אבג"
    finally:
        path.unlink(missing_ok=True)


def test_main_writes_subset_files_and_counts_only_manifest(tmp_path: Path) -> None:
    exact = _letter_run("e", 25)
    window_row = _letter_run("f", 60)
    free_row = _letter_run("g", 50)
    eval_rows = [
        {"src": exact, "tgt": exact},
        {"src": window_row, "tgt": window_row},
        {"src": free_row, "tgt": free_row},
    ]
    train_rows = [
        {"src": exact, "tgt": exact},
        {"src": window_row[:40], "tgt": window_row[:40]},
    ]
    test_path = tmp_path / "test.jsonl"
    train_path = tmp_path / "train.jsonl"
    _write_jsonl(test_path, eval_rows)
    _write_jsonl(train_path, train_rows)
    out_dir = tmp_path / "out"

    rc = bhc.main(
        [
            "--no-expect",
            "--test-file", str(test_path),
            "--train-file", str(train_path),
            "--out-dir", str(out_dir),
        ]
    )
    assert rc == 0
    manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["overlap"]["exact_row"]["hits"] == 1
    assert manifest["overlap"]["window_40_stride_20"]["hit_windows"] == 1
    assert manifest["overlap"]["overlap_free_rows"] == 1
    assert manifest["hit_rows"]["exact_row_indices"] == [0]
    assert manifest["hit_rows"]["window_row_indices"] == [1]
    assert manifest["hit_rows"]["excluded_union_row_indices"] == [0, 1]
    assert manifest["subsets"]["clean_exact"]["rows"] == 2
    assert manifest["subsets"]["clean"]["rows"] == 1
    # the clean subset file holds the verbatim source line of row 2
    clean_lines = (out_dir / "hebrew-v4-clean.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(clean_lines) == 1
    assert json.loads(clean_lines[0])["src"] == free_row
    # counts-only manifest must not carry corpus source text
    assert free_row not in (out_dir / "manifest.json").read_text(encoding="utf-8")


def test_pred_cache_subset_effect_scores_and_slices(tmp_path: Path) -> None:
    exact = _letter_run("h", 25)
    window_row = _letter_run("i", 60)
    free_row = _letter_run("j", 50)
    eval_texts = [exact, window_row, free_row]
    train_texts = [exact, window_row[:40]]
    scan = bhc.scan_overlap(eval_texts, train_texts)
    cache = tmp_path / "cache.jsonl"
    cache.write_text(
        "".join(
            json.dumps({"pred": p}, ensure_ascii=False) + "\n"
            for p in (exact, window_row, "")  # last row predicted empty -> all wrong
        ),
        encoding="utf-8",
    )
    out = bhc.pred_cache_subset_effect(cache, eval_texts, scan)
    assert out["full"]["rows"] == 3
    assert out["full"]["positions"] == 25 + 60 + 50
    assert out["full"]["der_pct"] == round(100.0 * 50 / 135, 4)
    assert out["clean_exact"]["rows"] == 2
    assert out["clean_exact"]["der_pct"] == round(100.0 * 50 / 110, 4)
    assert out["overlap_free"]["rows"] == 1
    assert out["overlap_free"]["der_pct"] == 100.0
    assert out["excluded_exact_rows"]["der_pct"] == 0.0
