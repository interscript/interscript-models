# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""WO585 — Persian colloquial-register eval slice (cc-fa-web), issue #585.

Owner approval (2027-01-01): a colloquial-register evaluation slice from
the licence-clean/owner-approved source `cc-fa-web` (Common Crawl
CC-MAIN-2026-47 Persian web-register slice; LicenseRef-CommonCrawl-Terms
owner-reviewed/accepted for evaluation; OSCAR-fa suspended). The corpus
is NOT republished: rows live on the private bucket only, counts and
sha256 pins are recorded in git.

What this builds: a deterministic, pinned, sentence-like colloquial/web
eval slice derived from the 8 pinned cc-fa-web shards:

  rule: for each shard in source order, select documents whose 0-based
        index within the shard is divisible by STRIDE=16 (docs
        0,16,32,...); for each selected document take its FIRST
        qualifying line (split on "\\n"); keep at most PER_SHARD=250
        unique rows per shard -> 8 x 250 = 2,000 rows.
  row filter: whitespace-collapsed line ending in one of ".؟!"
        (sentence terminal), 22 <= Arabic letters <= 90, utf-8 bytes
        <= 200, >= 5 tokens, Arabic-letter fraction of non-space chars
        >= 0.6, no "http"/"www." substrings.
  dedupe: exact normalized text across the whole slice (first
        occurrence wins; a duplicate is skipped and the shard quota is
        filled by later documents).

The source `cc-fa-web` is raw web text with NO vocalization gold (the
slice records its harakat density as evidence): the WO585 per-row CER
protocol cannot be computed on it. This slice is the gold-free
register/routing probe of record:

  - router decisions on colloquial/web inputs (frozen router; t=0.98
    default-crown and t=0.5 pooled-optimal operating points)
  - both shipped checkpoints decoded under the lineage protocol
    (`wo585_fas_colloquial_infer_hf.py`)
  - cross-model disagreement, input-skeleton fidelity (any skeleton
    edit is a definite error; a lower bound), mark density, output
    length (`wo585_fas_colloquial_analyze_hf.py`)

Integrity checks done here:
  - cc-fa-web manifest sha256 + every shard sha256 + row count (6,912)
  - pinned eval decontam (acquisition FAS_PREP_LAW letter_norm,
    40-char stride-20 windows vs BOTH sides of the two pinned evals:
    run-089 poetry eval + run-076 docs test) — must be 0 hits
  - train overlap (#612 audit normalization: exact key + 40-char
    stride-20 windows vs crown train 445,869 and Ganjoor poetry train
    215,067) — counts + overlap-free indices reported

Outputs (bucket only; corpus text never enters git):
  /ckpt/wo-585-fas-router/colloquial/cc-fa-web-colloquial-eval.jsonl
  /ckpt/wo-585-fas-router/colloquial/manifest.json
  /ckpt/wo-585-fas-router/colloquial/overlap.json
  /ckpt/wo-585-fas-router/colloquial/SHA256SUMS.txt
  /ckpt/wo-585-fas-router/colloquial/SLICE_DONE

Usage (cpu-xl, detached):
  hf jobs uv run --flavor cpu-xl -d --timeout 4h -s HF_TOKEN \\
    -v hf://buckets/Interscript/isx-training:/ckpt:rw \\
    --name wo585-fas-colloquial-slice \\
    scripts/wo585_fas_colloquial_slice_hf.py
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import unicodedata
from pathlib import Path

