# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "numpy>=1.26",
#   "pyyaml>=6.0",
# ]
# ///
"""WO70 B9 — contamination audit: hebrew-v4 vs the Nakdimon external test set.

The shipped Hebrew artifacts were trained on hebrew-v4 (Nakdimon-derived
in-house assembly). This audit measures whether the external Nakdimon test
gold (tests/new/expected, 110 docs) shares any 40-character normalized
letter-stream window with hebrew-v4 train (or the in-house test.jsonl).

Window rule (same as the WO92 decontamination prep): keep Hebrew letters and
whitespace, collapse whitespace, strip; extract 40-char windows at stride 20.
Counts only are written — no corpus text enters the log or the output.

Dispatched on HF Jobs (cpu-upgrade, ~2 min):

    hf jobs uv run --flavor cpu-upgrade -d --timeout 1h \\
      -v hf://datasets/Interscript/hebrew-v4:/data:ro \\
      -v hf://buckets/Interscript/isx-training:/ckpt:rw \\
      tools/heb_b9_overlap_audit.py
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

REPO = Path(os.environ.get("REPO_DIR", "/repo"))
DATA = Path(os.environ.get("DATA_DIR", "/data"))
OUT = Path(os.environ.get("OUT_DIR", "/ckpt/heb-b9-overlap"))
WINDOW = 40
STRIDE = 20


def log(*args) -> None:
    print("[heb-b9-overlap]", *args, flush=True)


def normalize(text: str) -> str:
    import harness.nakdimon as nakdimon

    letters = nakdimon.HEBREW_LETTERS
    kept = "".join(c for c in nakdimon.strip_marks(text) if c in letters or c.isspace())
    return " ".join(kept.split())


def windows(norm: str) -> list[str]:
    if len(norm) < WINDOW:
        return [norm] if norm else []
    return [norm[i : i + WINDOW] for i in range(0, len(norm) - WINDOW + 1, STRIDE)]


def main() -> int:
    t0 = time.time()
    sys.path.insert(0, str(REPO / "src"))
    import harness.nakdimon as nakdimon

    work_dir = Path(os.environ.get("WORK_DIR", "/tmp/heb-b9-overlap-work"))
    gold_dir = nakdimon.fetch_gold(work_dir / "gold")
    docs = nakdimon.load_gold(gold_dir)
    test_windows: set[str] = set()
    for doc in docs:
        test_windows.update(windows(normalize(doc.text)))
    log(f"nakdimon gold docs={len(docs)} windows={len(test_windows)}")

    result: dict = {
        "audit": "hebrew-v4-vs-nakdimon-tests-new",
        "window_chars": WINDOW,
        "stride": STRIDE,
        "nakdimon_manifest_sha256": nakdimon.GOLD_MANIFEST_SHA256,
        "nakdimon_docs": len(docs),
        "nakdimon_windows": len(test_windows),
        "splits": {},
    }
    for split in ("train.jsonl", "test.jsonl"):
        path = DATA / split
        if not path.exists():
            result["splits"][split] = {"missing": True}
            continue
        rows = 0
        rows_with_hit = 0
        hits = 0
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                rows += 1
                row = json.loads(line)
                norm = normalize(row.get("tgt", ""))
                row_hits = sum(1 for w in windows(norm) if w in test_windows)
                if row_hits:
                    rows_with_hit += 1
                    hits += row_hits
        result["splits"][split] = {
            "rows": rows,
            "rows_with_hit": rows_with_hit,
            "hit_windows": hits,
        }
        log(split, "rows", rows, "rows_with_hit", rows_with_hit, "hits", hits)

    result["wall_s"] = round(time.time() - t0, 1)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "overlap.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
