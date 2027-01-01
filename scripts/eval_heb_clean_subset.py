#!/usr/bin/env python3
"""Hebrew crown eval clean-subset re-scoring (issue #623).

Re-scores crown-protocol Hebrew diacritization models on the overlap-free
``hebrew-v4`` test subsets built by
``scripts/build_heb_eval_clean_subset.py`` (1,818 exact-free rows /
1,784 exact+window-free rows), under the protocol of record of each
model, and reports the full-set row beside both clean-subset rows
(counts only — no corpus text is printed or written to the verdict).

Two subcommands:

  saved   derive from saved full-set predictions (no inference):
          * heb-vocalized-plane-3.0 — run-094 trainer eval progress
            (1,975 gold-1400-byte-window predictions; reproduces the
            6.6078 number of record exactly)
          * heb-vocalized-plane-2.0 — run-022 trainer in-job eval
            progress (auxiliary: trainer protocol; the 8.18 number of
            record is artifact-level — see the `plane` subcommand)
          * multi-vocalized-base-1.0 he fold — run-098 trainer eval
            progress (4,094 230-byte gold windows; reproduces 5.3075
            exactly)

  plane   run a shipped plane artifact zip under the run-021 / WO04
          artifact-level crown protocol (`benchmarks/heb_plane_eval.py`:
          undotted skeleton, <=1400-byte word-boundary windows, K-pass
          greedy via interscript.ml.plane.PlaneModel, original-separator
          stitching, seq2seq_der), then score full + clean subsets.
          Full-set re-measure: heb-vocalized-plane-2.0 8.1966 (reported
          8.18); heb-vocalized-plane-1.0 12.4232 (reported 12.48; the
          gold-window trainer plan gives 12.5192) — deltas in the int8
          K-pass ORT drift band (WO18).

Both subcommands share the crown ``seq2seq_der`` metric of record
(copied verbatim from interscript-train src/rababa/evaluate.py via
scripts/wo95_ship_export_hf.py) and the original-separator stitching of
benchmarks/heb_plane_eval.py.

Usage (HF Job; hebrew-v4 dataset at /data-hebrew, bucket at /ckpt):

  python3 scripts/eval_heb_clean_subset.py saved \\
      --data-dir /data-hebrew --root /ckpt --out-dir /ckpt/heb-eval-623

  PYTHONPATH=/py/src python3 scripts/eval_heb_clean_subset.py plane \\
      --model-id heb-vocalized-plane-2.0 \\
      --zip /tmp/heb-vocalized-plane-2.0.zip \\
      --data-dir /data-hebrew --out-dir /ckpt/heb-eval-623 \\
      --out /ckpt/heb-eval-623/rescore-plane-2.0.json \\
      --preds-out /ckpt/heb-eval-623/preds/heb-vocalized-plane-2.0.jsonl

The plane artifact eval is a single process with the runtime's default
ORT thread pool (the run-021 protocol; ~0.5 s/window on the crown rows).
Do not fork a worker pool around PlaneModel: onnxruntime was imported in
the parent and the forked-pool variant thrashed/hung (job
rhtse/6b36fe9296fdc27e8a655971, cancelled after 26 min with no output;
a single-process probe measured 1.3 s for 3 windows on cpu-upgrade).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from pathlib import Path

# crown niqqud sets: the plane skeleton strips the 17-char nikud_planes
# NIKUD_MARKS set (maqaf kept); seq2seq_der's parse set adds maqaf U+05BE.
NIKUD_MARKS = frozenset(
    [chr(c) for c in range(0x05B0, 0x05BD)]
    + ["\u05bd", "\u05bf", "\u05c1", "\u05c2"]
)
DER_MARKS = frozenset(
    [chr(c) for c in range(0x05B0, 0x05BD)]
    + ["\u05bd", "\u05be", "\u05bf", "\u05c1", "\u05c2"]
)

TEST_SHA256 = "77e9b5dc3a3b9e7d70924e670f7361455b714ec8212e046662ea04187b153ccc"
TEST_ROWS = 1864

PLANE_WINDOW_BYTES = 1400  # heb_plane_eval.py / crown plane protocol
IMF_WINDOW_BYTES = 230  # WO95 crown seq2seq protocol (models#495)

# Saved-prediction sources (paths relative to --root; sha256 pinned).
SAVED = {
    "heb-vocalized-plane-3.0": {
        "path": "run-094-heb-gold-sft/eval_progress_EVAL_DONE.jsonl",
        "sha256": "487d55808aa2b11a2c826e9b3f6c613283864eb39289f0c3c074a200f7db49c7",
        "plan": "plane-gold-window-1400",
        "fmt": "progress",
        "reported_der_pct": 6.6078,
        "protocol": (
            "crown plane protocol (gold 1400-byte word-boundary windows -> "
            "skeleton -> K=3 greedy; original-separator stitching; seq2seq_der)"
        ),
        "source": (
            "run-094-heb-gold-sft/eval_progress_EVAL_DONE.jsonl — the "
            "trainer eval behind the 6.6078 number of record"
        ),
        "auxiliary": False,
    },
    "heb-vocalized-plane-2.0": {
        "path": "run-022-heb-plane-base/eval_progress_EVAL_DONE.jsonl",
        "sha256": "221f7de77aba9957239be6c144eb1576bc6cb2d0196ce13e95924634f5d81473",
        "plan": "plane-gold-window-1400",
        "fmt": "progress",
        "reported_der_pct": 8.3137,
        "protocol": (
            "crown plane trainer eval (gold 1400-byte word-boundary windows "
            "-> skeleton -> K=3 greedy, in-job bf16; original-separator "
            "stitching; seq2seq_der)"
        ),
        "source": (
            "run-022-heb-plane-base/eval_progress_EVAL_DONE.jsonl — trainer "
            "in-job verdict 8.31; AUXILIARY: the reported 8.18 row is the "
            "artifact-level plane protocol (see `plane` subcommand)"
        ),
        "auxiliary": True,
    },
    "multi-vocalized-base-1.0": {
        "path": "run-098-multi-vocalized/eval_progress.jsonl",
        "sha256": "cfe0c18255036e50fe6d18ea4b9e7f09415d9997fb0759da806864312ea9e6b4",
        "plan": "imf-gold-window-230",
        "fmt": "run098",
        "reported_der_pct": 5.3075,
        "protocol": (
            "crown IMF protocol (WO95 models#495: gold 230-byte word-boundary "
            "windows -> skeleton -> single-row greedy max_len=512; "
            "original-separator stitching; seq2seq_der)"
        ),
        "source": (
            "run-098-multi-vocalized/eval_progress.jsonl (he rows) — the "
            "trainer eval behind the 5.3075 number of record"
        ),
        "auxiliary": False,
    },
}


def log(*args: object) -> None:
    print("[heb-eval-623]", *args, flush=True)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ---------------------------------------------------------------------------
# Crown metric + protocol building blocks
# ---------------------------------------------------------------------------


def seq2seq_der(generated: str, gold: str) -> tuple[float, int]:
    """Crown DER — copied verbatim from interscript-train
    src/rababa/evaluate.py (via scripts/wo95_ship_export_hf.py)."""

    def _parse(text):
        units = []
        current_consonant = None
        current_niqqud = []
        for ch in text:
            if ch in DER_MARKS:
                current_niqqud.append(ch)
            else:
                if current_consonant is not None:
                    units.append((current_consonant, "".join(current_niqqud)))
                current_consonant = ch
                current_niqqud = []
        if current_consonant is not None:
            units.append((current_consonant, "".join(current_niqqud)))
        return units

    gen_units = _parse(generated)
    gold_units = _parse(gold)
    if not gold_units:
        return 0.0, 0
    wrong = 0
    total = len(gold_units)
    for i in range(total):
        if i >= len(gen_units):
            wrong += 1
            continue
        if gen_units[i] != gold_units[i]:
            wrong += 1
    return wrong / total, total


def split_planes_skeleton(text: str) -> str:
    """Skeleton of ``text`` under the 17-char crown mark set (the
    nikud_planes.split_planes(text)[0] behaviour, verbatim)."""
    skeleton: list[str] = []
    current: list[str] = []
    for ch in text:
        if ch in NIKUD_MARKS:
            current.append(ch)
            continue
        if current:
            if not skeleton:
                skeleton.append("\x00")
            current = []
        skeleton.append(ch)
    if current and not skeleton:
        skeleton.append("\x00")
    return "".join(skeleton)


def split_windows(text: str, budget: int) -> list[str]:
    """Word-boundary windows of <= budget UTF-8 bytes (heb_plane_eval.py /
    WO95 he_window_plan stitching helper)."""
    if len(text.encode("utf-8")) <= budget:
        return [text]
    words, cur, n, wins = text.split(), [], 0, []
    for w in words:
        c = len(w.encode("utf-8")) + 1
        if cur and n + c > budget:
            wins.append(" ".join(cur))
            cur, n = [], 0
        cur.append(w)
        n += c
    if cur:
        wins.append(" ".join(cur))
    return wins


def plane_gold_window_plan(tgt: str) -> list[str]:
    """Trainer crown plan: window the GOLD text at 1400 bytes, skeletonize
    each window, drop empty skeletons (run-022/run-094 eval; 1,975 windows)."""
    out = []
    for w in split_windows(tgt, PLANE_WINDOW_BYTES):
        sk = split_planes_skeleton(w)
        if sk:
            out.append(sk)
    return out


def plane_skeleton_window_plan(tgt: str) -> list[str]:
    """Artifact-level crown plan (benchmarks/heb_plane_eval.py / run-021):
    skeletonize the row, then window the skeleton at 1400 bytes."""
    sk = split_planes_skeleton(tgt)
    return split_windows(sk, PLANE_WINDOW_BYTES)


def imf_gold_window_plan(tgt: str) -> list[str]:
    """WO95 crown IMF plan: gold text (bars removed) windowed at 230 bytes,
    per-window skeleton, empty skeletons dropped (run-098; 4,094 windows)."""
    gold = tgt.replace("|", "").strip()
    out = []
    for w in split_windows(gold, IMF_WINDOW_BYTES):
        sk = split_planes_skeleton(w).replace("\x00", "")
        if sk:
            out.append(sk)
    return out


PLANS = {
    "plane-gold-window-1400": plane_gold_window_plan,
    "plane-skeleton-window-1400": plane_skeleton_window_plan,
    "imf-gold-window-230": imf_gold_window_plan,
}


def stitch_row(preds_w: list[str], tgt: str) -> str:
    """Re-join translated windows with the ORIGINAL separators of the row
    (benchmarks/heb_plane_eval.py / WO95 crown stitching)."""
    words = tgt.split()
    seps = re.findall(r"\s+", tgt)
    sep_for = {i: (seps[i] if i < len(seps) else "") for i in range(len(words))}
    out: list[str] = []
    wi = 0
    for pred in preds_w:
        for w in pred.split():
            out.append(w + sep_for.get(wi, " "))
            wi += 1
    return "".join(out)


def score_plan(
    targets: list[str], plans: list[list[str]], preds: list[str]
) -> list[tuple[float, int]]:
    """Per-row (wrong, positions) from window predictions in row order."""
    total_windows = sum(len(p) for p in plans)
    if len(preds) != total_windows:
        raise SystemExit(
            f"prediction count {len(preds)} != planned windows {total_windows}"
        )
    out: list[tuple[float, int]] = []
    k = 0
    for tgt, ws in zip(targets, plans, strict=True):
        row_preds = preds[k : k + len(ws)]
        k += len(ws)
        pred = stitch_row(row_preds, tgt)
        d, n = seq2seq_der(pred, tgt)
        out.append((d * n, n))
    return out


# ---------------------------------------------------------------------------
# Subset aggregates
# ---------------------------------------------------------------------------


def load_manifest(path: Path) -> dict:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if manifest.get("counts_only") is not True:
        raise SystemExit("manifest is not counts-only; refusing")
    return manifest


def subset_indices(manifest: dict, rows: int) -> dict[str, list[int]]:
    hit = manifest["hit_rows"]
    exact = set(hit["exact_row_indices"])
    union = set(hit["excluded_union_row_indices"])
    window_only = union - exact
    return {
        "full": list(range(rows)),
        "clean_exact": [i for i in range(rows) if i not in exact],
        "clean": [i for i in range(rows) if i not in union],
        "excluded_exact": sorted(exact),
        "excluded_window_only": sorted(window_only),
    }


def aggregate(rows: list[tuple[float, int]], indices: list[int]) -> dict:
    wrong = 0.0
    positions = 0
    for i in indices:
        w, n = rows[i]
        wrong += w
        positions += n
    return {
        "rows": len(indices),
        "positions": positions,
        "der_pct": round(100.0 * wrong / positions, 4) if positions else None,
    }


def metrics_for(rows: list[tuple[float, int]], manifest: dict) -> dict:
    subsets = subset_indices(manifest, len(rows))
    out = {name: aggregate(rows, idx) for name, idx in subsets.items()}
    out["delta_clean_exact_minus_full_pp"] = round(
        out["clean_exact"]["der_pct"] - out["full"]["der_pct"], 4
    )
    out["delta_clean_minus_full_pp"] = round(
        out["clean"]["der_pct"] - out["full"]["der_pct"], 4
    )
    return out


# ---------------------------------------------------------------------------
# saved subcommand
# ---------------------------------------------------------------------------


def _jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def read_predictions(path: Path, fmt: str) -> list[str]:
    rows = _jsonl(path)
    if fmt == "progress":
        by_i = {int(r["i"]): r["pred"] for r in rows}
        if len(by_i) != len(rows) or sorted(by_i) != list(range(len(rows))):
            raise SystemExit("progress file indices are not 0..n-1 unique")
        return [by_i[i] for i in range(len(rows))]
    if fmt == "run098":
        he = [r for r in rows if r.get("lang") == "he"]
        by_i = {int(r["i"]): r["pred"] for r in he}
        if len(by_i) != len(he) or sorted(by_i) != list(range(len(he))):
            raise SystemExit("run-098 he rows indices are not 0..n-1 unique")
        return [by_i[i] for i in range(len(he))]
    raise SystemExit(f"unknown prediction format: {fmt}")


def load_test_targets(data_dir: Path) -> list[str]:
    path = data_dir / "test.jsonl"
    got = sha256_file(path)
    if got != TEST_SHA256:
        raise SystemExit(f"test.jsonl sha256 mismatch: {got}")
    rows = _jsonl(path)
    if len(rows) != TEST_ROWS:
        raise SystemExit(f"test.jsonl rows {len(rows)} != {TEST_ROWS}")
    return [str(r["tgt"]).strip() for r in rows]


def run_saved(args: argparse.Namespace) -> int:
    targets = load_test_targets(args.data_dir)
    manifest_path = args.out_dir / "manifest.json"
    manifest = load_manifest(manifest_path)
    result: dict = {
        "issue": "623",
        "subcommand": "saved",
        "manifest_sha256": sha256_file(manifest_path),
        "test_sha256": TEST_SHA256,
        "methods": "see scripts/build_heb_eval_clean_subset.py (row indices) and "
        "scripts/eval_heb_clean_subset.py (plans, stitching, seq2seq_der)",
        "models": {},
    }
    for model_id, spec in SAVED.items():
        path = args.root / spec["path"]
        if not path.exists():
            log("missing saved predictions for", model_id, str(path))
            continue
        got = sha256_file(path)
        if got != spec["sha256"]:
            raise SystemExit(f"{model_id} predictions sha256 mismatch: {got}")
        preds = read_predictions(path, spec["fmt"])
        plans = [PLANS[spec["plan"]](t) for t in targets]
        rows = score_plan(targets, plans, preds)
        metrics = metrics_for(rows, manifest)
        full = metrics["full"]
        if abs(full["der_pct"] - spec["reported_der_pct"]) > 0.0001:
            raise SystemExit(
                f"{model_id}: reproduced DER {full['der_pct']} != reported "
                f"{spec['reported_der_pct']}"
            )
        result["models"][model_id] = {
            "protocol": spec["protocol"],
            "source": spec["source"],
            "predictions_file": spec["path"],
            "predictions_sha256": got,
            "windows": len(preds),
            "reported_der_pct": spec["reported_der_pct"],
            "reproduces_reported": True,
            "auxiliary": spec["auxiliary"],
            "metrics": metrics,
        }
        log(
            model_id,
            "full",
            full["der_pct"],
            "clean-exact",
            metrics["clean_exact"]["der_pct"],
            "clean",
            metrics["clean"]["der_pct"],
        )
    out_path = args.out or (args.out_dir / "rescore-saved.json")
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    log("wrote", out_path.name, "sha", sha256_file(out_path)[:12])
    return 0


# ---------------------------------------------------------------------------
# plane subcommand (artifact-level crown protocol)
# ---------------------------------------------------------------------------


def run_plane(args: argparse.Namespace) -> int:
    from interscript.ml.plane import PlaneModel

    targets = load_test_targets(args.data_dir)
    manifest_path = args.manifest or (args.out_dir / "manifest.json")
    manifest = load_manifest(manifest_path)
    zip_path: Path = args.zip
    zip_sha = sha256_file(zip_path)
    data = zip_path.read_bytes()

    plan_name = args.plan
    plan_fn = PLANS[plan_name]
    plans = [plan_fn(t) for t in targets]
    all_windows = [w for ws in plans for w in ws]
    log(f"model={args.model_id} zip_sha={zip_sha[:12]} windows={len(all_windows)}")

    t0 = time.time()
    model = PlaneModel.from_zip(data)
    preds = []
    for i, w in enumerate(all_windows, 1):
        preds.append(model.translate(w))
        if i % 200 == 0:
            log(f"[gen] {i}/{len(all_windows)} ({time.time() - t0:.1f}s)")
    generate_s = round(time.time() - t0, 1)

    rows = score_plan(targets, plans, preds)
    metrics = metrics_for(rows, manifest)

    model_meta_id = ""
    try:
        import io
        import zipfile

        import yaml

        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            if "metadata.yaml" in zf.namelist():
                model_meta_id = str((yaml.safe_load(zf.read("metadata.yaml")) or {}).get("id", ""))
    except Exception:  # metadata is provenance only — never fatal
        model_meta_id = ""

    result = {
        "issue": "623",
        "subcommand": "plane",
        "model_id": args.model_id,
        "model_metadata_id": model_meta_id,
        "zip_sha256": zip_sha,
        "zip_bytes": len(data),
        "protocol": (
            "crown plane artifact protocol (benchmarks/heb_plane_eval.py): "
            "undotted skeleton, <=1400-byte word-boundary windows, K-pass "
            "greedy via interscript.ml.plane.PlaneModel, original-separator "
            "stitching, seq2seq_der"
        ),
        "window_rule": "skeleton split at <=1400 UTF-8 bytes, word boundaries"
        if plan_name == "plane-skeleton-window-1400"
        else "gold text split at <=1400 UTF-8 bytes, word boundaries, then skeletonized",
        "plan": plan_name,
        "windows": len(preds),
        "manifest_sha256": sha256_file(manifest_path),
        "test_sha256": TEST_SHA256,
        "generate_s": generate_s,
        "metrics": metrics,
    }
    out_path = args.out or (args.out_dir / f"rescore-plane-{args.model_id}.json")
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    if args.preds_out:
        with args.preds_out.open("w", encoding="utf-8") as fh:
            for i, pred in enumerate(preds):
                fh.write(json.dumps({"i": i, "pred": pred}, ensure_ascii=False) + "\n")
        result["predictions_file"] = str(args.preds_out.name)
        result["predictions_sha256"] = sha256_file(args.preds_out)
        out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    log(
        args.model_id,
        "full",
        metrics["full"]["der_pct"],
        "clean-exact",
        metrics["clean_exact"]["der_pct"],
        "clean",
        metrics["clean"]["der_pct"],
        "in",
        generate_s,
        "s",
    )
    log("wrote", out_path.name, "sha", sha256_file(out_path)[:12])
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--data-dir", type=Path, default=Path("/data-hebrew"))
    common.add_argument("--out-dir", type=Path, default=Path("/ckpt/heb-eval-623"))

    p_saved = sub.add_parser("saved", parents=[common])
    p_saved.add_argument("--root", type=Path, default=Path("/ckpt"))
    p_saved.add_argument("--out", type=Path, default=None)
    p_saved.set_defaults(func=run_saved)

    p_plane = sub.add_parser("plane", parents=[common])
    p_plane.add_argument("--model-id", required=True)
    p_plane.add_argument("--zip", type=Path, required=True)
    p_plane.add_argument("--manifest", type=Path, default=None)
    p_plane.add_argument("--out", type=Path, default=None)
    p_plane.add_argument("--preds-out", type=Path, default=None)
    p_plane.add_argument(
        "--plan",
        choices=("plane-skeleton-window-1400", "plane-gold-window-1400"),
        default="plane-skeleton-window-1400",
        help="window plan: skeleton windows (run-021 artifact protocol, "
        "default) or gold windows (trainer protocol, 1,975 windows)",
    )
    p_plane.set_defaults(func=run_plane)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