ROOT = Path("/ckpt")
OUT = ROOT / "wo-585-fas-router/colloquial"
CCFA_DIR = ROOT / "run-098-fas-acquisition/cc-fa-web"
CCFA_MANIFEST_SHA = (
    "8b91273ddff7421cea245d8d4ab254575d12b3fb5f60ba2b05b2fccf166140a0"
)
SHARDS = [
    ("cc-fa-web-00000-of-00008.jsonl",
     "28f799afb8cd5847de103574e6ae7c8f673867bae18f04fcc5dbbe3b86796e5e"),
    ("cc-fa-web-00001-of-00008.jsonl",
     "7abe731e4e3a5a3826d7013b5f4463ec521c77177acbab4fd51adf78f7d8b9df"),
    ("cc-fa-web-00002-of-00008.jsonl",
     "36fa743cddc2969d7334534ca57797374bc46add030ec11f683b028a2d7ed8f9"),
    ("cc-fa-web-00003-of-00008.jsonl",
     "34d1f006e560e02e52b78e7504caa98c0840d32c4c7eb3c3a42c5bc4c0f8d406"),
    ("cc-fa-web-00004-of-00008.jsonl",
     "9bd89d1019bd51925db50678057161ff1d6b94d3a23df6e4f14af76bb84f5e26"),
    ("cc-fa-web-00005-of-00008.jsonl",
     "812fd3ff025c7ba42ab0c5e75e6f0dc4bd5676c91c91227be21385a92cfbc762"),
    ("cc-fa-web-00006-of-00008.jsonl",
     "45286a2365d07368a7832d3d5a59e50343fcaf7393a1016fc81976625515c479"),
    ("cc-fa-web-00007-of-00008.jsonl",
     "71441d229f174d8e9a63f4422ca43c8f40441fb53b8c45fb4a4df0bd085e6936"),
]
SHARD_ROWS = 6912
STRIDE = 16
PER_SHARD = 250
TARGET_ROWS = PER_SHARD * len(SHARDS)

POETRY_PATH = ROOT / "run-089-fas-poetry-eval/fas-poetry-eval.jsonl"
POETRY_SHA = "94f318f688b556bea7cb6011570c6d64043bf8b38c939e218199426ad49b48e6"
DOCS_PATH = ROOT / "run-076-fas-diac-retrain/test.jsonl"
DOCS_SHA = "67513aa16ec142abde1df2d1782d548aa84f3841c171150b53a7ba82cb60b95f"

CROWN_TRAIN_PATH = ROOT / "run-076-fas-diac-retrain/train.jsonl"
CROWN_TRAIN_ROWS = 445869
POETRY_TRAIN_GLOB = (
    "run-098-fas-acquisition/ganjoor-vocalized/"
    "ganjoor-vocalized-0000{}-of-00008.jsonl"
)
POETRY_TRAIN_ROWS = 215067

# Acquisition letter law (interscript-train acquisition/configs/fas.py
# FAS_PREP_LAW.letter_ranges) — the decontam normal form of record.
ARABIC_LETTER_RANGES = ((0x0621, 0x063A), (0x0641, 0x064A), (0x0671, 0x06D3))
LETTERS = frozenset(
    chr(c)
    for lo, hi in ARABIC_LETTER_RANGES
    for c in range(lo, hi + 1)
)
# Pinned-eval strip set (marks stripped for src derivation / density).
STRIP_MARKS = frozenset(chr(c) for c in range(0x064B, 0x0653)) | {"\u0670"}
_STRIP_TABLE = str.maketrans("", "", "".join(sorted(STRIP_MARKS)))
# #612 audit normalization (train-overlap law, same as WO585).
_NONLETTER_RE = re.compile(r"[\W\d_]+", re.UNICODE)
WINDOW = 40
WINDOW_STRIDE = 20

TERMINALS = ".؟!"


def log(msg: object) -> None:
    print("[wo585-coll]", msg, flush=True)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def count_letters(text: str) -> int:
    return sum(1 for c in text if c in LETTERS)


def normalize_line(raw: str) -> str:
    return " ".join(raw.split())


def qualifying_line(text: str) -> str | None:
    """Return the normalized line if it passes the pre-registered filter."""
    candidates = text.split("\n")
    for raw in candidates:
        t = normalize_line(raw)
        if not t:
            continue
        if t[-1] not in TERMINALS:
            continue
        nl = count_letters(t)
        if not (22 <= nl <= 90):
            continue
        if len(t.encode("utf-8")) > 200:
            continue
        tokens = t.split()
        if len(tokens) < 5:
            continue
        non_space = sum(1 for c in t if not c.isspace())
        if nl / max(1, non_space) < 0.6:
            continue
        if "http" in t or "www." in t:
            continue
        return t
    return None


