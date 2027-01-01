"""Synthetic unit tests for scripts/build_ara_sadeed_clean_subset.py (issue #622).

All strings here are hand-built dummies; no corpus text.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import build_ara_sadeed_clean_subset as builder  # noqa: E402

LETTERS = "ابتثجحخدذرزسشصضطظعغفقكلمنهوي"


def dummy(length: int, offset: int = 0) -> str:
    """Deterministic dummy letter stream (period 28) for window tests."""
    return "".join(LETTERS[(offset + i) % len(LETTERS)] for i in range(length))


def test_eval_index_keys_windows_and_mark_stripping() -> None:
    marked = "اَ" * 40  # 40 alefs with fatha -> marks stripped -> 40-letter stream
    short = dummy(10)  # shorter than the 40-char window
    other = dummy(60, 7)
    key_rows, window_rows, eval_windows, row_windows = builder.build_eval_index(
        [marked, short, other]
    )
    assert key_rows["ا" * 40] == [0]
    assert window_rows
    assert row_windows == [1, 0, 2]
    assert len(eval_windows) == 3
    assert "ا" * 40 in eval_windows


def test_scan_train_file_exact_window_and_unrelated(tmp_path: Path) -> None:
    eval_rows = [dummy(40, 0), dummy(60, 5), dummy(12)]
    key_rows, window_rows, _, _ = builder.build_eval_index(eval_rows)
    train = tmp_path / "train.txt"
    lines = [
        dummy(40, 0),  # exact row 0
        dummy(40, 5),  # row 1's first window (row 1 is 60 chars: offsets 5, 25)
        dummy(80, 14),  # offsets 14, 6, 26 -- shares no window with rows 0/1
    ]
    train.write_text("\n".join(lines) + "\n", encoding="utf-8")
    result = builder.scan_train_file(train, key_rows, window_rows)
    assert result["rows"] == 3
    assert result["exact_rows"] == {0}
    assert result["window_hit_rows"] == {0, 1}
    assert result["hit_windows"] == {dummy(40, 0), dummy(40, 5)}


def test_scan_train_file_window_hit_without_exact_row(tmp_path: Path) -> None:
    eval_rows = [dummy(40, 3)]
    key_rows, window_rows, _, _ = builder.build_eval_index(eval_rows)
    train = tmp_path / "train.txt"
    train.write_text(dummy(64, 3) + "\n", encoding="utf-8")
    result = builder.scan_train_file(train, key_rows, window_rows)
    assert result["exact_rows"] == set()
    assert result["window_hit_rows"] == {0}
    assert result["hit_windows"] == {dummy(40, 3)}


def test_subset_summary_first_hit_and_clean() -> None:
    scan = {
        "a.txt": {
            "rows": 1,
            "exact_rows": {1},
            "window_hit_rows": {0, 1},
            "hit_windows": {"w0", "w1"},
        },
        "b.txt": {
            "rows": 2,
            "exact_rows": set(),
            "window_hit_rows": {0, 2},
            "hit_windows": {"w1", "w2"},
        },
    }
    window_rows = {"w0": [0], "w1": [0, 1], "w2": [2]}
    summary = builder.subset_summary(
        scan, ["a.txt", "b.txt"], window_rows, eval_rows=4, eval_windows=3
    )
    assert summary["exact_rows"] == 1
    assert summary["hit_windows"] == 3
    assert summary["window_rows"] == 3
    assert summary["clean_indices"] == [3]
    assert summary["excluded_rows_sorted"] == [0, 1, 2]
    # first-hit attribution in file order
    assert summary["first_hit"]["a.txt"] == {"exact_rows": 1, "rows": 2, "windows": 2}
    assert summary["first_hit"]["b.txt"] == {"exact_rows": 0, "rows": 1, "windows": 1}
    # each distinct window counts once for each row it hits
    assert summary["rows_hit_windows"] == {0: 2, 1: 1, 2: 1}


def test_hit_hist_bins() -> None:
    assert builder.hit_hist([]) == {"1": 0, "2_3": 0, "4_9": 0, "ge10": 0}
    assert builder.hit_hist([1, 2, 3, 4, 9, 10, 20]) == {
        "1": 1,
        "2_3": 2,
        "4_9": 2,
        "ge10": 2,
    }


def test_read_alternates_first(tmp_path: Path) -> None:
    path = tmp_path / "multi.diac"
    path.write_text("كَلِمَة/كِلْمَة\n\nجُمْلَة\n", encoding="utf-8")
    assert builder.read_alternates_first(path) == ["كَلِمَة", "جُمْلَة"]


def test_windows_set_short_rows_have_no_windows() -> None:
    assert builder.windows_set([dummy(10)]) == set()
    assert len(builder.windows_set([dummy(40)])) == 1
    assert len(builder.windows_set([dummy(60)])) == 2


def test_keys_set_normalizes_marks_and_whitespace() -> None:
    assert builder.keys_set(["  اَ   بَ  "]) == {"ا ب"}
