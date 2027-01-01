# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "transformers<5",
#   "accelerate>=0.26",
#   "sentencepiece",
#   "huggingface_hub>=0.26",
# ]
# ///
"""WO585 — Persian colloquial-register eval slice: per-row inference (#585).

Decodes BOTH shipped Persian checkpoints on the pinned cc-fa-web
colloquial-register eval slice (gold-free probe; the source is raw web
text with no vocalization gold):

  crown   fas-vocalized-base-1.0    /ckpt/run-078-fas-diac-base/best
  poetry  fas-vocalized-poetry-1.0  /ckpt/run-101-fas-poetry-specialist/best

Decode protocol: the WO585/WO99 lineage protocol of record — greedy
num_beams=1, MAXLEN 256, bs 16, bf16 autocast; input = slice `src`. No
gold exists on this slice, so no CER is computed here; the gold-free
register/routing probe metrics are computed by
`scripts/wo585_fas_colloquial_analyze_hf.py`.

Pins verified in-job:
  - colloquial manifest sha256 (from env COLLOQUIAL_MANIFEST_SHA)
  - slice file sha256 (from manifest)
  - both model.safetensors sha256 pins (same pins as WO585)

Outputs (private bucket only):
  /ckpt/wo-585-fas-router/colloquial/preds/crown-colloquial.jsonl
  /ckpt/wo-585-fas-router/colloquial/preds/poetry-colloquial.jsonl
  /ckpt/wo-585-fas-router/colloquial/infer-verdict.json
  /ckpt/wo-585-fas-router/colloquial/SHA256SUMS.txt (updated)
  /ckpt/wo-585-fas-router/colloquial/INFER_DONE

Usage (a100-large, detached):
  hf jobs uv run --flavor a100-large -d --timeout 4h -s HF_TOKEN \\
    -v hf://buckets/Interscript/isx-training:/ckpt:rw \\
    -e COLLOQUIAL_MANIFEST_SHA=<sha> \\
    --name wo585-fas-colloquial-infer \\
    scripts/wo585_fas_colloquial_infer_hf.py
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

import torch

ROOT = Path("/ckpt")
OUT = ROOT / "wo-585-fas-router/colloquial"
MAXLEN = 256
BS = 16

SLICE_PATH = OUT / "cc-fa-web-colloquial-eval.jsonl"
MANIFEST_PATH = OUT / "manifest.json"

MODELS = {
    "crown": {
        "id": "fas-vocalized-base-1.0",
        "ckpt": ROOT / "run-078-fas-diac-base/best",
        "safetensors_sha256": (
            "9c4f8ac7b7854d017e73bdf7b42e8c3c1d06241409d60d6c21cd957bb574ba0b"
        ),
    },
    "poetry": {
        "id": "fas-vocalized-poetry-1.0",
        "ckpt": ROOT / "run-101-fas-poetry-specialist/best",
        "safetensors_sha256": (
            "4472bbf34ae11b93507ccea39e550b53ca917b117b9ffe8bbe8caf9caf3f517e"
        ),
    },
}


def log(msg: object) -> None:
    print("[wo585-coll-infer]", msg, flush=True)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def update_sums(entries: dict[str, str]) -> None:
    path = OUT / "SHA256SUMS.txt"
    lines: list[str] = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            name = line.split("  ", 1)[1]
            if name not in entries:
                lines.append(line)
    for name, sha in entries.items():
        lines.append(f"{sha}  {name}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def verify_pins() -> list[dict]:
    expected_manifest = os.environ.get("COLLOQUIAL_MANIFEST_SHA", "").strip()
    if not expected_manifest:
        raise SystemExit("PIN FAIL: COLLOQUIAL_MANIFEST_SHA env not set")
    got = sha256_file(MANIFEST_PATH)
    if got != expected_manifest:
        raise SystemExit(
            f"PIN FAIL: manifest sha {got} != {expected_manifest}"
        )
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    if not manifest["status"].startswith("PROTOTYPE"):
        raise SystemExit("PIN FAIL: manifest status unexpected")
    got = sha256_file(SLICE_PATH)
    if got != manifest["file"]["sha256"]:
        raise SystemExit(
            f"PIN FAIL: slice sha {got} != {manifest['file']['sha256']}"
        )
    rows: list[dict] = []
    with SLICE_PATH.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))
    if len(rows) != manifest["file"]["rows"]:
        raise SystemExit(
            f"PIN FAIL: slice rows {len(rows)} != {manifest['file']['rows']}"
        )
    if [r["i"] for r in rows] != list(range(len(rows))):
        raise SystemExit("PIN FAIL: slice indices not contiguous")
    if any(not (r.get("src") or "").strip() for r in rows):
        raise SystemExit("PIN FAIL: empty src in slice")
    log(f"pins ok: slice rows={len(rows)} sha={got[:12]}...")
    return rows


def verify_model_hashes() -> None:
    for name, spec in MODELS.items():
        path = spec["ckpt"] / "model.safetensors"
        got = sha256_file(path)
        if got != spec["safetensors_sha256"]:
            raise SystemExit(
                f"PIN FAIL: {name} model.safetensors sha {got} != "
                f"{spec['safetensors_sha256']}"
            )
        log(f"[pins] {name} checkpoint sha ok ({got[:12]}...)")


@torch.no_grad()
def decode_all(model, tok, srcs: list[str], tag: str) -> list[str]:
    preds: list[str] = []
    t0 = time.time()
    for i in range(0, len(srcs), BS):
        batch = srcs[i:i + BS]
        enc = tok(batch, return_tensors="pt", padding=True,
                  truncation=True, max_length=MAXLEN).to("cuda")
        with torch.autocast("cuda", torch.bfloat16):
            gen = model.generate(**enc, max_new_tokens=MAXLEN, num_beams=1)
        preds.extend(tok.batch_decode(gen, skip_special_tokens=True))
        if (i // BS) % 25 == 0:
            log(f"[decode-{tag}] {i + len(batch)}/{len(srcs)} "
                f"({time.time() - t0:.0f}s)")
    log(f"[decode-{tag}] done {len(preds)} rows in {time.time() - t0:.0f}s")
    return preds


def main() -> None:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "preds").mkdir(exist_ok=True)

    rows = verify_pins()
    verify_model_hashes()
    srcs = [r["src"] for r in rows]

    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

    preds_files: dict[str, str] = {}
    summary: dict[str, dict] = {}
    for name, spec in MODELS.items():
        tok = AutoTokenizer.from_pretrained(spec["ckpt"])
        model = AutoModelForSeq2SeqLM.from_pretrained(
            spec["ckpt"]
        ).cuda().eval()
        log(f"[model] {name} ({spec['id']}) loaded")
        preds = decode_all(model, tok, srcs, name)
        path = OUT / "preds" / f"{name}-colloquial.jsonl"
        with path.open("w", encoding="utf-8") as fh:
            for i, pred in enumerate(preds):
                fh.write(json.dumps({"i": i, "pred": pred},
                                    ensure_ascii=False) + "\n")
        preds_files[f"preds/{name}-colloquial.jsonl"] = sha256_file(path)
        byte_lens = [len(p.encode("utf-8")) for p in preds]
        summary[name] = {
            "rows": len(preds),
            "empty_pred_rows": sum(1 for p in preds if not p.strip()),
            "pred_bytes_max": max(byte_lens) if byte_lens else 0,
            "pred_bytes_ge_256_rows": sum(1 for b in byte_lens if b >= 256),
        }
        log(f"[write] {path.name} rows={len(preds)} "
            f"empty={summary[name]['empty_pred_rows']}")
        del model
        torch.cuda.empty_cache()

    verdict = {
        "issue": "585",
        "campaign": "WO585 Persian colloquial-register eval slice — "
                    "gold-free register/routing probe",
        "status": "PROTOTYPE — owner-approved evaluation slice; no release, "
                  "no version",
        "protocol": (
            "greedy num_beams=1 MAXLEN 256 bs 16 bf16; input = slice src; "
            "the WO585/WO99 lineage decode protocol of record. No gold "
            "exists on cc-fa-web: CER is NOT computed on this slice."
        ),
        "slice": {
            "path": "cc-fa-web-colloquial-eval.jsonl",
            "sha256": sha256_file(SLICE_PATH),
            "manifest_sha256": sha256_file(MANIFEST_PATH),
            "rows": len(rows),
        },
        "models": {
            name: {
                "id": spec["id"],
                "checkpoint": str(spec["ckpt"]),
                "model_safetensors_sha256": spec["safetensors_sha256"],
            }
            for name, spec in MODELS.items()
        },
        "preds": preds_files,
        "summary": summary,
        "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "elapsed_s": round(time.time() - t0, 1),
    }
    (OUT / "infer-verdict.json").write_text(
        json.dumps(verdict, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )
    entries = dict(preds_files)
    entries["infer-verdict.json"] = sha256_file(OUT / "infer-verdict.json")
    update_sums(entries)
    (OUT / "INFER_DONE").write_text("ok\n", encoding="utf-8")
    log(f"[done] elapsed={time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
