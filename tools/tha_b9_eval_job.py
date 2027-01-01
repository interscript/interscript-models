# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "numpy>=1.26",
#   "pyyaml>=6.0",
#   "onnxruntime>=1.23,<1.25",
#   "pyarrow>=15",
# ]
# ///
"""WO70 B9 — Thai G2P PyThaiNLP thai-g2p-v4 evaluation job.

Dispatched on HF Jobs (cpu-xl, detached):

    hf jobs run --flavor cpu-xl -d --timeout 4h \\
      -v hf://buckets/Interscript/isx-training:/ckpt:rw \\
      python:3.12 bash -c '... pip install ...; python /repo/tools/tha_b9_eval_job.py'

Expects /repo = this repo's PR checkout and /ckpt = the isx-training bucket
mount. Env:
  SPLITS=test,validation   splits to decode/merge (default both)
  SHARD_INDEX / SHARD_COUNT  optional shard decoding (contiguous row ranges)
  MERGE=1                  merge shard predictions + score + overlap audit
  OUT_DIR=/ckpt/wo70-b9-thai-g2p-v4
  WORK_DIR=/tmp/tha-b9-work

Downloads the shipped `tha-phonemic-1.0` zip (sha256-verified against
models.yaml), the pinned thai-g2p-v4 parquet splits (sha256-verified),
runs benchmarks/tha_g2p_v4_eval.py per split/shard, merges shards, and
runs the overlap audit against the shipped model's actual training
corpus, /ckpt/run-080-thai-lexicon-v5/tha-phonemic-v5-train.jsonl
(92,669 rows, sha256 0083788a...; the earlier v1 split is a subset).
Metrics, hashes and counts only in the printed verdict; predictions stay
in /ckpt.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import yaml

REPO = Path(os.environ.get("REPO_DIR", "/repo"))
OUT = Path(os.environ.get("OUT_DIR", "/ckpt/wo70-b9-thai-g2p-v4"))
WORK = Path(os.environ.get("WORK_DIR", "/tmp/tha-b9-work"))
MODEL_ID = "tha-phonemic-1.0"
V5_TRAIN = Path("/ckpt/run-080-thai-lexicon-v5/tha-phonemic-v5-train.jsonl")


def log(*args) -> None:
    print("[tha-b9]", *args, flush=True)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch_model(model_id: str) -> tuple[Path, dict]:
    spec = yaml.safe_load((REPO / "models.yaml").read_text(encoding="utf-8"))
    entries = spec.get("models", spec)
    entry = entries[model_id]
    dest = WORK / entry["filename"]
    if not dest.exists() or sha256_file(dest) != entry["sha256"]:
        dest.parent.mkdir(parents=True, exist_ok=True)
        log(f"GET {entry['url']}")
        with urllib.request.urlopen(entry["url"]) as response, dest.open("wb") as fh:
            while chunk := response.read(1 << 20):
                fh.write(chunk)
    got = sha256_file(dest)
    if got != entry["sha256"]:
        raise SystemExit(f"artifact sha256 mismatch for {model_id}: {got}")
    if dest.stat().st_size != entry["size"]:
        raise SystemExit(f"artifact size mismatch for {model_id}: {dest.stat().st_size}")
    log(f"verified {model_id} sha256={got[:12]} size={dest.stat().st_size}")
    return dest, {
        "id": model_id,
        "filename": dest.name,
        "sha256": got,
        "size": dest.stat().st_size,
    }


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{REPO / 'src'}:{REPO / 'runtime' / 'src'}"
    log("RUN", " ".join(cmd))
    return subprocess.run(cmd, env=env, text=True, capture_output=True, **kw)


def _merge_split(split: str) -> dict:
    """Merge shard prediction files into the full split predictions + scores."""
    sys.path.insert(0, str(REPO / "src"))
    import harness.thai_g2p_v4 as thai

    parquet = thai.fetch_split(split, WORK / "merge" / f"thai-g2p-v4-{split}.parquet")
    rows = thai.read_split(parquet)
    n = len(rows)
    shard_files = sorted(OUT.glob(f"tha-phonemic-1.0.{split}.shard-*.preds.jsonl"))
    if not shard_files:
        raise SystemExit(f"no shard files for {split} in {OUT}")
    by_index: dict[int, dict] = {}
    shard_meta = []
    for path in shard_files:
        shard_meta.append({"file": path.name, "sha256": sha256_file(path)})
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            idx = int(rec["i"])
            if idx in by_index:
                raise SystemExit(f"duplicate row index {idx} in {split} shards")
            by_index[idx] = rec
    if sorted(by_index) != list(range(n)):
        missing = sorted(set(range(n)) - set(by_index))[:10]
        raise SystemExit(
            f"shard merge incomplete for {split}: n={n} got={len(by_index)} missing={missing}"
        )
    merged = OUT / f"tha-phonemic-1.0.{split}.preds.jsonl"
    with merged.open("w", encoding="utf-8") as fh:
        for idx in range(n):
            fh.write(json.dumps(by_index[idx], ensure_ascii=False) + "\n")
    preds = [by_index[idx]["prediction"] for idx in range(n)]
    scores = thai.score(preds, rows)
    prov = {
        "run": "tha-b9-g2p-v4",
        "mode": "merged-shards",
        "protocol": {
            "dataset_repo": thai.DATASET_REPO,
            "dataset_revision": thai.DATASET_REVISION,
            "dataset_license": thai.DATASET_LICENSE,
            "split": split,
            "split_file": thai.SPLITS[split][0],
            "split_sha256": thai.split_sha256(split),
            "split_rows": thai.split_rows(split),
            "published_anchor": {
                "model": thai.PYTHAINLP_MODEL,
                "model_revision": thai.PYTHAINLP_MODEL_REVISION,
                "split": "validation",
                "exact_match_pct": thai.PYTHAINLP_VALIDATION_EXACT_MATCH_PCT,
            },
            "dataset_noise": thai.dataset_noise(rows),
        },
        "shards": shard_meta,
        "scores": scores,
        "predictions_sha256": sha256_file(merged),
    }
    prov_path = OUT / f"tha-phonemic-1.0.{split}.provenance.json"
    prov_path.write_text(json.dumps(prov, indent=2) + "\n", encoding="utf-8")
    return {
        "scores": scores,
        "dataset_noise": prov["protocol"]["dataset_noise"],
        "shards": shard_meta,
        "predictions_file": merged.name,
        "predictions_sha256": prov["predictions_sha256"],
        "provenance_file": prov_path.name,
    }


def _run_overlap(splits: list[str], work: Path) -> dict:
    overlap_out = OUT / "overlap-audit-v5.json"
    overlap_cmd = [
        sys.executable,
        str(REPO / "tools" / "tha_b9_overlap_audit.py"),
        "--train-jsonl", str(V5_TRAIN),
        "--out", str(overlap_out),
        "--work-dir", str(work / "overlap"),
    ]
    for split in splits:
        cached = work / "eval" / f"thai-g2p-v4-{split}.parquet"
        if cached.exists():
            overlap_cmd += [f"--{split}-parquet", str(cached)]
    proc = run(overlap_cmd)
    print(proc.stdout, flush=True)
    if proc.returncode != 0:
        print(proc.stderr, flush=True)
        raise SystemExit("tha overlap audit failed")
    overlap = json.loads(overlap_out.read_text(encoding="utf-8"))
    return {
        "file": overlap_out.name,
        "sha256": sha256_file(overlap_out),
        "splits": overlap["overlap"],
    }


def main() -> int:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    splits = [
        s.strip() for s in os.environ.get("SPLITS", "test,validation").split(",") if s.strip()
    ]
    merge = os.environ.get("MERGE", "") == "1"
    shard_count = int(os.environ.get("SHARD_COUNT", "1"))
    shard_index = int(os.environ.get("SHARD_INDEX", "0"))
    mode = "merge" if merge else ("shard" if shard_count > 1 else "full")
    verdict: dict = {"run": "tha-b9-g2p-v4", "splits": splits, "mode": mode}

    if merge:
        for split in splits:
            verdict[f"split_{split}"] = _merge_split(split)
        if os.environ.get("OVERLAP", "1") == "1":
            verdict["overlap"] = _run_overlap(splits, WORK / "merge")
    else:
        model_path, meta = fetch_model(MODEL_ID)
        verdict["model"] = meta
        for split in splits:
            if shard_count > 1:
                stem = f"tha-phonemic-1.0.{split}.shard-{shard_index:02d}-of-{shard_count:02d}"
            else:
                stem = f"tha-phonemic-1.0.{split}"
            out = OUT / f"{stem}.preds.jsonl"
            prov = OUT / f"{stem}.provenance.json"
            cmd = [
                sys.executable,
                str(REPO / "benchmarks" / "tha_g2p_v4_eval.py"),
                "--model", str(model_path),
                "--split", split,
                "--out", str(out),
                "--provenance", str(prov),
                "--expected-sha256", meta["sha256"],
                "--work-dir", str(WORK / "eval"),
                "--shard-index", str(shard_index),
                "--shard-count", str(shard_count),
            ]
            proc = run(cmd)
            print(proc.stdout, flush=True)
            if proc.returncode != 0:
                print(proc.stderr, flush=True)
                raise SystemExit(f"tha g2p v4 eval failed for split {split}")
            data = json.loads(prov.read_text(encoding="utf-8"))
            verdict[f"split_{split}"] = {
                "scores": data["scores"],
                "dataset_noise": data["protocol"]["dataset_noise"],
                "row_range": data["protocol"]["row_range"],
                "generate_s": data.get("generate_s"),
                "predictions_file": out.name,
                "predictions_sha256": data.get("predictions_sha256"),
                "provenance_file": prov.name,
            }
        if shard_count == 1:
            verdict["overlap"] = _run_overlap(splits, WORK)
        elif os.environ.get("OVERLAP", "0") == "1":
            # only one shard job should run the overlap audit
            verdict["overlap"] = _run_overlap(splits, WORK)
        else:
            name = f"verdict.shard-{shard_index:02d}-of-{shard_count:02d}.json"
            (OUT / name).write_text(json.dumps(verdict, indent=2) + "\n", encoding="utf-8")
            print("THA_B9_VERDICT_BEGIN", flush=True)
            print(json.dumps(verdict, indent=2), flush=True)
            print("THA_B9_VERDICT_END", flush=True)
            return 0

    verdict["wall_s"] = round(time.time() - t0, 1)
    sums = []
    for path in sorted(OUT.iterdir()):
        if path.is_file() and path.name not in ("SHA256SUMS.txt", "verdict.json"):
            sums.append(f"{sha256_file(path)}  {path.name}\n")
    (OUT / "SHA256SUMS.txt").write_text("".join(sums), encoding="utf-8")
    verdict["sha256sums"] = sums
    (OUT / "verdict.json").write_text(json.dumps(verdict, indent=2) + "\n", encoding="utf-8")
    print("THA_B9_VERDICT_BEGIN", flush=True)
    print(json.dumps(verdict, indent=2), flush=True)
    print("THA_B9_VERDICT_END", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