def acquisition_letter_norm(text: str) -> str:
    """FAS_PREP_LAW.letter_norm: letters + single-spaced whitespace."""
    return re.sub(
        r"\s+", " ",
        "".join(c for c in text if c in LETTERS or c == " "),
    ).strip()


def acquisition_windows(norm: str) -> list[str]:
    """acquisition.charlaw.windows_of: range(0, max(1, len-size), stride)."""
    return [norm[i: i + WINDOW]
            for i in range(0, max(1, len(norm) - WINDOW), WINDOW_STRIDE)]


def strip_marks(text: str) -> str:
    return text.translate(_STRIP_TABLE)


def normalize_row(text: str) -> tuple[str, str]:
    """#612 audit row key + letter stream (verbatim WO585 normalization)."""
    stripped = strip_marks(text)
    s = unicodedata.normalize("NFC", stripped)
    key = " ".join(s.split())
    letter = " ".join(_NONLETTER_RE.sub(" ", s).split())
    return key, letter


def windows_of(letter: str) -> tuple[str, ...]:
    """#612 audit windows: inclusive range, stride 20 (WO585 law)."""
    if len(letter) < WINDOW:
        return ()
    return tuple(
        {letter[i:i + WINDOW]
         for i in range(0, len(letter) - WINDOW + 1, WINDOW_STRIDE)}
    )


def load_eval_rows(path: Path, expected_sha: str) -> list[tuple[str, str]]:
    got = sha256_file(path)
    if got != expected_sha:
        raise SystemExit(f"PIN FAIL: {path.name} sha {got} != {expected_sha}")
    rows: list[tuple[str, str]] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            rows.append((str(r.get("src") or ""), str(r.get("tgt") or "")))
    return rows


def build_slice() -> tuple[list[dict], dict]:
    manifest_path = CCFA_DIR / "manifest.json"
    got = sha256_file(manifest_path)
    if got != CCFA_MANIFEST_SHA:
        raise SystemExit(
            f"PIN FAIL: cc-fa-web manifest sha {got} != {CCFA_MANIFEST_SHA}"
        )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    pins = {s["file"]: s["sha256"] for s in manifest["shards"]}
    for shard_name, shard_sha in SHARDS:
        if pins.get(shard_name) != shard_sha:
            raise SystemExit(
                f"PIN FAIL: manifest shard pin {shard_name} "
                f"{pins.get(shard_name)} != {shard_sha}"
            )
    manifest_rows = {s["file"]: s["rows"] for s in manifest["shards"]}
    if any(rows != SHARD_ROWS for rows in manifest_rows.values()):
        raise SystemExit("PIN FAIL: manifest shard rows unexpected")
    log(f"cc-fa-web manifest verified (sha {got[:12]}...); "
        f"{len(pins)} shards pinned")

    rows: list[dict] = []
    seen: set[str] = set()
    per_shard: list[dict] = []
    for shard_name, shard_sha in SHARDS:
        path = CCFA_DIR / shard_name
        digest = hashlib.sha256()
        docs = 0
        strided = 0
        candidates = 0
        dup_skipped = 0
        accepted = 0
        with path.open("rb") as fh:
            for raw in fh:
                digest.update(raw)
                if not raw.strip():
                    continue
                doc_index = docs
                docs += 1
                if accepted >= PER_SHARD:
                    continue
                if doc_index % STRIDE != 0:
                    continue
                strided += 1
                rec = json.loads(raw)
                text = rec.get("text") or ""
                cand = qualifying_line(text)
                if cand is None:
                    continue
                candidates += 1
                if cand in seen:
                    dup_skipped += 1
                    continue
                seen.add(cand)
                rows.append({
                    "i": len(rows),
                    "src": cand,
                    "uri": rec.get("uri") or "",
                    "segment": rec.get("segment") or "",
                    "lang": rec.get("lang") or "",
                    "shard": shard_name,
                    "doc_index": doc_index,
                })
                accepted += 1
        shard_got = digest.hexdigest()
        if shard_got != shard_sha:
            raise SystemExit(
                f"PIN FAIL: {shard_name} sha {shard_got} != {shard_sha}"
            )
        if docs != SHARD_ROWS:
            raise SystemExit(
                f"PIN FAIL: {shard_name} rows {docs} != {SHARD_ROWS}"
            )
        per_shard.append({
            "file": shard_name, "sha256": shard_sha, "rows": docs,
            "docs_strided": strided, "candidates": candidates,
            "dup_skipped": dup_skipped, "accepted": accepted,
        })
        log(f"shard {shard_name}: docs={docs} strided={strided} "
            f"cand={candidates} dup={dup_skipped} accepted={accepted}")

    if len(rows) != TARGET_ROWS:
        raise SystemExit(f"slice rows {len(rows)} != target {TARGET_ROWS}")
    return rows, {"shards": per_shard}


