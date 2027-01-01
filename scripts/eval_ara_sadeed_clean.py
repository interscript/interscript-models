#!/usr/bin/env python3
"""SadeedDiac-25 overlap-free clean-subset re-evaluation (issue #622).

Re-scores the Arabic diacritization models affected by the portfolio
audit overlap (issue #612, pairs ``ara-sadeed-vs-r5`` /
``ara-sadeed-vs-r7``) on the clean subsets built by
``scripts/build_ara_sadeed_clean_subset.py`` under the unchanged
campaign protocol: windowed zero-skip (1400-byte word-boundary windows,
greedy decode, haraqat projection), Misraj evaluator Total DER with
case endings and Morphological DER.

Two sources of per-row counts, neither of which writes corpus text:

  reuse     the published full-set prediction files behind the reported
            numbers (GitHub release ``frontier-predictions-v1``,
            sha256-verified): the full-set rescore must reproduce the
            recorded metric before the same rows are restricted to the
            clean subset (student families: small-1.0 / 2.0 / 2.1 /
            layerdrop; plus the in-run teacher reference columns).
  artifact  inference with the shipped IMF/plane zip artifacts from
            models.yaml (sha256- and size-verified downloads): full
            1,200-row decode through the repo runtimes
            (``interscript_ml.Model`` for seq2seq IMF;
            ``interscript.ml.plane.PlaneModel`` from interscript-py for
            plane zips), greedy, windowed at 1400 bytes. The full-set and
            clean-subset rows share one decode.

Per-row evaluator counts (numbers only: words / letters / error
counts) are written as JSONL to the bucket; verdict JSONs carry counts,
rates, sha256s and provenance only. Corpus text is never printed or
persisted.

Usage (HF Job; Interscript/arabic-r8 mounted at /data-arabic, bucket at
/ckpt, interscript-py checkout at /py):

  python3 scripts/eval_ara_sadeed_clean.py --mode reuse \\
      --split-dir /ckpt/wo101-ara-sadeed-622 --work-dir /tmp/ara-eval
  python3 scripts/eval_ara_sadeed_clean.py --mode artifact --workers 24 \\
      --split-dir /ckpt/wo101-ara-sadeed-622 --work-dir /tmp/ara-eval
  python3 scripts/eval_ara_sadeed_clean.py --mode artifact --bench 8
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import multiprocessing
import os
import platform
import sys
import time
import urllib.request
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
RUNTIME_SRC = REPO / "runtime" / "src"
HARNESS_SRC = REPO / "src"
for extra in (HARNESS_SRC, RUNTIME_SRC):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from sadeedbench.scoring import COUNT_FIELDS  # noqa: E402

ISSUE = "interscript/interscript-models#622"
SPLIT_ID = "ara-sadeed-clean-vs-r5-r7-v1"

EVAL_FILE = "sadeeddiac-25.parquet"
EVAL_SHA256 = "d727d08f1e18ac514526ad572c26d9647bdc08395ef9aceb8673c0f69fdd08a9"
EVAL_ROWS = 1200

WINDOW_BYTES = 1400
PROTOCOL = (
    "SadeedDiac-25 windowed zero-skip: strip diacritics, 1400-byte "
    "word-boundary windows (all 1,200 paragraphs are <=1310 bytes = one "
    "window), greedy decode, haraqat projection onto the input letters; "
    "Misraj evaluator Total DER with case endings (der_ce) and Morphological "
    "DER (der_morph), micro over scored rows"
)

# Shipped artifacts affected by the audit (r5-units lineage -> clean vs r5;
# r7 mix lineage -> clean vs r7). Model ids resolve through models.yaml.
ARTIFACT_SUBSETS = {
    "ara-vocalized-1.0": "r5",
    "ara-vocalized-small-1.0": "r5",
    "ara-vocalized-small-1.0-int8": "r5",
    "ara-vocalized-small-2.0": "r5",
    "ara-vocalized-small-2.0-int8": "r5",
    "ara-vocalized-small-2.1": "r5",
    "ara-vocalized-small-2.1-int8": "r5",
    "ara-vocalized-small-2.1-fp16": "r5",
    "ara-vocalized-small-int8static-2.1": "r5",
    "ara-vocalized-layerdrop-1.0": "r5",
    "ara-vocalized-layerdrop-1.0-int8": "r5",
    "ara-vocalized-layerdrop-1.0-int4": "r5",
    "ara-vocalized-2.0": "r7",
    "ara-vocalized-2.0-int8": "r7",
    "ara-vocalized-plane-1.0": "r7",
    "ara-vocalized-plane-large-1.0": "r7",
}

# Published prediction files behind the reported full-set numbers
# (release frontier-predictions-v1). `expected_full` is the recorded
# metric the full-set rescore must reproduce before subsetting.
FRONTIER_RELEASE_URL = (
    "https://github.com/interscript/interscript-models/releases/download/"
    "frontier-predictions-v1/"
)
REUSE_SYSTEMS = {
    "ara-vocalized-small-1.0": {
        "asset": "run-002-final_preds.jsonl",
        "sha256": "f362b5235c5734b395d61171ee488c13fae6cecc17e49e8f6609b84944cd6b4a",
        "key": "student",
        "subset": "r5",
        "models": ["ara-vocalized-small-1.0", "ara-vocalized-small-1.0-int8"],
        "expected_full": {"der_ce": 8.2576},
        "published": "der_student_fullset 8.259 (run-002, client 1.0)",
    },
    "ara-vocalized-small-2.0": {
        "asset": "run-006-r7-muon-final_preds.jsonl",
        "sha256": "d6825d377b564d96f1a242142014fbc0d28cad7c8b817d24cf2b0db388427b96",
        "key": "student",
        "subset": "r5",
        "models": ["ara-vocalized-small-2.0", "ara-vocalized-small-2.0-int8"],
        "expected_full": {"der_ce": 5.0821},
        "published": "der_student_fullset 5.0821 (run-006, 2.0)",
    },
    "ara-vocalized-small-2.1": {
        "asset": "run-007-r7-muon-6ep-final_preds.jsonl",
        "sha256": "f6f606195144e3e17fdc85eb558ae7d58e30b8c14876e7c26456575bf238e0d7",
        "key": "student",
        "subset": "r5",
        "models": [
            "ara-vocalized-small-2.1",
            "ara-vocalized-small-2.1-int8",
            "ara-vocalized-small-2.1-fp16",
            "ara-vocalized-small-int8static-2.1",
        ],
        "expected_full": {"der_ce": 4.5701},
        "published": "der_student_fullset 4.5701 (run-007, 2.1)",
    },
    "ara-vocalized-layerdrop-1.0": {
        "asset": "run-009-layerdrop-6ep-final_preds.jsonl",
        "sha256": "afb92146d49b405714a97d52312815bb4bbb9c20f49982295f294eeb3805a7fc",
        "key": "student",
        "subset": "r5",
        "models": [
            "ara-vocalized-layerdrop-1.0",
            "ara-vocalized-layerdrop-1.0-int8",
            "ara-vocalized-layerdrop-1.0-int4",
        ],
        "expected_full": {"der_ce": 5.784},
        "published": "der_student_fullset 5.784 (run-009, lite)",
    },
    "ara-vocalized-1.0-inrun-teacher": {
        "asset": "run-002-final_preds.jsonl",
        "sha256": "f362b5235c5734b395d61171ee488c13fae6cecc17e49e8f6609b84944cd6b4a",
        "key": "teacher",
        "subset": "r5",
        "models": [],
        "expected_full": {"der_ce": 2.5997},
        "published": (
            "in-run r6 teacher reference of run-002 (r6 verdict row: 2.5793; "
            "re-eval 2.5815); reference only"
        ),
    },
    "ara-vocalized-2.0-inrun-teacher": {
        "asset": "run-006-r7-muon-final_preds.jsonl",
        "sha256": "d6825d377b564d96f1a242142014fbc0d28cad7c8b817d24cf2b0db388427b96",
        "key": "teacher",
        "subset": "r7",
        "models": [],
        "expected_full": {"der_ce": 2.289},
        "published": (
            "in-run r7 teacher reference of run-006 (der_teacher_fullset 2.289; "
            "r7 verdict row 2.2864); reference only"
        ),
    },
}

CHUNK_SIZE = 16


def log(*args: object, **kwargs: object) -> None:
    print("[ara-eval]", *args, **kwargs)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def library_versions() -> dict:
    from importlib import metadata

    out: dict[str, str] = {"python": platform.python_version()}
    for pkg in ("numpy", "onnxruntime", "pyarrow", "pyyaml"):
        with contextlib.suppress(metadata.PackageNotFoundError):
            out[pkg] = metadata.version(pkg)
    return out


# ---------------------------------------------------------------------------
# Subset manifest + eval data
# ---------------------------------------------------------------------------


def load_split(split_dir: Path) -> tuple[dict, dict[str, dict], str]:
    """Load and verify the pinned clean-subset manifest."""
    manifest_path = split_dir / "manifest.json"
    if not manifest_path.is_file():
        raise SystemExit(f"split manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("split_id") != SPLIT_ID:
        raise SystemExit(f"unexpected split_id {manifest.get('split_id')!r}")
    eval_rows = int(
        manifest.get("sources", {}).get("eval", {}).get("rows", EVAL_ROWS)
    )
    subsets: dict[str, dict] = {}
    for subset in ("r5", "r7"):
        meta = manifest["outputs"][f"clean_indices_{subset}"]
        path = split_dir / meta["file"]
        if not path.is_file():
            raise SystemExit(f"indices file not found: {path}")
        got = sha256_file(path)
        if got != meta["sha256"]:
            raise SystemExit(f"{meta['file']} sha256 {got} != manifest")
        obj = json.loads(path.read_text(encoding="utf-8"))
        indices = [int(i) for i in obj["indices"]]
        if len(indices) != meta["rows"]:
            raise SystemExit(f"{meta['file']} rows {len(indices)} != manifest")
        if indices != sorted(set(indices)):
            raise SystemExit(f"{meta['file']} indices not unique and ascending")
        expected_rows = manifest["subsets"][subset]["clean_rows"]
        if len(indices) != expected_rows:
            raise SystemExit(f"{meta['file']} rows != manifest clean_rows")
        clean_set = set(indices)
        subsets[subset] = {
            "subset": f"ara-sadeed-vs-{subset}",
            "clean_indices": indices,
            "excluded_indices": [
                row for row in range(eval_rows) if row not in clean_set
            ],
            "clean_rows": len(indices),
            "excluded_rows": eval_rows - len(indices),
            "clean_indices_sha256": got,
            "manifest_subsets": manifest["subsets"][subset],
        }
    return manifest, subsets, sha256_file(manifest_path)


def load_eval(data_dir: Path) -> tuple[list[str], list[str]]:
    import pyarrow.parquet as pq

    eval_path = data_dir / EVAL_FILE
    if not eval_path.is_file():
        raise SystemExit(f"eval parquet not found: {eval_path}")
    if sha256_file(eval_path) != EVAL_SHA256:
        raise SystemExit("eval parquet sha256 mismatch")
    table = pq.read_table(eval_path)
    inputs = [str(x) for x in table.column("input").to_pylist()]
    golds = [str(x) for x in table.column("output").to_pylist()]
    if len(inputs) != EVAL_ROWS or len(golds) != EVAL_ROWS:
        raise SystemExit(f"eval rows {len(inputs)} != {EVAL_ROWS}")
    return inputs, golds


def _record_of(index: int, counts: dict | None) -> dict:
    if counts is None:
        return {"i": index, "skipped": True}
    return {"i": index, **counts}


def score_blocks(counts: list[dict | None], split: dict) -> dict:
    from sadeedbench.scoring import restrict, summarize_counts

    clean = restrict(counts, split["clean_indices"])
    excluded = restrict(counts, split["excluded_indices"])
    return {
        "full_set": {
            **summarize_counts(counts),
            "rows": EVAL_ROWS,
            "subset": "full SadeedDiac-25 (1,200 paragraphs)",
        },
        "clean_subset": {
            **summarize_counts(clean),
            "rows": split["clean_rows"],
            "subset": split["subset"],
            "excluded_rows": split["excluded_rows"],
            "clean_indices_sha256": split["clean_indices_sha256"],
        },
        "excluded_subset": {
            **summarize_counts(excluded),
            "rows": split["excluded_rows"],
            "subset": f"{split['subset']} overlap rows (exact or 40-char window hit)",
        },
    }


# ---------------------------------------------------------------------------
# reuse mode: published per-row prediction files
# ---------------------------------------------------------------------------


def fetch_frontier_asset(work_dir: Path, spec: dict) -> Path:
    dest = work_dir / "frontier" / spec["asset"]
    if dest.is_file() and sha256_file(dest) == spec["sha256"]:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    url = FRONTIER_RELEASE_URL + spec["asset"]
    log("GET", url)
    with urllib.request.urlopen(url, timeout=300) as resp, dest.open("wb") as fh:
        while chunk := resp.read(1 << 20):
            fh.write(chunk)
    got = sha256_file(dest)
    if got != spec["sha256"]:
        raise SystemExit(f"{spec['asset']} sha256 {got} != pinned")
    return dest


def read_frontier_predictions(
    path: Path, key: str, inputs: list[str], expected_rows: int = EVAL_ROWS,
) -> list[str]:
    """Read one prediction column; verify row alignment against the eval."""
    preds: list[str] = []
    for index, line in enumerate(path.read_text(encoding="utf-8").splitlines()):
        if not line.strip():
            continue
        rec = json.loads(line)
        if int(rec.get("idx", -1)) != index:
            raise SystemExit(f"{path.name} row {index}: idx mismatch")
        if index >= expected_rows:
            raise SystemExit(f"{path.name}: more than {expected_rows} rows")
        if rec.get("src") != inputs[index]:
            raise SystemExit(f"{path.name} row {index}: src does not match eval input")
        value = rec.get(key)
        if not isinstance(value, str):
            raise SystemExit(f"{path.name} row {index}: missing {key!r}")
        preds.append(value)
    if len(preds) != expected_rows:
        raise SystemExit(f"{path.name}: {len(preds)} rows != {expected_rows}")
    return preds


def run_reuse(
    split_dir: Path, data_dir: Path, work_dir: Path, *, systems: list[str] | None,
) -> None:
    from sadeedbench.scoring import per_item_counts

    _manifest, subsets, manifest_sha = load_split(split_dir)
    inputs, golds = load_eval(data_dir)
    script_sha = sha256_file(Path(__file__).resolve())

    for name, spec in REUSE_SYSTEMS.items():
        if systems and name not in systems:
            continue
        t0 = time.time()
        asset_path = fetch_frontier_asset(work_dir, spec)
        preds = read_frontier_predictions(asset_path, spec["key"], inputs)
        counts = per_item_counts(preds, golds)
        split = subsets[spec["subset"]]
        scored = score_blocks(counts, split)
        full = scored["full_set"]
        for field, expected in spec["expected_full"].items():
            if abs(full[field] - expected) > 0.00005:
                raise SystemExit(
                    f"{name}: full-set rescore {field}={full[field]} != recorded {expected}"
                )
        counts_name = f"reuse-{name}.counts.jsonl"
        counts_path = split_dir / counts_name
        counts_path.write_text(
            "".join(
                json.dumps(_record_of(i, c)) + "\n" for i, c in enumerate(counts)
            ),
            encoding="utf-8",
        )
        verdict = {
            "system": name,
            "issue": ISSUE,
            "models": spec["models"],
            "role": "published-prediction rescore",
            "published": spec["published"],
            "protocol": PROTOCOL,
            "source": {
                "release": "frontier-predictions-v1",
                "asset": spec["asset"],
                "asset_sha256": spec["sha256"],
                "column": spec["key"],
                "prediction_file_url": FRONTIER_RELEASE_URL + spec["asset"],
            },
            "split_id": SPLIT_ID,
            "manifest_sha256": manifest_sha,
            "counts_file": counts_name,
            "counts_sha256": sha256_file(counts_path),
            "full_set_expected": spec["expected_full"],
            "full_set_reproduced": True,
            **scored,
            "script_sha256": script_sha,
            "library_versions": library_versions(),
            "wall_s": round(time.time() - t0, 1),
        }
        out = split_dir / f"verdict-reuse-{name}.json"
        out.write_text(
            json.dumps(verdict, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        log(
            "reuse",
            name,
            f"full der_ce={full['der_ce']} der_morph={full['der_morph']}",
            f"clean({split['subset']} n={split['clean_rows']}) "
            f"der_ce={scored['clean_subset']['der_ce']} "
            f"der_morph={scored['clean_subset']['der_morph']}",
            flush=True,
        )


# ---------------------------------------------------------------------------
# artifact mode: shipped zip decode through the runtimes
# ---------------------------------------------------------------------------


def load_artifact_specs(models_yaml: Path) -> dict[str, dict]:
    import yaml

    data = yaml.safe_load(models_yaml.read_text(encoding="utf-8"))
    models = data["models"]
    specs: dict[str, dict] = {}
    for model, subset in ARTIFACT_SUBSETS.items():
        entry = models.get(model)
        if not entry:
            raise SystemExit(f"models.yaml has no entry for {model}")
        parts = entry.get("parts") or []
        required = ("filename", "sha256", "size") if parts else (
            "filename",
            "url",
            "sha256",
            "size",
        )
        for field in required:
            if not entry.get(field):
                raise SystemExit(f"models.yaml entry {model} lacks {field}")
        specs[model] = {
            "model": model,
            "subset": subset,
            "zip": entry["filename"],
            "url": entry.get("url"),
            "sha256": entry["sha256"],
            "size": int(entry["size"]),
            "precision": entry.get("precision"),
            "kind": entry.get("kind") or "imf-v1",
            "parts": parts,
            "published_metrics": [
                {"name": m["name"], "value": m["value"]}
                for m in entry.get("metrics", [])
            ],
        }
    return specs


def _download(url: str, dest: Path, expected_size: int | None = None) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    success = False
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=600) as resp, tmp.open("wb") as fh:
                while chunk := resp.read(1 << 20):
                    fh.write(chunk)
            if expected_size is not None and tmp.stat().st_size != expected_size:
                raise OSError(
                    f"size {tmp.stat().st_size} != expected {expected_size}"
                )
            tmp.replace(dest)
            success = True
            break
        except Exception as exc:  # pragma: no cover - network path
            last_error = exc
            log(f"download attempt {attempt + 1} failed: {type(exc).__name__}")
            time.sleep(5 * (attempt + 1))
    if not success:
        raise SystemExit(f"download failed: {url}: {type(last_error).__name__}")


def fetch_artifact(spec: dict, work_dir: Path) -> Path:
    """Download + verify the shipped artifact (parts concatenated if split)."""
    dest = work_dir / "artifacts" / spec["model"] / spec["zip"]
    if (
        dest.is_file()
        and dest.stat().st_size == spec["size"]
        and sha256_file(dest) == spec["sha256"]
    ):
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    if spec["parts"]:
        part_paths = []
        for index, part in enumerate(spec["parts"]):
            part_path = dest.parent / f"{spec['zip']}.part-{index:02d}"
            if (
                not part_path.is_file()
                or part_path.stat().st_size != int(part["size"])
                or sha256_file(part_path) != part["sha256"]
            ):
                log(f"GET part {index}/{len(spec['parts'])} {spec['model']}")
                _download(part["url"], part_path, int(part["size"]))
                got = sha256_file(part_path)
                if got != part["sha256"]:
                    raise SystemExit(f"{spec['model']} part {index} sha256 mismatch")
            part_paths.append(part_path)
        with dest.open("wb") as out:
            for part_path in part_paths:
                with part_path.open("rb") as fh:
                    while chunk := fh.read(1 << 20):
                        out.write(chunk)
    else:
        log(f"GET {spec['model']} {spec['zip']} ({spec['size']} B)")
        _download(spec["url"], dest, spec["size"])
    got_size = dest.stat().st_size
    got_sha = sha256_file(dest)
    if got_size != spec["size"] or got_sha != spec["sha256"]:
        raise SystemExit(
            f"{spec['model']}: artifact mismatch size {got_size} (want {spec['size']}) "
            f"sha256 {got_sha} (want {spec['sha256']})"
        )
    return dest


def _worker_init(
    zip_path: str, kind: str, py_src: str, threads_per_worker: int
) -> None:
    global _MODEL, _KIND
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    for extra in (HARNESS_SRC, RUNTIME_SRC):
        if str(extra) not in sys.path:
            sys.path.insert(0, str(extra))
    _KIND = kind
    if kind == "plane":
        if py_src and py_src not in sys.path:
            sys.path.insert(0, py_src)
        from interscript.ml.plane import PlaneModel

        _MODEL = PlaneModel.from_zip(Path(zip_path).read_bytes())
    else:
        from interscript_ml.model import Model

        threads = threads_per_worker if threads_per_worker > 0 else None
        _MODEL = Model.load(zip_path, intra_op_num_threads=threads)


def _decode_text(kind: str, model, text: str) -> str:
    from harness.sadeed import project_haraqat, split_windows, strip_diacritics

    skeleton = strip_diacritics(text)
    windows = split_windows(skeleton, WINDOW_BYTES)
    if kind == "plane":
        return " ".join(model.translate(window) for window in windows)
    raw = " ".join(
        model.translate(
            window, max_len=max(256, 2 * len(window.encode("utf-8")))
        )
        for window in windows
    )
    return project_haraqat(raw, skeleton)


def _worker_decode(chunk: list[tuple[int, str, str]]) -> list[tuple[int, dict | None]]:
    from sadeedbench.scoring import per_item_counts

    out: list[tuple[int, dict | None]] = []
    for index, text, gold in chunk:
        pred = _decode_text(_KIND, _MODEL, text)
        counts = per_item_counts([pred], [gold])[0]
        out.append((index, counts))
    return out


def load_counts_file(path: Path) -> dict[int, dict | None]:
    out: dict[int, dict | None] = {}
    if not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        index = int(rec["i"])
        if rec.get("skipped"):
            out[index] = None
        else:
            out[index] = {field: int(rec[field]) for field in COUNT_FIELDS}
    return out


def decode_model(
    spec: dict,
    zip_path: Path,
    inputs: list[str],
    golds: list[str],
    counts_path: Path,
    *,
    workers: int,
    py_src: str,
    threads_per_worker: int = 1,
    force: bool = False,
) -> list[dict | None]:
    saved = {} if force else load_counts_file(counts_path)
    pending = [i for i in range(EVAL_ROWS) if i not in saved]
    log(
        f"{spec['model']}: {len(saved)} saved, {len(pending)} pending "
        f"({EVAL_ROWS} total), workers={workers}"
    )
    counts_path.parent.mkdir(parents=True, exist_ok=True)
    if force:
        counts_path.unlink(missing_ok=True)
    t0 = time.time()
    if pending:
        rows = [(i, inputs[i], golds[i]) for i in pending]
        chunks = [rows[k : k + CHUNK_SIZE] for k in range(0, len(rows), CHUNK_SIZE)]
        ctx = multiprocessing.get_context("spawn")
        with ProcessPoolExecutor(
            max_workers=max(1, min(workers, len(chunks))),
            mp_context=ctx,
            initializer=_worker_init,
            initargs=(str(zip_path), spec["kind"], py_src, threads_per_worker),
        ) as pool:
            futures = [pool.submit(_worker_decode, chunk) for chunk in chunks]
            with counts_path.open("a", encoding="utf-8") as fh:
                for n, fut in enumerate(as_completed(futures), 1):
                    for index, counts in fut.result():
                        saved[index] = counts
                        fh.write(json.dumps(_record_of(index, counts)) + "\n")
                    if n % 8 == 0 or n == len(futures):
                        fh.flush()
                        os.fsync(fh.fileno())
                        done = len(saved)
                        elapsed = time.time() - t0
                        rate = (done - (EVAL_ROWS - len(pending))) / max(elapsed, 1e-9)
                        log(
                            f"{spec['model']}: {done}/{EVAL_ROWS} chunks "
                            f"{n}/{len(futures)} {elapsed:.0f}s {rate:.2f} rows/s"
                        )
    if len(saved) != EVAL_ROWS:
        raise SystemExit(f"{spec['model']}: decoded {len(saved)} rows != {EVAL_ROWS}")
    return [saved[i] for i in range(EVAL_ROWS)]


def workers_for(spec: dict, requested: int) -> int:
    """Bound worker count by artifact size so per-process model copies fit.

    A byt5-small fp32 worker peaks at ~4-5 GB (zip bytes + weights + ORT
    session), a byt5-base fp32 worker at ~7-8 GB; both stay well inside
    the 256 GB cpu-performance memory at these caps.
    """
    size_gb = spec["size"] / 1e9
    if spec.get("kind") == "plane":
        return min(requested, 8)
    if size_gb >= 2.0:
        return min(requested, 16)
    if size_gb >= 1.0:
        return min(requested, 24)
    return requested


def run_artifact(
    split_dir: Path,
    data_dir: Path,
    work_dir: Path,
    *,
    models: list[str] | None,
    workers: int,
    py_src: str,
    bench: int,
    force: bool,
    threads_per_worker: int = 1,
) -> None:
    _manifest, subsets, manifest_sha = load_split(split_dir)
    inputs, golds = load_eval(data_dir)
    specs = load_artifact_specs(REPO / "models.yaml")
    wanted = models or list(specs)
    unknown = [m for m in wanted if m not in specs]
    if unknown:
        raise SystemExit(f"unknown model ids: {unknown}")
    script_sha = sha256_file(Path(__file__).resolve())

    if bench:
        for model in wanted:
            spec = specs[model]
            try:
                zip_path = fetch_artifact(spec, work_dir)
                rows = [(i, inputs[i], golds[i]) for i in range(min(bench, EVAL_ROWS))]
                t0 = time.time()
                ctx = multiprocessing.get_context("spawn")
                w = workers_for(spec, workers)
                chunks = [
                    rows[k : k + CHUNK_SIZE] for k in range(0, len(rows), CHUNK_SIZE)
                ]
                with ProcessPoolExecutor(
                    max_workers=max(1, min(w, len(chunks))),
                    mp_context=ctx,
                    initializer=_worker_init,
                    initargs=(
                        str(zip_path),
                        spec["kind"],
                        py_src,
                        threads_per_worker,
                    ),
                ) as pool:
                    futures = [pool.submit(_worker_decode, chunk) for chunk in chunks]
                    for fut in as_completed(futures):
                        fut.result()
                elapsed = time.time() - t0
                log(
                    f"BENCH {model}: {len(rows)} rows in {elapsed:.1f}s "
                    f"({len(rows) / max(elapsed, 1e-9):.2f} rows/s, workers={w})"
                )
            except Exception as exc:  # noqa: BLE001 - bench reports per model
                log(f"BENCH {model}: FAILED {type(exc).__name__}")
        return

    for model in wanted:
        spec = specs[model]
        subset = spec["subset"]
        split = subsets[subset]
        t0 = time.time()
        try:
            zip_path = fetch_artifact(spec, work_dir)
            fetch_s = time.time() - t0
            counts_path = split_dir / "counts" / f"{model}.counts.jsonl"
            w = workers_for(spec, workers)
            counts = decode_model(
                spec,
                zip_path,
                inputs,
                golds,
                counts_path,
                workers=w,
                py_src=py_src,
                threads_per_worker=threads_per_worker,
                force=force,
            )
            scored = score_blocks(counts, split)
            full = scored["full_set"]
            clean = scored["clean_subset"]
            verdict = {
                "model": model,
                "issue": ISSUE,
                "status": "ok",
                "subset": split["subset"],
                "role": "shipped-artifact decode",
                "protocol": PROTOCOL,
                "source": {
                    "artifact_file": spec["zip"],
                    "artifact_url": spec["url"],
                    "artifact_sha256": spec["sha256"],
                    "artifact_bytes": spec["size"],
                    "artifact_kind": spec["kind"],
                    "artifact_precision": spec["precision"],
                    "artifact_parts": spec["parts"],
                    "runtime": (
                        "interscript.ml.plane.PlaneModel.from_zip (K-pass mask-predict)"
                        if spec["kind"] == "plane"
                        else "interscript_ml.Model.translate (greedy, max_len=2x window bytes)"
                    ),
                },
                "published_metrics": spec["published_metrics"],
                "split_id": SPLIT_ID,
                "manifest_sha256": manifest_sha,
                "counts_file": f"counts/{model}.counts.jsonl",
                "counts_sha256": sha256_file(counts_path),
                **scored,
                "decode_workers": w,
                "fetch_wall_s": round(fetch_s, 1),
                "script_sha256": script_sha,
                "library_versions": library_versions(),
                "wall_s": round(time.time() - t0, 1),
            }
            out = split_dir / f"verdict-artifact-{model}.json"
            out.write_text(
                json.dumps(verdict, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            log(
                "artifact",
                model,
                f"full der_ce={full['der_ce']} der_morph={full['der_morph']}",
                f"clean({split['subset']} n={split['clean_rows']}) "
                f"der_ce={clean['der_ce']} der_morph={clean['der_morph']}",
                f"wall={verdict['wall_s']}s",
                flush=True,
            )
        except Exception as exc:  # noqa: BLE001 - one artifact must not kill the run
            verdict = {
                "model": model,
                "issue": ISSUE,
                "status": "failed",
                "error_type": type(exc).__name__,
                "subset": split["subset"],
                "artifact_sha256": spec["sha256"],
                "split_id": SPLIT_ID,
                "manifest_sha256": manifest_sha,
                "script_sha256": script_sha,
                "wall_s": round(time.time() - t0, 1),
            }
            out = split_dir / f"verdict-artifact-{model}.json"
            out.write_text(
                json.dumps(verdict, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            log("artifact", model, f"FAILED {type(exc).__name__}", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mode", choices=["reuse", "artifact"], required=True)
    parser.add_argument("--split-dir", type=Path, default=Path("/ckpt/wo101-ara-sadeed-622"))
    parser.add_argument("--data-dir", type=Path, default=Path("/data-arabic"))
    parser.add_argument("--work-dir", type=Path, default=Path("/tmp/ara-eval"))
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument(
        "--threads-per-worker",
        type=int,
        default=1,
        help="ORT intra-op threads per decode worker (0 = ORT default)",
    )
    parser.add_argument(
        "--py-src",
        default=os.environ.get("PY_SRC", "/py/src"),
        help="interscript-py checkout src (plane runtime)",
    )
    parser.add_argument("--models", default=None, help="comma-separated model ids")
    parser.add_argument("--systems", default=None, help="comma-separated reuse system names")
    parser.add_argument("--bench", type=int, default=0, help="smoke timing: decode N rows only")
    parser.add_argument("--force", action="store_true", help="ignore saved per-row counts")
    args = parser.parse_args(argv)
    args.work_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    if args.mode == "reuse":
        systems = [s.strip() for s in args.systems.split(",")] if args.systems else None
        run_reuse(args.split_dir, args.data_dir, args.work_dir, systems=systems)
    else:
        models = [m.strip() for m in args.models.split(",")] if args.models else None
        run_artifact(
            args.split_dir,
            args.data_dir,
            args.work_dir,
            models=models,
            workers=args.workers,
            py_src=args.py_src,
            bench=args.bench,
            force=args.force,
            threads_per_worker=args.threads_per_worker,
        )
    log("done", f"{time.time() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
