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
"""WO585 — Persian two-model register router prototype: per-row inference.

Issue #585: the Persian line is two models — the crown
`fas-vocalized-base-1.0` (run-078-fas-diac-base/best) and the poetry
specialist `fas-vocalized-poetry-1.0` (run-101-fas-poetry-specialist/best).
Per-input routing is owner-held; this job produces the per-row evidence a
router prototype is measured against (the router itself is evaluated by
`scripts/wo585_fas_router_analyze_hf.py`).

Decodes BOTH checkpoints on BOTH pinned splits under the lineage protocol
of record (identical to the WO94 clean-instrument and WO99 poetry-gate
evaluators): greedy num_beams=1, MAXLEN 256, bs 16, bf16 autocast;
per-row raw char CER = lev(pred, gold) / max(1, len(gold)), row-mean;
word accuracy = pred.strip() == gold.strip().

Splits (pins verified in-job):
  poetry      /ckpt/run-089-fas-poetry-eval/fas-poetry-eval.jsonl
              3,497 Ganjoor verses, sha256 94f318f6...
  docs_full   /ckpt/run-076-fas-diac-retrain/test.jsonl
              9,288 docs rows, sha256 67513aa1... (historical instrument)
  docs_clean  /ckpt/wo94-docs-instrument/docs-test-clean/docs-test-clean.jsonl
              7,621 rows, sha256 61f2b760...; verified to be an in-order
              subsequence of docs_full (re-scored from the same decodes).

Outputs (private bucket only; corpus text never enters git):
  /ckpt/wo-585-fas-router/rows-metrics.jsonl       per-row CERs, no text
  /ckpt/wo-585-fas-router/preds/<model>-<split>.jsonl
  /ckpt/wo-585-fas-router/infer-verdict.json
  /ckpt/wo-585-fas-router/SHA256SUMS.txt
  /ckpt/wo-585-fas-router/DONE

Usage (a100-large, detached):
  hf jobs uv run --flavor a100-large -d --timeout 4h -s HF_TOKEN \\
    -v hf://buckets/Interscript/isx-training:/ckpt:rw \\
    --name wo585-fas-router-infer scripts/wo585_fas_router_infer_hf.py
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

DOCS_CLEAN_DIR = ROOT / "wo94-docs-instrument/docs-test-clean"
DOCS_CLEAN_PATH = DOCS_CLEAN_DIR / "docs-test-clean.jsonl"
DOCS_CLEAN_SHA = "61f2b760d5fc5b89569998cc8a2627588495cbdd00d1521d916d61bcc8341dc9"
DOCS_CLEAN_ROWS = 7621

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

# Pinned rows of record (rounding of the published verdicts).
# crown poetry baseline 0.3367 is a 4-decimal WO66 record; the 6-decimal
# rows are the WO94/WO99 verdicts.
EXPECTED = {
    ("crown", "poetry"): (0.3367, 5e-4),
    ("crown", "docs_clean"): (0.006527, 1e-6),
    ("poetry", "poetry"): (0.148401, 1e-6),
    ("poetry", "docs_clean"): (0.199303, 1e-6),
}


def log(msg: object) -> None:
    print("[wo585]", msg, flush=True)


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
    except ImportError:  # fallback (pure python, same value)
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


def verify_pins() -> tuple[list[tuple[str, str]], list[tuple[str, str]],
                           list[tuple[str, str]], list[int]]:
    got = sha256_file(POETRY_PATH)
    if got != POETRY_SHA:
        raise SystemExit(f"PIN FAIL: poetry eval sha {got} != {POETRY_SHA}")
    poetry = load_pairs(POETRY_PATH)
    if len(poetry) != POETRY_ROWS:
        raise SystemExit(f"PIN FAIL: poetry rows {len(poetry)} != {POETRY_ROWS}")
    log(f"[pins] poetry eval sha ok, rows={len(poetry)}")

    got = sha256_file(DOCS_FULL_PATH)
    if got != DOCS_FULL_SHA:
        raise SystemExit(f"PIN FAIL: docs full sha {got} != {DOCS_FULL_SHA}")
    docs_full = load_pairs(DOCS_FULL_PATH)
    if len(docs_full) != DOCS_FULL_ROWS:
        raise SystemExit(
            f"PIN FAIL: docs full rows {len(docs_full)} != {DOCS_FULL_ROWS}"
        )
    log(f"[pins] docs full sha ok, rows={len(docs_full)}")

    for line in (DOCS_CLEAN_DIR / "SHA256SUMS.txt").read_text(
        encoding="utf-8"
    ).splitlines():
        if not line.strip():
            continue
        sha, name = line.split("  ", 1)
        if sha256_file(DOCS_CLEAN_DIR / name) != sha:
            raise SystemExit(f"PIN FAIL: clean instrument {name}")
    got = sha256_file(DOCS_CLEAN_PATH)
    if got != DOCS_CLEAN_SHA:
        raise SystemExit(f"PIN FAIL: docs clean sha {got} != {DOCS_CLEAN_SHA}")
    docs_clean = load_pairs(DOCS_CLEAN_PATH)
    if len(docs_clean) != DOCS_CLEAN_ROWS:
        raise SystemExit(
            f"PIN FAIL: docs clean rows {len(docs_clean)} != {DOCS_CLEAN_ROWS}"
        )

    # clean instrument is an in-order subsequence of the full split
    clean_idx: list[int] = []
    j = 0
    for i, row in enumerate(docs_full):
        if j < len(docs_clean) and row == docs_clean[j]:
            clean_idx.append(i)
            j += 1
    if j != len(docs_clean):
        raise SystemExit(
            f"PIN FAIL: clean docs aligned {j}/{len(docs_clean)} rows"
        )
    log(f"[pins] docs clean sha ok, rows={len(docs_clean)}, aligned in full")
    return poetry, docs_full, docs_clean, clean_idx


def verify_model_hashes() -> None:
    for name, spec in MODELS.items():
        path = spec["ckpt"] / "model.safetensors"
        got = sha256_file(path)
        if got != spec["safetensors_sha256"]:
            raise SystemExit(
                f"PIN FAIL: {name} model.safetensors sha {got} != "
                f"{spec['safetensors_sha256']}"
            )
        log(f"[pins] {name} checkpoint sha ok ({got[:12]}…)")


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
    (OUT / "preds").mkdir(exist_ok=True)

    poetry, docs_full, docs_clean, clean_idx = verify_pins()
    verify_model_hashes()

    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

    all_preds: dict[str, dict[str, list[str]]] = {}
    for name, spec in MODELS.items():
        tok = AutoTokenizer.from_pretrained(spec["ckpt"])
        model = AutoModelForSeq2SeqLM.from_pretrained(spec["ckpt"]).cuda().eval()
        log(f"[model] {name} ({spec['id']}) loaded")
        p_poetry = decode_all(model, tok, poetry, f"{name}-poetry")
        p_docs = decode_all(model, tok, docs_full, f"{name}-docs")
        all_preds[name] = {"poetry": p_poetry, "docs_full": p_docs}
        for split in ("poetry", "docs_full"):
            path = OUT / "preds" / f"{name}-{split}.jsonl"
            with path.open("w", encoding="utf-8") as fh:
                for i, pred in enumerate(all_preds[name][split]):
                    fh.write(
                        json.dumps({"i": i, "pred": pred}, ensure_ascii=False)
                        + "\n"
                    )
            log(f"[write] {path.name} rows={len(all_preds[name][split])}")
        del model
        torch.cuda.empty_cache()

    # ---- per-row CERs (no corpus text) ----
    def row_cers(name: str, split: str, rows: list[tuple[str, str]],
                 idx: list[int] | None = None) -> tuple[list[float], list[int]]:
        preds = all_preds[name][split]
        ids = idx if idx is not None else list(range(len(rows)))
        cers, exact = [], []
        for k in ids:
            gold = rows[k][1]
            pred = preds[k]
            cers.append(lev(pred, gold) / max(1, len(gold)))
            exact.append(1 if pred.strip() == gold.strip() else 0)
        return cers, exact

    per_split: dict[str, dict[str, dict]] = {}
    rows_metrics_path = OUT / "rows-metrics.jsonl"
    with rows_metrics_path.open("w", encoding="utf-8") as fh:
        for split in ("poetry", "docs_full", "docs_clean"):
            if split == "poetry":
                pred_split, rows, idx = "poetry", poetry, None
            elif split == "docs_full":
                pred_split, rows, idx = "docs_full", docs_full, None
            else:
                pred_split, rows, idx = "docs_full", docs_full, clean_idx
            crown_c, crown_x = row_cers("crown", pred_split, rows, idx)
            poetry_c, poetry_x = row_cers("poetry", pred_split, rows, idx)
            per_split[split] = {}
            n = len(crown_c)
            for k in range(n):
                fh.write(json.dumps({
                    "split": split, "i": k,
                    "cer_crown": round(crown_c[k], 8),
                    "cer_poetry": round(poetry_c[k], 8),
                    "exact_crown": bool(crown_x[k]),
                    "exact_poetry": bool(poetry_x[k]),
                }) + "\n")
            for name, cers, exact in (
                ("crown", crown_c, crown_x), ("poetry", poetry_c, poetry_x)
            ):
                mean = sum(cers) / max(1, len(cers))
                per_split[split][name] = {
                    "rows": n,
                    "cer_row_mean": round(mean, 6),
                    "cer_row_mean_raw": mean,
                    "word_acc": round(sum(exact) / max(1, n), 6),
                }
            log(f"[metric] {split}: crown={per_split[split]['crown']['cer_row_mean']} "
                f"poetry={per_split[split]['poetry']['cer_row_mean']}")

    # ---- reproduction checks ----
    checks = {}
    for (name, split), (expected, tol) in EXPECTED.items():
        got = per_split[split][name]["cer_row_mean_raw"]
        delta = abs(got - expected)
        checks[f"{name}/{split}"] = {
            "expected": expected, "measured": round(got, 6),
            "abs_delta": round(delta, 8), "tolerance": tol,
            "reproduced": bool(delta <= tol),
        }
        log(f"[check] {name}/{split} measured={got:.6f} "
            f"expected={expected} delta={delta:.6f} "
            f"ok={delta <= tol}")

    verdict = {
        "issue": "585",
        "campaign": "WO585 Persian two-model per-input router prototype",
        "protocol": (
            "greedy num_beams=1 MAXLEN 256 bs 16 bf16; per-row raw char CER "
            "= lev(pred, gold) / max(1, len(gold)), row-mean; word_acc = "
            "pred.strip() == gold.strip() (the WO94/WO99 lineage evaluator)"
        ),
        "splits": {
            "poetry": {"path": str(POETRY_PATH), "sha256": POETRY_SHA,
                       "rows": POETRY_ROWS},
            "docs_full": {"path": str(DOCS_FULL_PATH), "sha256": DOCS_FULL_SHA,
                          "rows": DOCS_FULL_ROWS},
            "docs_clean": {"path": str(DOCS_CLEAN_PATH),
                           "sha256": DOCS_CLEAN_SHA,
                           "rows": DOCS_CLEAN_ROWS,
                           "alignment": "in-order subsequence of docs_full"},
        },
        "models": {
            name: {
                "id": spec["id"],
                "checkpoint": str(spec["ckpt"]),
                "model_safetensors_sha256": spec["safetensors_sha256"],
            }
            for name, spec in MODELS.items()
        },
        "metrics": per_split,
        "reproduction_checks": checks,
        "all_reproduced": all(c["reproduced"] for c in checks.values()),
        "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "elapsed_s": round(time.time() - t0, 1),
    }
    (OUT / "infer-verdict.json").write_text(
        json.dumps(verdict, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )

    sums = []
    for rel in [
        "infer-verdict.json",
        "rows-metrics.jsonl",
        "preds/crown-poetry.jsonl",
        "preds/crown-docs_full.jsonl",
        "preds/poetry-poetry.jsonl",
        "preds/poetry-docs_full.jsonl",
    ]:
        sums.append(f"{sha256_file(OUT / rel)}  {rel}")
    (OUT / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")
    (OUT / "DONE").write_text("ok\n", encoding="utf-8")
    log(f"[done] elapsed={time.time() - t0:.0f}s all_reproduced="
        f"{verdict['all_reproduced']}")


if __name__ == "__main__":
    main()
