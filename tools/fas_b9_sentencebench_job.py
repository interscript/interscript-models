# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "numpy>=1.26",
#   "pyyaml>=6.0",
#   "onnxruntime>=1.23,<1.25",
# ]
# ///
"""WO70 B9 — Persian G2P SentenceBench evaluation job.

Dispatched on HF Jobs (cpu-xl, detached):

    hf jobs run --flavor cpu-xl -d --timeout 4h --secrets HF_TOKEN \\
      -v hf://buckets/Interscript/isx-training:/ckpt:rw \\
      python:3.12 bash -c '... pip install ...; python /repo/tools/fas_b9_sentencebench_job.py'

The job expects:
  /repo  the interscript-models PR checkout (this script's repo: harness,
         benchmark runner, frozen reference runtime at runtime/src)
  /ckpt  the isx-training bucket mount (outputs under
         /ckpt/wo70-b9-persian-sentencebench)

PARTS selects a subset of `sentencebench,ge2pe,overlap`:
  - sentencebench: download the shipped `fas-phonemic-1.0` zip (two release
    parts, each sha256- and size-verified, concatenated, whole-file sha256
    verified against models.yaml) and run
    benchmarks/fas_sentencebench_eval.py over the 400 pinned SentenceBench
    rows under the official Persian-G2P-Tools-Benchmark protocol; writes
    predictions JSONL + provenance JSON;
  - ge2pe: protocol cross-check — run the published Homo-GE2PE checkpoint
    (pinned HF revision) through the authors' GE2PE.py + Parsivar and the
    official scoring, and assert the published notebook rows
    (PER 3.9804 / Homograph 76.8868) reproduce. Pin transformers==4.52.3
    (the release a May-2025 `pip install transformers` installed): 4.49.0
    gives 4.4492 / 77.3585 (generation drift), 4.52.3 gives 3.9804 /
    76.8868 exactly (doc 2025-05-29 benchmark commit);
  - overlap: SentenceBench vs HomoRich training-split contamination audit
    (tools/fas_b9_overlap_audit.py).

The printed verdict carries metrics, hashes and counts only — no corpus
text; predictions with SentenceBench text stay in /ckpt (private bucket).
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

import yaml

REPO = Path(os.environ.get("REPO_DIR", "/repo"))
OUT = Path(os.environ.get("OUT_DIR", "/ckpt/wo70-b9-persian-sentencebench"))
WORK = Path(os.environ.get("WORK_DIR", "/tmp/fas-b9-work"))

MODEL_ID = "fas-phonemic-1.0"

# Published Homo-GE2PE cross-check inputs (HF model repo pinned revision).
HOMOGE2PE_REVISION = "9587f1e7966e41eaa0c514453cff7fb89db3473e"
HOMOGE2PE_BASE = (
    "https://huggingface.co/MahtaFetrat/Homo-GE2PE-Persian/resolve/" + HOMOGE2PE_REVISION
)
HOMOGE2PE_FILES = {
    "model-weights/homo-ge2pe.zip": (
        "773051971a8ec03f030c142664621852e34293688bba9350405a7f08110941fc"
    ),
    "assets/Parsivar.zip": "fe97e364feedd597a968a312876a3cf3eb55bb73f1bcb71658c616da3ed01226",
    "assets/GE2PE.py": "c37d7f30036a47deb38306bd0ff523721f70f409ec044278346a5137e60cf699",
}


def log(*args) -> None:
    print("[fas-b9]", *args, flush=True)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    log(f"GET {url}")
    with urllib.request.urlopen(url) as response, dest.open("wb") as fh:
        while chunk := response.read(1 << 20):
            fh.write(chunk)
    return dest


def fetch_model(model_id: str) -> tuple[Path, dict]:
    """Download + verify the shipped artifact (split parts concatenated)."""
    spec = yaml.safe_load((REPO / "models.yaml").read_text(encoding="utf-8"))
    entries = spec.get("models", spec)
    entry = entries[model_id]
    dest = WORK / entry["filename"]
    parts = entry.get("parts")
    ok = dest.exists() and sha256_file(dest) == entry["sha256"]
    meta = {"id": model_id, "filename": dest.name}
    if not ok:
        if parts:
            chunks = []
            for idx, part in enumerate(parts):
                p = WORK / f"{Path(entry['filename']).name}.part-{idx:02d}"
                if not p.exists() or sha256_file(p) != part["sha256"]:
                    download(part["url"], p)
                got = sha256_file(p)
                if got != part["sha256"]:
                    raise SystemExit(f"part {idx} sha256 mismatch: {got}")
                if p.stat().st_size != part["size"]:
                    raise SystemExit(f"part {idx} size mismatch: {p.stat().st_size}")
                meta.setdefault("parts", []).append(
                    {"sha256": got, "size": p.stat().st_size}
                )
                chunks.append(p)
            with dest.open("wb") as out:
                for p in chunks:
                    with p.open("rb") as fh:
                        shutil.copyfileobj(fh, out, 1 << 20)
        else:
            download(entry["url"], dest)
    got = sha256_file(dest)
    if got != entry["sha256"]:
        raise SystemExit(f"artifact sha256 mismatch for {model_id}: {got}")
    if dest.stat().st_size != entry["size"]:
        raise SystemExit(f"artifact size mismatch for {model_id}: {dest.stat().st_size}")
    meta.update({"sha256": got, "size": dest.stat().st_size})
    log(f"verified {model_id} sha256={got[:12]} size={dest.stat().st_size}")
    return dest, meta


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{REPO / 'src'}:{REPO / 'runtime' / 'src'}"
    log("RUN", " ".join(cmd))
    return subprocess.run(cmd, env=env, text=True, capture_output=True, **kw)


def prepare_ge2pe() -> tuple[Path, Path]:
    """Download + unpack Homo-GE2PE checkpoint, Parsivar and GE2PE.py."""
    files: dict[str, Path] = {}
    for rel, expected in HOMOGE2PE_FILES.items():
        dest = WORK / "homoge2pe-src" / rel
        if not dest.exists() or sha256_file(dest) != expected:
            download(f"{HOMOGE2PE_BASE}/{rel}", dest)
        if sha256_file(dest) != expected:
            raise SystemExit(f"Homo-GE2PE file sha256 mismatch: {rel}")
        files[rel] = dest
    model_dir = WORK / "homo-ge2pe"
    if not (model_dir / "config.json").exists():
        if model_dir.exists():
            shutil.rmtree(model_dir)
        with zipfile.ZipFile(files["model-weights/homo-ge2pe.zip"]) as zf:
            zf.extractall(model_dir)
    code_dir = WORK / "ge2pe-code"
    if not (code_dir / "Parsivar" / "normalizer.py").exists():
        code_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(files["assets/Parsivar.zip"]) as zf:
            zf.extractall(code_dir)
    shutil.copyfile(files["assets/GE2PE.py"], code_dir / "GE2PE.py")
    # The notebook's compatibility fix for modern Python (token_merger.py).
    tm = code_dir / "Parsivar" / "token_merger.py"
    src = tm.read_text(encoding="utf-8")
    fixed = src.replace(
        "from collections import Iterable", "from collections.abc import Iterable"
    )
    if fixed != src:
        tm.write_text(fixed, encoding="utf-8")
    return model_dir, code_dir


def main() -> int:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(REPO / "src"))
    import harness.sentencebench as sb

    parts = {
        p.strip()
        for p in os.environ.get("PARTS", "sentencebench,ge2pe,overlap").split(",")
        if p.strip()
    }
    verdict: dict = {"run": "fas-b9-sentencebench", "parts": sorted(parts)}
    gold = sb.fetch_gold(WORK / "SentenceBench.csv")
    verdict["gold"] = {
        "sha256": sb.SENTENCEBENCH_CSV_SHA256,
        "revision": sb.SENTENCEBENCH_REVISION,
    }

    if "sentencebench" in parts:
        model_path, meta = fetch_model(MODEL_ID)
        out = OUT / "fas-phonemic-1.0.preds.jsonl"
        prov = OUT / "fas-phonemic-1.0.provenance.json"
        proc = run(
            [
                sys.executable,
                str(REPO / "benchmarks" / "fas_sentencebench_eval.py"),
                "--model", str(model_path),
                "--gold", str(gold),
                "--out", str(out),
                "--provenance", str(prov),
                "--expected-sha256", meta["sha256"],
                "--strip-sensitivity",
                "--work-dir", str(WORK / "eval"),
            ]
        )
        print(proc.stdout, flush=True)
        if proc.returncode != 0:
            print(proc.stderr, flush=True)
            raise SystemExit("sentencebench eval failed")
        data = json.loads(prov.read_text(encoding="utf-8"))
        verdict["sentencebench"] = {
            "model": meta,
            "scores": data["scores"],
            "strip_sensitivity": data.get("strip_sensitivity"),
            "generate_s": data.get("generate_s"),
            "predictions_file": out.name,
            "predictions_sha256": data.get("predictions_sha256"),
            "provenance_file": prov.name,
        }

    if "ge2pe" in parts:
        model_dir, code_dir = prepare_ge2pe()
        out = OUT / "homoge2pe-repro.preds.jsonl"
        prov = OUT / "homoge2pe-repro.provenance.json"
        proc = run(
            [
                sys.executable,
                str(REPO / "benchmarks" / "fas_sentencebench_eval.py"),
                "--ge2pe-model", str(model_dir),
                "--ge2pe-code", str(code_dir),
                "--gold", str(gold),
                "--out", str(out),
                "--provenance", str(prov),
                "--work-dir", str(WORK / "eval-ge2pe"),
            ],
            cwd=str(code_dir),
        )
        print(proc.stdout, flush=True)
        if proc.returncode != 0:
            print(proc.stderr, flush=True)
            raise SystemExit("Homo-GE2PE reproduction failed")
        data = json.loads(prov.read_text(encoding="utf-8"))
        scores = data["scores"]
        expected = sb.HOMOGE2PE_RUN
        d_per = round(abs(scores["per_pct"] - expected["per_pct"]), 4)
        d_hom = round(abs(scores["homograph_acc_pct"] - expected["homograph_acc_pct"]), 4)
        verdict["homoge2pe_repro"] = {
            "scores": scores,
            "published_notebook": expected,
            "abs_delta_per": d_per,
            "abs_delta_homograph": d_hom,
            "reproduced": bool(d_per <= 0.01 and d_hom <= 0.01),
            "generate_s": data.get("generate_s"),
            "predictions_file": out.name,
            "predictions_sha256": data.get("predictions_sha256"),
            "provenance_file": prov.name,
        }

    if "overlap" in parts:
        out = OUT / "overlap-audit.json"
        proc = run(
            [
                sys.executable,
                str(REPO / "tools" / "fas_b9_overlap_audit.py"),
                "--gold", str(gold),
                "--out", str(out),
                "--work-dir", str(WORK / "overlap"),
            ]
        )
        print(proc.stdout, flush=True)
        if proc.returncode != 0:
            print(proc.stderr, flush=True)
            raise SystemExit("overlap audit failed")
        data = json.loads(out.read_text(encoding="utf-8"))
        verdict["overlap"] = {
            "file": out.name,
            "sha256": sha256_file(out),
            "train_overlap": data["overlap"]["train"]["total"],
            "train_homograph_hits": data["homograph_subset_in_train"]["hits"],
            "windows_intersection": data["window_overlap_40_stride_20"]["intersection"],
        }

    # Adopt outputs of a previous (partial) run from the bucket directory.
    if "sentencebench" not in verdict:
        prov_path = OUT / "fas-phonemic-1.0.provenance.json"
        if prov_path.exists():
            data = json.loads(prov_path.read_text(encoding="utf-8"))
            verdict["sentencebench"] = {
                "scores": data["scores"],
                "strip_sensitivity": data.get("strip_sensitivity"),
                "generate_s": data.get("generate_s"),
                "predictions_file": "fas-phonemic-1.0.preds.jsonl",
                "predictions_sha256": data.get("predictions_sha256"),
                "provenance_file": prov_path.name,
                "adopted_from_existing_output": True,
            }
    if "homoge2pe_repro" not in verdict:
        prov_path = OUT / "homoge2pe-repro.provenance.json"
        if prov_path.exists():
            data = json.loads(prov_path.read_text(encoding="utf-8"))
            scores = data["scores"]
            expected = sb.HOMOGE2PE_RUN
            d_per = round(abs(scores["per_pct"] - expected["per_pct"]), 4)
            d_hom = round(
                abs(scores["homograph_acc_pct"] - expected["homograph_acc_pct"]), 4
            )
            verdict["homoge2pe_repro"] = {
                "scores": scores,
                "published_notebook": expected,
                "abs_delta_per": d_per,
                "abs_delta_homograph": d_hom,
                "reproduced": bool(d_per <= 0.01 and d_hom <= 0.01),
                "generate_s": data.get("generate_s"),
                "predictions_file": "homoge2pe-repro.preds.jsonl",
                "predictions_sha256": data.get("predictions_sha256"),
                "provenance_file": prov_path.name,
                "adopted_from_existing_output": True,
            }

    verdict["wall_s"] = round(time.time() - t0, 1)
    sums = []
    for path in sorted(OUT.iterdir()):
        if path.is_file() and path.name not in ("SHA256SUMS.txt", "verdict.json"):
            sums.append(f"{sha256_file(path)}  {path.name}\n")
    (OUT / "SHA256SUMS.txt").write_text("".join(sums), encoding="utf-8")
    verdict["sha256sums"] = sums
    (OUT / "verdict.json").write_text(json.dumps(verdict, indent=2) + "\n", encoding="utf-8")
    print("FAS_B9_VERDICT_BEGIN", flush=True)
    print(json.dumps(verdict, indent=2), flush=True)
    print("FAS_B9_VERDICT_END", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
