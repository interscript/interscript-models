# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "numpy>=1.26",
#   "pyyaml>=6.0",
# ]
# ///
"""WO70 B9 — Hebrew external-anchor evaluation job (issue #634).

Dispatched on HF Jobs (cpu-xl, detached):

    hf jobs run --flavor cpu-xl -d --timeout 4h --secrets HF_TOKEN \\
      -v hf://buckets/Interscript/isx-training:/ckpt:rw \\
      python:3.12 bash -c 'set -euo pipefail; mkdir -p /repo; \\
        curl -sSL \\
          https://github.com/interscript/interscript-models/archive/refs/heads/<branch>.tar.gz \\
          | tar -xz -C /repo --strip-components=1; \\
        pip install -q --index-url https://download.pytorch.org/whl/cpu torch==2.5.1; \\
        pip install -q "transformers==4.46.3" "numpy>=1.26" "pyyaml>=6.0" \\
          "safetensors>=0.4" "huggingface_hub>=0.26"; \\
        python /repo/tools/heb_b9_anchor_eval_job.py'

The job expects:
  /repo  the interscript-models PR checkout (this script + harness +
         benchmark)
  /ckpt  the isx-training bucket mount (outputs under
         /ckpt/wo70-b9-heb-anchors)

It downloads the pinned open-weight anchor `dicta-il/dictabert-large-char-menaked`
(HF revision `4dfc20b94565d7868e1c8c00bf039d38c071a062`, CC BY 4.0; every
file sha256-verified) and the pinned Nakdimon gold tree
(`harness.nakdimon.fetch_gold`: tarball sha256 `f4927de3...` + 110-file
manifest sha256 `b2219703...`), then runs
`benchmarks/heb_nakdimon_anchor_eval.py` for the anchor under the two
documented output variants:

  keep-matres   `mark_matres_lectionis=''` — skeleton-preserving documented
                keep-the-letter path (primary anchor row);
  card-default  `mark_matres_lectionis=None` — the model card's default,
                which deletes matres lectionis letters (sensitivity row:
                not skeleton-preserving; as-emitted + aligned-subset).

The model can emit qamats qatan (U+05C7), which the pinned Nakdimon gold
never contains and the reference positional parser does not consume as a
niqqud mark. The benchmark records the literal as-emitted score and the
Nakdimon reference's documented qq-folded comparison (U+05C7 -> U+05B8;
DESIGN.md §4 / metrics.py NIQQUD_FOLD) as `qq_folded` (+ derived
`<stem>.qqfold.preds.jsonl`); `qq_folded` is the fair anchor row.

Predictions JSONL, provenance, SHA256SUMS and verdict land under
`/ckpt/wo70-b9-heb-anchors`; the printed verdict carries metrics, counts
and sha256s only — no Hebrew corpus text.

Env:
  ANCHORS=dictabert-menaked          anchors to evaluate
  VARIANTS=keep-matres,card-default  variants to run
  LIMIT=0                            score only the first N docs (smoke)
  OUT_DIR=/ckpt/wo70-b9-heb-anchors
  WORK_DIR=/tmp/heb-anchors-work
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(os.environ.get("REPO_DIR", "/repo"))
OUT = Path(os.environ.get("OUT_DIR", "/ckpt/wo70-b9-heb-anchors"))
WORK = Path(os.environ.get("WORK_DIR", "/tmp/heb-anchors-work"))

if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))
if str(REPO / "benchmarks") not in sys.path:
    sys.path.insert(0, str(REPO / "benchmarks"))

import heb_nakdimon_anchor_eval as anchor_eval  # noqa: E402

import harness.nakdimon as nakdimon  # noqa: E402


def log(*args) -> None:
    print("[heb-anchors]", *args, flush=True)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch_dictabert(work: Path) -> Path:
    """Download the pinned DictaBERT snapshot; verify every file's sha256."""
    from huggingface_hub import hf_hub_download

    model_dir = work / "dictabert-large-char-menaked"
    model_dir.mkdir(parents=True, exist_ok=True)
    for name, expected in anchor_eval.DICTABERT_FILES.items():
        dest = model_dir / name
        if dest.is_file() and sha256_file(dest) == expected:
            continue
        log(f"GET {anchor_eval.DICTABERT_MODEL_ID}@{anchor_eval.DICTABERT_REVISION[:12]}/{name}")
        got_path = hf_hub_download(
            repo_id=anchor_eval.DICTABERT_MODEL_ID,
            filename=name,
            revision=anchor_eval.DICTABERT_REVISION,
            local_dir=str(model_dir),
        )
        digest = sha256_file(Path(got_path))
        if digest != expected:
            raise SystemExit(f"model file sha256 mismatch: {name}: {digest} != {expected}")
    files = anchor_eval.verify_model_dir(model_dir)
    log(f"verified model snapshot: model.safetensors sha256={files['model.safetensors'][:12]}")
    return model_dir


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{REPO / 'src'}"
    log("RUN", " ".join(cmd))
    return subprocess.run(cmd, env=env, text=True, capture_output=True, **kw)


