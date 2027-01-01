#!/usr/bin/env python3
"""Skeleton-disjoint re-evaluation of the Urdu vocalization models (issue #620).

Re-scores the shipped `urd-vocalized-*` models (and the ur fold of
`multi-vocalized-base-1.0` / `-ur`) on the skeleton-disjoint subset built
by `scripts/build_urd_disjoint_split.py`: the 7,590 / 11,940 urd-dia
held-out rows whose normalized skeleton is absent from
`data-diacrit/train.jsonl` (4,350 overlap rows excluded).

Two sources of per-row scores, both under the unchanged WO37 protocol
(raw-char CER, greedy decode, row-mean):

  reuse     existing per-row CER progress files on the bucket
            (`run-096-urd-diac-distill`, `run-097-urd-diac-gold`,
            `run-098-multi-vocalized` — the training-eval decodes that
            produced the reported 0.03641 / 0.03632 / 0.03604 numbers);
            the full-split row-mean is asserted to reproduce the recorded
            verdict, then the same rows are restricted to the disjoint
            indices.
  artifact  inference with the shipped IMF zip artifacts (sha256-verified
            downloads from the GitHub Release URLs in models.yaml) through
            the repo Python runtime `interscript_ml.Model` — the exact
            CPU single-row-greedy runtime contract of the WO37 portfolio
            evaluation (run-056): pred = model.translate(src),
            cer = lev(pred, gold) / max(1, len(gold)), row-mean.
            Decodes the full 11,940-row test split by default and derives
            the disjoint subset from the pinned indices (so full-split and
            disjoint-subset rows share one decode). Resumable per-row
            progress; multiprocessing across rows.

Writes counts-only verdict JSONs plus per-row `{i, cer}` progress files
(numbers only, no corpus text) into the split directory on the bucket.
Never prints or persists corpus text.

Usage (HF Job; isx-training mounted at /ckpt, rhtse/jobs-artifacts
rababa-urdu-cc174b96 mounted at /data-rababa):

  python /repo/scripts/eval_urd_disjoint.py --mode all --workers 24
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import multiprocessing
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
RUNTIME_SRC = REPO / "runtime" / "src"

ISSUE = "interscript/interscript-models#620"
SPLIT_DIRNAME = "urd-dia-evaldisjoint"
METRIC = "wo37_raw_char_cer_row_mean"
DECODE_TEXT = (
    "greedy single-row, num_beams=1; raw-char CER = lev(pred, gold) / "
    "max(1, len(gold)); row-mean over rows (WO37 protocol)"
)

FULL_TEST_REL = "data-diacrit/test.jsonl"
FULL_TEST_SHA256 = "6d822ae70a383e5547ee82e841a65e83fac81ae47ff320999b8e6b101b1790bb"
FULL_TEST_ROWS = 11940
SPLIT_ID = "urd-dia-test-skeleton-disjoint-v1"

# Existing per-row CER progress files on isx-training (the decodes behind the
# reported full-split numbers). `full_cer_expected` is the recorded verdict.
PROGRESS = {
    "urd-vocalized-2.0": {
        "file": "run-096-urd-diac-distill/eval_progress.jsonl",
        "lang": None,
        "rows": 11940,
        "full_cer_expected": 0.03641,
        "decode_source": (
            "training-eval decode of the run-096 final checkpoint "
            "(ByT5-small clean-room distill student; torch greedy, the "
            "protocol that produced the reported 0.03641)"
        ),
    },
    "urd-vocalized-2.1": {
        "file": "run-097-urd-diac-gold/eval_progress.jsonl",
        "lang": None,
        "rows": 11940,
        "full_cer_expected": 0.03632,
        "decode_source": (
            "training-eval decode of the run-097 final checkpoint "
            "(ByT5-small direct-gold student; torch greedy, the protocol "
            "that produced the reported 0.03632)"
        ),
    },
    "multi-vocalized-base-1.0-ur": {
        "file": "run-098-multi-vocalized/eval_progress.jsonl",
        "lang": "ur",
        "rows": 11940,
        "full_cer_expected": 0.03604,
        "decode_source": (
            "training-eval decode of the run-098 final checkpoint "
            "(joint ByT5-base, ur fold; torch greedy, the protocol that "
            "produced the reported 0.03604)"
        ),
    },
}

# Shipped IMF artifacts (model ids resolved against models.yaml: filename,
# release URL, sha256, size). `multi-vocalized-base-1.0` (he fold) carries the
# same ur-fold metric from the same joint checkpoint; the ur-fold artifact is
# `multi-vocalized-base-1.0-ur`.
ARTIFACT_MODELS = (
    "urd-vocalized-1.0",
    "urd-vocalized-2.0",
    "urd-vocalized-2.1",
    "urd-vocalized-base-1.0",
    "urd-vocalized-int8static-1.0",
    "multi-vocalized-base-1.0-ur",
)
MODELS_YAML = REPO / "models.yaml"


def load_artifact_specs(models_yaml_path: Path = MODELS_YAML) -> dict[str, dict]:
    """Resolve the shipped artifact specs from models.yaml (single source)."""
    import yaml

    data = yaml.safe_load(Path(models_yaml_path).read_text(encoding="utf-8"))
    models = data.get("models", {})
    specs: dict[str, dict] = {}
    for model in ARTIFACT_MODELS:
        entry = models.get(model)
        if not entry:
            raise SystemExit(f"models.yaml has no entry for {model}")
        for field in ("filename", "url", "sha256", "size"):
            if not entry.get(field):
                raise SystemExit(f"models.yaml entry {model} lacks {field}")
        specs[model] = {
            "zip": entry["filename"],
            "url": entry["url"],
            "sha256": entry["sha256"],
            "size": int(entry["size"]),
        }
    return specs


CHUNK_SIZE = 64


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def lev(a: str, b: str) -> int:
    """Character-level Levenshtein distance (the WO37 protocol scorer)."""
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def row_cer(pred: str, gold: str) -> float:
    """Raw-char CER for one row: lev(pred, gold) / max(1, len(gold))."""
    return lev(pred, gold) / max(1, len(gold))


def load_split(split_dir: Path) -> tuple[dict, list[int], dict]:
    """Load and verify the pinned split manifest + indices."""
    manifest_path = split_dir / "manifest.json"
    if not manifest_path.is_file():
        raise SystemExit(f"split manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("split_id") != SPLIT_ID:
        raise SystemExit(f"unexpected split_id {manifest.get('split_id')!r}")
    idx_meta = manifest["outputs"]["indices"]
    idx_path = split_dir / idx_meta["file"]
    if not idx_path.is_file():
        raise SystemExit(f"indices file not found: {idx_path}")
    idx_sha = sha256_file(idx_path)
    if idx_sha != idx_meta["sha256"]:
        raise SystemExit(f"indices sha256 {idx_sha} != manifest {idx_meta['sha256']}")
    obj = json.loads(idx_path.read_text(encoding="utf-8"))
    indices = [int(i) for i in obj["indices"]]
    if len(indices) != idx_meta["rows"]:
        raise SystemExit(f"indices rows {len(indices)} != manifest {idx_meta['rows']}")
    if indices != sorted(set(indices)):
        raise SystemExit("indices not unique and ascending")
    if obj["source_rows"] != manifest["counts"]["eval_rows"]:
        raise SystemExit("indices source_rows != manifest eval_rows")
    meta = {
        "manifest_sha256": sha256_file(manifest_path),
        "indices_sha256": idx_sha,
        "split_id": manifest["split_id"],
        "disjoint_sha256": manifest["outputs"]["disjoint_split"]["sha256"],
        "source_eval_sha256": manifest["sources"]["eval"]["sha256"],
        "rows_full": manifest["counts"]["eval_rows"],
        "rows_disjoint": manifest["counts"]["free_rows"],
    }
    return manifest, indices, meta


def verify_disjoint_subset(split_dir: Path, manifest: dict,
                           full_test_path: Path, indices: list[int]) -> int:
    """Verify the pinned subset is byte-identical to the full test rows."""
    full_sha = sha256_file(full_test_path)
    if full_sha != manifest["sources"]["eval"]["sha256"]:
        raise SystemExit(
            f"full test sha256 {full_sha} != manifest {manifest['sources']['eval']['sha256']}"
        )
    subset_path = split_dir / manifest["outputs"]["disjoint_split"]["file"]
    if not subset_path.is_file():
        raise SystemExit(f"disjoint subset not found: {subset_path}")
    subset_sha = sha256_file(subset_path)
    if subset_sha != manifest["outputs"]["disjoint_split"]["sha256"]:
        raise SystemExit(f"subset sha256 {subset_sha} != manifest")
    full_lines = full_test_path.read_text(encoding="utf-8").splitlines()
    subset_lines = subset_path.read_text(encoding="utf-8").splitlines()
    if len(full_lines) != manifest["counts"]["eval_rows"]:
        raise SystemExit(f"full test lines {len(full_lines)} != manifest eval_rows")
    if len(subset_lines) != len(indices):
        raise SystemExit(f"subset lines {len(subset_lines)} != indices {len(indices)}")
    for k, idx in enumerate(indices):
        if subset_lines[k] != full_lines[idx]:
            raise SystemExit(f"subset row {k} is not byte-identical to test row {idx}")
    return len(subset_lines)


def test_rows(full_test_path: Path) -> list[tuple[str, str]]:
    """Parse the full test split into (src, tgt) pairs, WO37 protocol form."""
    rows: list[tuple[str, str]] = []
    for line in full_test_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        src = (row.get("src") or "").strip()
        gold = (row.get("tgt") or "").strip()
        if not src or not gold:
            continue
        rows.append((src, gold))
    if len(rows) != FULL_TEST_ROWS:
        raise SystemExit(f"parsed {len(rows)} test rows != expected {FULL_TEST_ROWS}")
    return rows


def subset_rows(split_dir: Path, manifest: dict, indices: list[int],
                ) -> list[tuple[int, str, str]]:
    """Parse the pinned disjoint subset into (source_index, src, tgt)."""
    subset_path = split_dir / manifest["outputs"]["disjoint_split"]["file"]
    lines = subset_path.read_text(encoding="utf-8").splitlines()
    out: list[tuple[int, str, str]] = []
    for k, line in enumerate(lines):
        row = json.loads(line)
        src = (row.get("src") or "").strip()
        gold = (row.get("tgt") or "").strip()
        if not src or not gold:
            raise SystemExit(f"empty src/tgt at subset row {k}")
        out.append((indices[k], src, gold))
    return out


def load_progress_cer(path: Path, lang: str | None, rows: int) -> dict[int, float]:
    """Read per-row CER JSONL (`{"i", "cer"}`; optional `lang` filter)."""
    out: dict[int, float] = {}
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            rec = json.loads(line)
            if lang is not None and rec.get("lang") != lang:
                continue
            i = int(rec["i"])
            if i in out:
                raise SystemExit(f"duplicate row index {i} in {path.name}")
            out[i] = float(rec["cer"])
    if len(out) != rows:
        raise SystemExit(f"{path.name}: {len(out)} rows != expected {rows}")
    if min(out) != 0 or max(out) != rows - 1:
        raise SystemExit(f"{path.name}: row indices do not cover 0..{rows - 1}")
    return out


def _stats(values: list[float]) -> dict:
    n = len(values)
    mean = sum(values) / n if n else 0.0
    return {
        "rows": n,
        "cer": round(mean, 6),
        "cer_pct": round(100 * mean, 4),
        "exact_rows": sum(1 for v in values if v == 0.0),
    }


def summarize_cers(cers: dict[int, float], indices: list[int],
                   rows: int | None = None) -> dict:
    """Full-split / disjoint-subset / overlap-only row-mean stats.

    When `rows` is None only the disjoint-subset block is computed (used
    when only the subset was decoded)."""
    id_set = set(indices)
    disjoint_vals = [cers[i] for i in indices]
    result: dict = {
        "disjoint_subset": _stats(disjoint_vals),
    }
    if rows is not None:
        full_vals = [cers[i] for i in range(rows)]
        overlap_vals = [cers[i] for i in range(rows) if i not in id_set]
        result["full_split"] = _stats(full_vals)
        result["overlap_only"] = _stats(overlap_vals)
        result["full_split"]["rows_excluded_from_disjoint"] = rows - len(indices)
    return result


def use_existing_progress(model: str, spec: dict, root: Path, indices: list[int],
                          split_meta: dict, *, script_sha: str) -> dict:
    """Re-score a model on the disjoint subset from its per-row CER progress."""
    src_path = root / spec["file"]
    if not src_path.is_file():
        raise SystemExit(f"progress file not found: {src_path}")
    cers = load_progress_cer(src_path, spec.get("lang"), spec["rows"])
    summary = summarize_cers(cers, indices, rows=spec["rows"])
    expected = spec["full_cer_expected"]
    reproduced = abs(summary["full_split"]["cer"] - expected) <= 1e-5
    if not reproduced:
        raise SystemExit(
            f"{model}: full-split mean {summary['full_split']['cer']} does not "
            f"reproduce recorded verdict {expected}"
        )
    src_sha = sha256_file(src_path)
    return {
        "model": model,
        "issue": ISSUE,
        "metric": METRIC,
        "decode_protocol": DECODE_TEXT,
        "decode_source": spec["decode_source"],
        "source_file": f"isx-training:/{spec['file']}",
        "source_sha256": src_sha,
        "source_rows": spec["rows"],
        "full_split_verdict_reproduced": expected,
        "full_split_verdict_match": True,
        **summary,
        "split_id": split_meta["split_id"],
        "split_manifest_sha256": split_meta["manifest_sha256"],
        "split_indices_sha256": split_meta["indices_sha256"],
        "disjoint_split_sha256": split_meta["disjoint_sha256"],
        "evaluation_script": "scripts/eval_urd_disjoint.py",
        "evaluation_script_sha256": script_sha,
    }


def _artifact_worker_init(zip_path: str, threads_per_worker: int) -> None:
    if str(RUNTIME_SRC) not in sys.path:
        sys.path.insert(0, str(RUNTIME_SRC))
    from interscript_ml.model import Model

    global _ARTIFACT_MODEL
    threads = threads_per_worker if threads_per_worker > 0 else None
    _ARTIFACT_MODEL = Model.load(zip_path, intra_op_num_threads=threads)


def _artifact_worker_decode(chunk: list[tuple[int, str, str]]) -> list[tuple[int, float]]:
    out: list[tuple[int, float]] = []
    for i, src, gold in chunk:
        pred = _ARTIFACT_MODEL.translate(src)
        out.append((i, row_cer(pred, gold)))
    return out


def download_artifact(model: str, spec: dict, work_dir: Path) -> Path:
    """Download + sha256/size verify a shipped artifact zip (idempotent)."""
    work_dir.mkdir(parents=True, exist_ok=True)
    dest = work_dir / spec["zip"]
    if (
        dest.is_file()
        and dest.stat().st_size == spec["size"]
        and sha256_file(dest) == spec["sha256"]
    ):
        return dest
    dest.unlink(missing_ok=True)
    import subprocess

    print(f"[eval-urd] downloading {model} {spec['zip']} ({spec['size']} B)", flush=True)
    subprocess.run(["curl", "-sSL", "-o", str(dest), spec["url"]], check=True)
    got_size = dest.stat().st_size
    got_sha = sha256_file(dest)
    if got_size != spec["size"] or got_sha != spec["sha256"]:
        raise SystemExit(
            f"{model}: artifact mismatch size {got_size} (want {spec['size']}) "
            f"sha256 {got_sha} (want {spec['sha256']})"
        )
    return dest


def _load_rows_jsonl(path: Path) -> dict[int, float]:
    out: dict[int, float] = {}
    if not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rec = json.loads(line)
            out[int(rec["i"])] = float(rec["cer"])
    return out


def decode_rows(zip_path: Path, rows: list[tuple[int, str, str]],
                rows_path: Path, *, workers: int, force: bool = False,
                threads_per_worker: int = 1) -> dict[int, float]:
    """Decode (i, src, gold) rows greedily with resumable per-row progress."""
    saved = {} if force else _load_rows_jsonl(rows_path)
    pending = [r for r in rows if r[0] not in saved]
    print(f"[eval-urd] {zip_path.name}: {len(saved)} saved, {len(pending)} pending "
          f"({len(rows)} total), workers={workers}", flush=True)
    rows_path.parent.mkdir(parents=True, exist_ok=True)
    if force:
        rows_path.unlink(missing_ok=True)
    t0 = time.time()
    if pending:
        chunks = [pending[k:k + CHUNK_SIZE] for k in range(0, len(pending), CHUNK_SIZE)]
        ctx = multiprocessing.get_context("spawn")
        with ProcessPoolExecutor(
            max_workers=max(1, min(workers, len(chunks))),
            mp_context=ctx,
            initializer=_artifact_worker_init,
            initargs=(str(zip_path), threads_per_worker),
        ) as pool:
            futures = [pool.submit(_artifact_worker_decode, chunk) for chunk in chunks]
            with rows_path.open("a", encoding="utf-8") as out:
                for n, fut in enumerate(as_completed(futures), 1):
                    for i, cer in fut.result():
                        saved[i] = cer
                        out.write(json.dumps({"i": i, "cer": round(cer, 6)}) + "\n")
                    if n % 10 == 0 or n == len(futures):
                        out.flush()
                        os.fsync(out.fileno())
                        elapsed = time.time() - t0
                        done = len(saved)
                        rate = (done - (len(rows) - len(pending))) / max(elapsed, 1e-9)
                        print(f"[eval-urd] {zip_path.name}: {done}/{len(rows)} "
                              f"chunks {n}/{len(futures)} {elapsed:.0f}s "
                              f"{rate:.2f} rows/s", flush=True)
    if len(saved) != len(rows):
        raise SystemExit(f"decoded {len(saved)} rows != expected {len(rows)}")
    return saved


def artifact_verdict(model: str, spec: dict, cers: dict[int, float],
                     rows_decoded: int, scope: str, indices: list[int],
                     split_meta: dict, *, script_sha: str) -> dict:
    summary = summarize_cers(
        cers, indices, rows=rows_decoded if scope == "full" else None,
    )
    return {
        "model": model,
        "issue": ISSUE,
        "metric": METRIC,
        "decode_protocol": DECODE_TEXT,
        "decode_source": (
            "shipped IMF artifact decoded through the repo Python runtime "
            "interscript_ml.Model (WO37 CPU ONNX single-row greedy contract, "
            "run-056 framework)"
        ),
        "artifact_file": spec["zip"],
        "artifact_url": spec["url"],
        "artifact_sha256": spec["sha256"],
        "artifact_bytes": spec["size"],
        "decode_scope": scope,
        **summary,
        "split_id": split_meta["split_id"],
        "split_manifest_sha256": split_meta["manifest_sha256"],
        "split_indices_sha256": split_meta["indices_sha256"],
        "disjoint_split_sha256": split_meta["disjoint_sha256"],
        "evaluation_script": "scripts/eval_urd_disjoint.py",
        "evaluation_script_sha256": script_sha,
    }


def write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"[eval-urd] wrote {path.name}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--mode", choices=["reuse", "artifact", "all"], default="all")
    ap.add_argument("--root", default=os.environ.get("E_ROOT", "/ckpt"))
    ap.add_argument("--split-dir", default=None)
    ap.add_argument("--data-root", default=os.environ.get("E_DATA_ROOT", "/data-rababa"))
    ap.add_argument("--work-dir", default=os.environ.get("E_WORK", "/tmp/urd-eval"))
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--threads-per-worker", type=int, default=1,
                    help="ORT intra-op threads per decode worker (0 = ORT default; "
                         "1 avoids oversubscription when workers run in parallel)")
    ap.add_argument("--models", default=None,
                    help="comma-separated model ids (default: all)")
    ap.add_argument("--scope", choices=["full", "disjoint"], default="full",
                    help="artifact decode scope: full split (derives disjoint) "
                         "or disjoint subset only")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--bench", type=int, default=0,
                    help="smoke timing only: decode the first N test rows per "
                         "artifact, print rows/s, write nothing to the split dir")
    args = ap.parse_args()

    root = Path(args.root)
    split_dir = Path(args.split_dir) if args.split_dir else root / SPLIT_DIRNAME
    data_root = Path(args.data_root)
    work_dir = Path(args.work_dir)
    script_sha = sha256_file(Path(__file__).resolve())
    wanted = [m.strip() for m in args.models.split(",") if m.strip()] if args.models else None

    manifest, indices, split_meta = load_split(split_dir)
    full_test_path = data_root / FULL_TEST_REL

    if args.bench:
        bench_rows = test_rows(full_test_path)[: args.bench]
        rows = [(i, src, gold) for i, (src, gold) in enumerate(bench_rows)]
        specs = load_artifact_specs()
        for model, spec in specs.items():
            if wanted and model not in wanted:
                continue
            zip_path = download_artifact(model, spec, work_dir)
            t0 = time.time()
            cers = decode_rows(zip_path, rows, work_dir / f"bench-{model}.jsonl",
                               workers=args.workers, force=True,
                               threads_per_worker=args.threads_per_worker)
            elapsed = time.time() - t0
            print(f"[eval-urd] BENCH {model}: {len(cers)} rows in {elapsed:.1f}s "
                  f"({len(cers) / max(elapsed, 1e-9):.2f} rows/s, "
                  f"workers={args.workers})", flush=True)
        return

    if args.mode in ("artifact", "all"):
        verify_disjoint_subset(split_dir, manifest, full_test_path, indices)

    try:
        from huggingface_hub import HfApi
    except ImportError:  # pragma: no cover
        HfApi = None

    if args.mode in ("reuse", "all"):
        for model, spec in PROGRESS.items():
            if wanted and model not in wanted:
                continue
            verdict = use_existing_progress(
                model, spec, root, indices, split_meta, script_sha=script_sha,
            )
            write_json(split_dir / f"verdict-{model}-disjoint-reuse.json", verdict)

    if args.mode in ("artifact", "all"):
        if args.scope == "full":
            full_rows = test_rows(full_test_path)
            rows: list[tuple[int, str, str]] = [
                (i, src, gold) for i, (src, gold) in enumerate(full_rows)
            ]
        else:
            rows = subset_rows(split_dir, manifest, indices)
        specs = load_artifact_specs()
        for model, spec in specs.items():
            if wanted and model not in wanted:
                continue
            zip_path = download_artifact(model, spec, work_dir)
            rows_path = split_dir / f"rows-{model}-artifact.jsonl"
            cers = decode_rows(zip_path, rows, rows_path, workers=args.workers,
                               force=args.force,
                               threads_per_worker=args.threads_per_worker)
            verdict = artifact_verdict(
                model, spec, cers, len(rows), args.scope, indices, split_meta,
                script_sha=script_sha,
            )
            write_json(split_dir / f"verdict-{model}-artifact.json", verdict)

    if HfApi is not None:
        with contextlib.suppress(Exception):
            HfApi(token=True)  # mounted-bucket writeback flushes on shutdown


if __name__ == "__main__":
    main()