def verify_decontam(rows: list[dict], poetry: list[tuple[str, str]],
                    docs: list[tuple[str, str]]) -> dict:
    """Acquisition-law window check vs BOTH sides of the two pinned evals."""
    eval_windows: set[str] = set()
    for pairs in (poetry, docs):
        for src, tgt in pairs:
            for side in (src, tgt):
                eval_windows.update(
                    acquisition_windows(acquisition_letter_norm(side))
                )
    window_hits: list[int] = []
    exact_key_hits: list[int] = []
    eval_keys: set[str] = set()
    for pairs in (poetry, docs):
        for src, tgt in pairs:
            for side in (src, tgt):
                key, _ = normalize_row(side)
                if key:
                    eval_keys.add(key)
    for r in rows:
        src = r["src"]
        norm = acquisition_letter_norm(src)
        if any(w in eval_windows
               for w in acquisition_windows(norm)):
            window_hits.append(r["i"])
        key, _ = normalize_row(src)
        if key in eval_keys:
            exact_key_hits.append(r["i"])
    log(f"decontam: eval windows={len(eval_windows)} "
        f"window_hits={len(window_hits)} exact_key_hits={len(exact_key_hits)}")
    return {
        "law": "acquisition FAS_PREP_LAW.letter_norm + windows_of "
               "(40-char windows, stride 20; range(0, max(1, len-40), 20)) "
               "vs BOTH sides of the two pinned evals",
        "eval_rows": {"poetry": len(poetry), "docs": len(docs)},
        "eval_windows": len(eval_windows),
        "window_hit_rows": len(window_hits),
        "window_hit_indices": window_hits,
        "exact_key_hit_rows": len(exact_key_hits),
        "exact_key_hit_indices": exact_key_hits,
    }


def train_overlap(rows: list[dict]) -> dict:
    """#612-law exact + window overlap vs crown train and poetry train."""
    key_to_rows: dict[str, list[int]] = {}
    window_to_rows: dict[str, list[int]] = {}
    for r in rows:
        key, letter = normalize_row(r["src"])
        if key:
            key_to_rows.setdefault(key, []).append(r["i"])
        for win in windows_of(letter):
            window_to_rows.setdefault(win, []).append(r["i"])

    def scan(paths: list[Path], expected_rows: int, tag: str) -> dict:
        exact: set[int] = set()
        window: set[int] = set()
        count = 0
        for path in paths:
            with path.open(encoding="utf-8") as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    r = json.loads(line)
                    s = r.get("src")
                    if not isinstance(s, str):
                        continue
                    count += 1
                    key, letter = normalize_row(s)
                    if not key:
                        continue
                    hits = key_to_rows.get(key)
                    if hits:
                        exact.update(hits)
                    for win in windows_of(letter):
                        wh = window_to_rows.get(win)
                        if wh:
                            window.update(wh)
        if count != expected_rows:
            raise SystemExit(
                f"train rows {count} != expected {expected_rows} ({tag})"
            )
        free = [r["i"] for r in rows
                if r["i"] not in exact and r["i"] not in window]
        out = {
            "train_rows": count,
            "exact_hit_rows": len(exact),
            "window_hit_rows": len(window),
            "overlap_free_rows": len(free),
            "exact_hit_indices": sorted(exact),
            "window_hit_indices": sorted(window),
            "overlap_free_indices": free,
        }
        log(f"overlap[{tag}]: exact={len(exact)} window={len(window)} "
            f"free={len(free)}")
        return out

    crown = scan([CROWN_TRAIN_PATH], CROWN_TRAIN_ROWS, "crown_train")
    poetry_paths = [ROOT / POETRY_TRAIN_GLOB.format(i) for i in range(7)]
    poetry = scan(poetry_paths, POETRY_TRAIN_ROWS, "poetry_train")
    return {
        "law": "portfolio-overlap-audit #612 normalization (fas strip "
               "U+064B-0652 + U+0670; NFC; whitespace collapse; 40-char "
               "stride-20 windows on the letter stream) — verbatim WO585",
        "slice_vs_crown_train": crown,
        "slice_vs_poetry_train": poetry,
    }