def main() -> int:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)

    anchors = [
        a.strip()
        for a in os.environ.get("ANCHORS", "dictabert-menaked").split(",")
        if a.strip()
    ]
    variants = [
        v.strip()
        for v in os.environ.get("VARIANTS", "keep-matres,card-default").split(",")
        if v.strip()
    ]
    limit = int(os.environ.get("LIMIT", "0") or "0")

    gold_dir = WORK / "nakdimon-gold"
    gold_dir = nakdimon.fetch_gold(gold_dir)
    nakdimon.verify_gold_manifest(gold_dir)
    log("nakdimon gold verified", nakdimon.GOLD_MANIFEST_SHA256[:12])

    verdict: dict = {
        "run": "heb-b9-anchors-634",
        "repo": str(REPO),
        "limit": limit,
        "gold": {
            "nakdimon_manifest_sha256": nakdimon.GOLD_MANIFEST_SHA256,
            "nakdimon_commit": nakdimon.NAKDIMON_COMMIT,
            "nakdimon_tarball_sha256": nakdimon.NAKDIMON_TARBALL_SHA256,
            "docs": 110,
            "sources": 11,
        },
        "anchors": {},
    }

    for anchor in anchors:
        if anchor != "dictabert-menaked":
            raise SystemExit(f"unknown anchor: {anchor}")
        model_dir = fetch_dictabert(WORK)
        files = anchor_eval.verify_model_dir(model_dir)
        anchor_entry: dict = {
            "model_id": anchor_eval.DICTABERT_MODEL_ID,
            "model_revision": anchor_eval.DICTABERT_REVISION,
            "model_license": anchor_eval.DICTABERT_LICENSE,
            "model_sha256": files["model.safetensors"],
            "model_size": anchor_eval.DICTABERT_MODEL_SIZE,
            "model_files_sha256": files,
            "variants": {},
        }
        for variant in variants:
            stem = f"dictabert-large-char-menaked.{variant}"
            out = OUT / f"{stem}.preds.jsonl"
            prov = OUT / f"{stem}.provenance.json"
            cmd = [
                sys.executable,
                str(REPO / "benchmarks" / "heb_nakdimon_anchor_eval.py"),
                "--anchor",
                anchor,
                "--variant",
                variant,
                "--model-dir",
                str(model_dir),
                "--gold-dir",
                str(gold_dir),
                "--out",
                str(out),
                "--provenance",
                str(prov),
            ]
            if limit:
                cmd += ["--limit", str(limit)]
            proc = run(cmd)
            print(proc.stdout, flush=True)
            if proc.returncode != 0:
                print(proc.stderr, flush=True)
                raise SystemExit(f"anchor eval failed for {anchor}/{variant}")
            data = json.loads(prov.read_text(encoding="utf-8"))
            entry = {
                "metrics": data["metrics"],
                "per_source_metrics": data["per_source_metrics"],
                "skeleton": data["skeleton"],
                "n_windows": data["n_windows"],
                "generate_s": data["generate_s"],
                "model_load_s": data["model_load_s"],
                "predictions_file": out.name,
                "predictions_sha256": data["predictions_sha256"],
                "provenance_file": prov.name,
                "provenance_sha256": sha256_file(prov),
            }
            if "aligned_subset" in data:
                entry["aligned_subset"] = data["aligned_subset"]
            if "qamats_qatan" in data:
                entry["qamats_qatan"] = data["qamats_qatan"]
            if "qq_folded" in data:
                entry["qq_folded"] = data["qq_folded"]
            anchor_entry["variants"][variant] = entry
        verdict["anchors"][anchor] = anchor_entry

    sums = []
    for path in sorted(OUT.iterdir()):
        if path.is_file() and path.name not in ("SHA256SUMS.txt", "verdict.json"):
            sums.append(f"{sha256_file(path)}  {path.name}\n")
    (OUT / "SHA256SUMS.txt").write_text("".join(sums), encoding="utf-8")
    verdict["sha256sums"] = sums
    verdict["wall_s"] = round(time.time() - t0, 1)
    (OUT / "verdict.json").write_text(json.dumps(verdict, indent=2) + "\n", encoding="utf-8")

    print("HEB_B9_ANCHORS_VERDICT_BEGIN", flush=True)
    print(json.dumps(verdict, indent=2), flush=True)
    print("HEB_B9_ANCHORS_VERDICT_END", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
