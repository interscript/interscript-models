# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "transformers<5",
#   "accelerate>=0.26",
#   "sentencepiece",
#   "Levenshtein",
#   "huggingface_hub>=0.26",
# ]
# ///
"""WO585 provenance check — the historical `fas-diac-base-1.0` (run-077) row.

Issue #585. The WO66/WO99 records carry the poetry gate "baseline
(crown) 0.3367" and the historical docs row 0.603%. The name
`fas-diac-base-1.0` at release (WO47, 2026-10-19) was run-077/best
(byt5-small); the shipped crown `fas-vocalized-base-1.0` (WO94,
2026-11-27) is the run-078 lineage (byt5-base). This job decodes
run-077/best on the same pinned splits under the same protocol as
`scripts/wo585_fas_router_infer_hf.py` to attribute the historical
numbers.

Output: /ckpt/wo-585-fas-router/run077-check.json (counts only).
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import torch

ROOT = Path("/ckpt")
OUT = ROOT / "wo-585-fas-router"
MAXLEN = 256
BS = 16

POETRY_PATH = ROOT / "run-089-fas-poetry-eval/fas-poetry-eval.jsonl"
POETRY_SHA = "94f318f688b556bea7cb6011570c6d64043bf8b38c939e218199426ad49b48e6"
POETRY_ROWS = 3497
DOCS_FULL_PATH = ROOT / "run-076-fas-diac-retrain/test.jsonl"
DOCS_FULL_SHA = "67513aa16ec142abde1df2d1782d548aa84f3841c171150b53a7ba82cb60b95f"
DOCS_FULL_ROWS = 9288
DOCS_CLEAN_PATH = ROOT / "wo94-docs-instrument/docs-test-clean/docs-test-clean.jsonl"
DOCS_CLEAN_SHA = "61f2b760d5fc5b89569998cc8a2627588495cbdd00d1521d916d61bcc8341dc9"
DOCS_CLEAN_ROWS = 7621
CKPT = ROOT / "run-077-fas-diac-epochs/best"


def log(msg: object) -> None:
    print("[wo585-r77]", msg, flush=True)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def lev(a: str, b: str) -> int:
    try:
        from Levenshtein import distance

        return distance(a, b)
    except ImportError:
        prev = list(range(len(b) + 1))
        for i, ca in enumerate(a, 1):
            cur = [i]
            for j, cb in enumerate(b, 1):
                cur.append(min(prev[j] + 1, cur[j - 1] + 1,
                               prev[j - 1] + (ca != cb)))
            prev = cur
        return prev[-1]


def load_pairs(path: Path) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            s, t = (r.get("src") or "").strip(), (r.get("tgt") or "").strip()
            if s and t:
                rows.append((s, t))
    return rows


@torch.no_grad()
def decode_all(model, tok, rows: list[tuple[str, str]], tag: str) -> list[str]:
    preds: list[str] = []
    t0 = time.time()
    for i in range(0, len(rows), BS):
        batch = [s for s, _ in rows[i:i + BS]]
        enc = tok(batch, return_tensors="pt", padding=True,
                  truncation=True, max_length=MAXLEN).to("cuda")
        with torch.autocast("cuda", torch.bfloat16):
            gen = model.generate(**enc, max_new_tokens=MAXLEN, num_beams=1)
        preds.extend(tok.batch_decode(gen, skip_special_tokens=True))
        if (i // BS) % 50 == 0:
            log(f"[decode-{tag}] {i + len(batch)}/{len(rows)} "
                f"({time.time() - t0:.0f}s)")
    log(f"[decode-{tag}] done {len(preds)} rows in {time.time() - t0:.0f}s")
    return preds


def main() -> None:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    got = sha256_file(POETRY_PATH)
    if got != POETRY_SHA:
        raise SystemExit(f"PIN FAIL: poetry sha {got}")
    got = sha256_file(DOCS_FULL_PATH)
    if got != DOCS_FULL_SHA:
        raise SystemExit(f"PIN FAIL: docs full sha {got}")
    got = sha256_file(DOCS_CLEAN_PATH)
    if got != DOCS_CLEAN_SHA:
        raise SystemExit(f"PIN FAIL: docs clean sha {got}")
    poetry = load_pairs(POETRY_PATH)
    docs_full = load_pairs(DOCS_FULL_PATH)
    docs_clean = load_pairs(DOCS_CLEAN_PATH)
    if (len(poetry), len(docs_full), len(docs_clean)) != (
            POETRY_ROWS, DOCS_FULL_ROWS, DOCS_CLEAN_ROWS):
        raise SystemExit("PIN FAIL: row counts")
    clean_idx: list[int] = []
    j = 0
    for i, row in enumerate(docs_full):
        if j < len(docs_clean) and row == docs_clean[j]:
            clean_idx.append(i)
            j += 1
    if j != len(docs_clean):
        raise SystemExit("PIN FAIL: docs clean alignment")
    model_sha = sha256_file(CKPT / "model.safetensors")
    log(f"pins ok; run-077 model.safetensors sha {model_sha[:16]}…")

    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(CKPT)
    model = AutoModelForSeq2SeqLM.from_pretrained(CKPT).cuda().eval()
    p_poetry = decode_all(model, tok, poetry, "run077-poetry")
    p_docs = decode_all(model, tok, docs_full, "run077-docs")

    def score(preds: list[str], rows: list[tuple[str, str]],
              idx: list[int] | None = None) -> dict:
        ids = idx if idx is not None else list(range(len(rows)))
        cers, exact = [], []
        for k in ids:
            gold = rows[k][1]
            pred = preds[k]
            cers.append(lev(pred, gold) / max(1, len(gold)))
            exact.append(1 if pred.strip() == gold.strip() else 0)
        mean = sum(cers) / max(1, len(cers))
        return {"rows": len(cers), "cer_row_mean": round(mean, 6),
                "cer_row_mean_raw": mean,
                "word_acc": round(sum(exact) / max(1, len(exact)), 6)}

    result = {
        "issue": "585",
        "purpose": "attribute the WO66/WO99 historical fas-diac-base-1.0 "
                   "poetry/register rows (0.3367 poetry; 0.603% docs)",
        "model": {
            "id": "fas-diac-base-1.0 (historical name; run-077 lineage)",
            "checkpoint": str(CKPT),
            "model_safetensors_sha256": model_sha,
            "backbone": "google/byt5-small",
        },
        "protocol": "greedy num_beams=1 MAXLEN 256 bs 16 bf16; per-row raw "
                    "char CER row-mean (identical to the WO585 inference job)",
        "metrics": {
            "poetry": score(p_poetry, poetry),
            "docs_full": score(p_docs, docs_full),
            "docs_clean": score(p_docs, docs_full, clean_idx),
        },
        "recorded_historical": {"poetry": 0.3367, "docs": 0.00603},
        "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "elapsed_s": round(time.time() - t0, 1),
    }
    path = OUT / "run077-check.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n",
                    encoding="utf-8")
    sums_path = OUT / "SHA256SUMS.txt"
    lines = []
    if sums_path.exists():
        lines = [ln for ln in sums_path.read_text(encoding="utf-8").splitlines()
                 if ln.strip() and not ln.endswith("  run077-check.json")]
    lines.append(f"{sha256_file(path)}  run077-check.json")
    sums_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (OUT / "RUN077_CHECK_DONE").write_text("ok\n", encoding="utf-8")
    log("[metrics] " + json.dumps(result["metrics"]))
    log(f"[done] elapsed={time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
