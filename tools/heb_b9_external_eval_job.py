# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "numpy>=1.26",
#   "pyyaml>=6.0",
#   "onnxruntime>=1.23,<1.24",
# ]
# ///
"""WO70 B9 — Hebrew external-protocol evaluation job (Nakdimon + MILIM).

Dispatched on HF Jobs (cpu-xl, detached):

    hf jobs uv run --flavor cpu-xl -d --timeout 4h --secrets HF_TOKEN \\
      -v hf://buckets/Interscript/isx-training:/ckpt:rw \\
      tools/heb_b9_external_eval_job.py

The job expects:
  /repo  the interscript-models PR checkout (this script's repo, harness +
         benchmarks)
  /py    interscript-py at the pinned runtime commit (src/ on PYTHONPATH)
  /ckpt  the isx-training bucket mount (outputs under /ckpt/heb-b9)

It downloads from models.yaml (sha256-verified) and the pinned external
protocols (Nakdimon gold tree; MILIM-Bench gold.tsv), then runs:
  - benchmarks/heb_nakdimon_eval.py: DEC/CHA/WOR/VOC on the Nakdimon test
    set for heb-vocalized-plane-3.0 and multi-vocalized-base-1.0;
  - benchmarks/heb_milim_bench.py: MILIM-Bench WER/CER for the same two
    artifacts through the nikud_to_ipa rules chain;
  - benchmarks/heb_g2p_bench.py: the 250-sentence phonikud benchmark for
    the plane artifact (same-model pair with MILIM).

PARTS=nakdimon,milim,phonikud (env) selects a subset; NAKDIMON_WORKERS
sets the parallel Nakdimon decode processes (default 1); OUT_DIR selects
the bucket output directory (default /ckpt/heb-b9).

Predictions and provenance land in /ckpt/heb-b9; the printed verdict carries
metrics and sha256s only — no Hebrew corpus text.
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
PYSRC = Path(os.environ.get("PY_SRC", "/py/src"))
OUT = Path(os.environ.get("OUT_DIR", "/ckpt/heb-b9"))
WORK = Path(os.environ.get("WORK_DIR", "/tmp/heb-b9-work"))

MODELS = ["heb-vocalized-plane-3.0", "multi-vocalized-base-1.0"]
NAKDIMON_KINDS = {
    "heb-vocalized-plane-3.0": ("plane", "heb-nakdimon-plane-3.0"),
    "multi-vocalized-base-1.0": ("imf", "heb-nakdimon-multi-vocalized-base-1.0"),
}
MILIM_KINDS = {
    "heb-vocalized-plane-3.0": ("plane", "interscript-plane-3.0"),
    "multi-vocalized-base-1.0": ("imf", "interscript-multi-vocalized-base-1.0"),
}


def log(*args) -> None:
    print("[heb-b9]", *args, flush=True)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch_artifact(model_id: str) -> tuple[Path, dict]:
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
    log(f"verified {model_id} sha256={got[:12]} size={dest.stat().st_size}")
    return dest, {"id": model_id, "filename": dest.name, "sha256": got, "size": dest.stat().st_size}


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{REPO / 'src'}:{PYSRC}"
    log("RUN", " ".join(cmd))
    return subprocess.run(cmd, env=env, text=True, capture_output=True, **kw)


def main() -> int:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(REPO / "src"))
    import harness.milim as milim
    import harness.nakdimon as nakdimon

    verdict: dict = {"run": "heb-b9-external", "repo": str(REPO), "py_src": str(PYSRC)}
    parts = {
        p.strip()
        for p in os.environ.get("PARTS", "nakdimon,milim,phonikud").split(",")
        if p.strip()
    }
    verdict["parts"] = sorted(parts)
    artifacts = {}
    for model_id in MODELS:
        path, meta = fetch_artifact(model_id)
        artifacts[model_id] = (path, meta)

    gold_dir = WORK / "nakdimon-gold"
    milim_gold = WORK / "milim-gold.tsv"
    if "nakdimon" in parts:
        gold_dir = nakdimon.fetch_gold(gold_dir)
        log("nakdimon gold verified", nakdimon.GOLD_MANIFEST_SHA256[:12])
    if "milim" in parts:
        milim_gold = milim.fetch_gold(milim_gold)
        log("milim gold verified", milim.MILIM_GOLD_SHA256[:12])
    verdict["gold"] = {
        "nakdimon_manifest_sha256": nakdimon.GOLD_MANIFEST_SHA256,
        "nakdimon_commit": nakdimon.NAKDIMON_COMMIT,
        "milim_sha256": milim.MILIM_GOLD_SHA256,
        "milim_revision": milim.MILIM_REVISION,
    }

    # --- Nakdimon DEC/CHA/WOR/VOC ---
    verdict["nakdimon"] = {}
    if "nakdimon" in parts:
        for model_id, (kind, stem) in NAKDIMON_KINDS.items():
            model_path, meta = artifacts[model_id]
            out = OUT / f"{stem}.preds.jsonl"
            prov = OUT / f"{stem}.provenance.json"
            proc = run(
                [
                    sys.executable,
                    str(REPO / "benchmarks" / "heb_nakdimon_eval.py"),
                    "--kind", kind,
                    "--model", str(model_path),
                    "--gold-dir", str(gold_dir),
                    "--out", str(out),
                    "--provenance", str(prov),
                    "--workers", os.environ.get("NAKDIMON_WORKERS", "1"),
                ]
            )
            print(proc.stdout, flush=True)
            if proc.returncode != 0:
                print(proc.stderr, flush=True)
                raise SystemExit(f"nakdimon eval failed for {model_id}")
            data = json.loads(prov.read_text(encoding="utf-8"))
            verdict["nakdimon"][model_id] = {
                "metrics_pct": data["metrics"],
                "n_windows": data.get("n_windows"),
                "generate_s": data.get("generate_s"),
                "model_sha256": meta["sha256"],
                "predictions_sha256": data.get("predictions_sha256"),
                "predictions_file": out.name,
                "provenance_file": prov.name,
            }

    # --- MILIM-Bench G2P (both artifacts through the rules chain) ---
    verdict["milim"] = {}
    if "milim" in parts:
        for model_id, (kind, column) in MILIM_KINDS.items():
            model_path, meta = artifacts[model_id]
            out = OUT / f"{column}.preds.tsv"
            prov = OUT / f"{column}.provenance.json"
            proc = run(
                [
                    sys.executable,
                    str(REPO / "benchmarks" / "heb_milim_bench.py"),
                    "--kind", kind,
                    "--model", str(model_path),
                    "--gold", str(milim_gold),
                    "--column", column,
                    "--out", str(out),
                    "--provenance", str(prov),
                ]
            )
            print(proc.stdout, flush=True)
            if proc.returncode != 0:
                print(proc.stderr, flush=True)
                raise SystemExit(f"milim eval failed for {model_id}")
            data = json.loads(prov.read_text(encoding="utf-8"))
            verdict["milim"][model_id] = {
                "micro": data["scores"]["micro"],
                "macro": data["scores"]["macro"],
                "stress_stripped_micro": data["scores_stress_stripped_informational"]["micro"],
                "n_fallback_rows": data.get("n_fallback_rows"),
                "generate_s": data.get("generate_s"),
                "model_sha256": meta["sha256"],
                "predictions_sha256": data.get("predictions_sha256"),
                "predictions_file": out.name,
                "provenance_file": prov.name,
            }

    # --- phonikud 250-sentence benchmark (plane artifact; same-model row) ---
    if "phonikud" in parts:
        plane_path, _ = artifacts["heb-vocalized-plane-3.0"]
        proc = run(
            [
                sys.executable,
                str(REPO / "benchmarks" / "heb_g2p_bench.py"),
                str(plane_path),
            ]
        )
        print(proc.stdout, flush=True)
        if proc.returncode != 0:
            print(proc.stderr, flush=True)
            raise SystemExit("phonikud bench failed")
        phonikud_line = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
        verdict["phonikud_plane_3.0"] = {
            "result": json.loads(phonikud_line[-1]) if phonikud_line else None,
            "model_sha256": artifacts["heb-vocalized-plane-3.0"][1]["sha256"],
        }
        (OUT / "phonikud-plane-3.0.verdict.json").write_text(
            json.dumps(verdict["phonikud_plane_3.0"], indent=2) + "\n", encoding="utf-8"
        )

    verdict["wall_s"] = round(time.time() - t0, 1)
    sums = []
    for path in sorted(OUT.iterdir()):
        if path.is_file() and path.name != "SHA256SUMS.txt":
            sums.append(f"{sha256_file(path)}  {path.name}\n")
    (OUT / "SHA256SUMS.txt").write_text("".join(sums), encoding="utf-8")
    verdict["sha256sums"] = sums
    (OUT / "verdict.json").write_text(json.dumps(verdict, indent=2) + "\n", encoding="utf-8")
    print("HEB_B9_VERDICT_BEGIN", flush=True)
    print(json.dumps(verdict, indent=2), flush=True)
    print("HEB_B9_VERDICT_END", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