def length_stats(values: list[int]) -> dict:
    vs = sorted(values)
    if not vs:
        return {}
    n = len(vs)
    return {
        "min": vs[0],
        "median": vs[n // 2],
        "p90": vs[min(n - 1, int(n * 0.9))],
        "max": vs[-1],
    }


def main() -> None:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)

    poetry = load_eval_rows(POETRY_PATH, POETRY_SHA)
    docs = load_eval_rows(DOCS_PATH, DOCS_SHA)
    log(f"pinned evals loaded: poetry={len(poetry)} docs={len(docs)}")

    rows, build_meta = build_slice()
    log(f"slice built: rows={len(rows)}")

    dec = verify_decontam(rows, poetry, docs)
    if dec["window_hit_rows"] or dec["exact_key_hit_rows"]:
        raise SystemExit(
            f"DECONTAM FAIL: window={dec['window_hit_rows']} "
            f"exact={dec['exact_key_hit_rows']}"
        )

    ov = train_overlap(rows)
    (OUT / "overlap.json").write_text(
        json.dumps({"issue": "585", **ov}, ensure_ascii=False, indent=1)
        + "\n", encoding="utf-8",
    )

    slice_path = OUT / "cc-fa-web-colloquial-eval.jsonl"
    with slice_path.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    slice_sha = sha256_file(slice_path)

    chars = [len(r["src"]) for r in rows]
    byte_lens = [len(r["src"].encode("utf-8")) for r in rows]
    tokens = [len(r["src"].split()) for r in rows]
    letters = [count_letters(r["src"]) for r in rows]
    marks = [sum(1 for c in r["src"] if c in STRIP_MARKS) for r in rows]
    terminals = {
        "dot": sum(1 for r in rows if r["src"].endswith(".")),
        "exclaim": sum(1 for r in rows if r["src"].endswith("!")),
        "question": sum(1 for r in rows if r["src"].endswith("؟")),
    }
    zwnj_rows = sum(1 for r in rows if "\u200c" in r["src"])

    manifest = {
        "issue": "585",
        "campaign": "WO585 Persian two-model per-input router — "
                    "colloquial-register eval slice (gold-free probe)",
        "status": "PROTOTYPE — owner-approved evaluation slice; no release, "
                  "no version; corpus text stays on the private bucket, "
                  "never in git",
        "purpose": (
            "Gold-free colloquial/web register probe for the two-model "
            "fas-vocalized line: router decisions on colloquial inputs + "
            "both checkpoints' outputs under the lineage decode protocol. "
            "cc-fa-web carries NO vocalization gold, so the WO585 per-row "
            "CER / oracle / selection-capture protocol cannot be computed "
            "on it; the gold-CER acceptance row remains gated on a "
            "human-vocalized colloquial gold slice."
        ),
        "corpus_text_logged": False,
        "source": {
            "id": "cc-fa-web",
            "channel": "hf://buckets/Interscript/isx-training/"
                       "run-098-fas-acquisition/cc-fa-web/",
            "origin": "Common Crawl WET, crawl CC-MAIN-2026-47 "
                      "(WO94 OSCAR-fa substitute; deterministic stride "
                      "sample NSEG=500)",
            "manifest_sha256": CCFA_MANIFEST_SHA,
            "shards": build_meta["shards"],
            "license": "LicenseRef-CommonCrawl-Terms",
            "license_review": {
                "status": "owner-approved",
                "date": "2027-01-01",
                "scope": "evaluation-only colloquial-register slice; "
                         "corpus not republished (rows on the private "
                         "bucket; counts/sha256 only in git/PR)",
                "note": "Owner approval 2027-01-01 (interscript-models#585): "
                        "cc-fa-web (owners reviewed/accepted the "
                        "CommonCrawl terms) replaces the suspended "
                        "OSCAR-fa for the colloquial-register eval slice.",
            },
        },
        "selection": {
            "law": "deterministic; reproducible from the pinned shards "
                   "alone",
            "rule": f"per shard: docs with index % {STRIDE} == 0 (source "
                    f"order); per selected doc take its FIRST qualifying "
                    f"line (split on newline); keep the first {PER_SHARD} "
                    f"unique rows per shard -> {TARGET_ROWS} rows total",
            "row_filter": "whitespace-collapsed line ending in .؟! ; "
                          "22 <= Arabic letters <= 90 ; utf-8 bytes <= 200 ; "
                          "tokens >= 5 ; Arabic-letter fraction of non-space "
                          "chars >= 0.6 ; no 'http'/'www.' substring",
            "dedupe": "exact normalized text across the whole slice, first "
                      "occurrence wins (duplicates skipped; quota filled by "
                      "later documents)",
            "constants": {"stride": STRIDE, "per_shard": PER_SHARD,
                          "target_rows": TARGET_ROWS},
        },
        "file": {
            "path": "cc-fa-web-colloquial-eval.jsonl",
            "rows": len(rows),
            "sha256": slice_sha,
            "bytes": slice_path.stat().st_size,
            "row_shape": "{\"i\",\"src\",\"uri\",\"segment\",\"lang\","
                         "\"shard\",\"doc_index\"}",
        },
        "counts": {
            "rows": len(rows),
            "rows_per_shard": PER_SHARD,
            "shards": len(SHARDS),
        },
        "stats": {
            "chars": length_stats(chars),
            "utf8_bytes": length_stats(byte_lens),
            "tokens": length_stats(tokens),
            "arabic_letters": length_stats(letters),
            "harakat_marks_total": sum(marks),
            "harakat_density": round(sum(marks) / max(1, sum(letters)), 8),
            "rows_with_harakat": sum(1 for m in marks if m),
            "terminal_punctuation": terminals,
            "rows_with_zwnj": zwnj_rows,
            "unvocalized_evidence": "cc-fa-web is raw web text: harakat "
                                    "density above is sporadic orthographic "
                                    "marking, not a vocalization gold "
                                    "reference",
        },
        "decontam_vs_pinned_evals": dec,
        "train_overlap_summary": {
            "law": ov["law"],
            "crown_train": {k: ov["slice_vs_crown_train"][k] for k in
                            ("train_rows", "exact_hit_rows",
                             "window_hit_rows", "overlap_free_rows")},
            "poetry_train": {k: ov["slice_vs_poetry_train"][k] for k in
                             ("train_rows", "exact_hit_rows",
                              "window_hit_rows", "overlap_free_rows")},
            "indices_file": "overlap.json",
        },
        "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "elapsed_s": round(time.time() - t0, 1),
    }
    (OUT / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )

    sums = []
    for rel in ("cc-fa-web-colloquial-eval.jsonl", "manifest.json",
                "overlap.json"):
        sums.append(f"{sha256_file(OUT / rel)}  {rel}")
    (OUT / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n",
                                        encoding="utf-8")
    (OUT / "SLICE_DONE").write_text("ok\n", encoding="utf-8")
    log(f"done elapsed={time.time() - t0:.0f}s slice_sha={slice_sha[:12]}...")


if __name__ == "__main__":
    main()
