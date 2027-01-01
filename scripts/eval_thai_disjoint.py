#!/usr/bin/env python3
"""Disjoint-split evaluation for Thai phonemic models (WO82, issue #610).

Decodes one checkpoint on a split produced by
``build_thai_disjoint_split.py`` with the unchanged eval protocol
(single-row greedy, num_beams=1, max_input_length=256,
max_new_tokens=256 — the eval_thai_lex.py / eval_thai_tone.py protocol)
and scores the predictions with ``score_pairs`` imported UNCHANGED from
``scripts/eval_thai_tone.py`` (metric
``skeleton_aligned_tone_accuracy_v1``): phoneme-token PER, string CER and
the WO82 tone accuracy.

Split identity is verified against the disjoint manifest before decode
(sha256 + row count). Writes a counts-only verdict JSON; no corpus text
is persisted or printed.

Usage (HF Job, bucket mounted at /ckpt):
  E_CKPT=run-080-thai-lex-v6a E_SPLIT_KIND=raw \\
  E_OUT=run-080-thai-evaldisjoint/verdict-tha-phonemic-1.0-disjoint.json \\
  python /ckpt/run-080-thai-evaldisjoint/eval_thai_disjoint.py

Environment:
  E_ROOT       mount root (default /ckpt); relative E_* paths resolve here
  E_DATA       split run dir under E_ROOT (default run-080-thai-evaldisjoint)
  E_MANIFEST   manifest path (default <E_ROOT>/<E_DATA>/manifest.json)
  E_SPLIT_KIND raw | marked (default raw)
  E_CKPT       checkpoint run dir under E_ROOT (default run-080-thai-lex-v6a)
  E_OUT        verdict path (default <E_ROOT>/<E_DATA>/verdict-<kind>.json)
  E_MODEL      model label recorded in the verdict
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from eval_thai_tone import load_split, score_pairs  # noqa: E402

MAX_INPUT_LENGTH = 256
MAX_NEW_TOKENS = 256
DECODE = ("single-row greedy, num_beams=1, max_input_length=256, "
          "max_new_tokens=256 (eval_thai_lex.py protocol)")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resolve_path(root: Path, value: str) -> Path:
    """Resolve a manifest/out/run-dir path: absolute stays, relative is under root."""
    path = Path(value)
    return path if path.is_absolute() else root / path


def resolve_split(manifest_path: Path, data_dir: Path, kind: str) -> tuple[Path, dict, dict]:
    if not manifest_path.exists():
        raise SystemExit(f"manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    splits = manifest.get("splits", {})
    if kind not in splits:
        raise SystemExit(f"split kind {kind!r} not in manifest (have "
                         f"{sorted(splits)})")
    split_meta = splits[kind]
    return data_dir / split_meta["file"], split_meta, manifest


def verify_split_file(split_path: Path, split_meta: dict) -> tuple[str, list[tuple[str, str]]]:
    if not split_path.exists():
        raise SystemExit(f"split file not found: {split_path}")
    sha = sha256_file(split_path)
    expected_sha = split_meta.get("sha256")
    if expected_sha is not None and sha != expected_sha:
        raise SystemExit(f"split sha256 {sha} != manifest {expected_sha}")
    rows = load_split(split_path)
    expected_rows = split_meta.get("rows")
    if expected_rows is not None and len(rows) != expected_rows:
        raise SystemExit(f"split rows {len(rows)} != manifest {expected_rows}")
    return sha, rows


def build_meta(*, data_dir: str, manifest: dict, kind: str, split_meta: dict,
               split_sha: str, rows: int, ckpt_dir: Path, latest_name: str,
               model_label: str, script_path: Path) -> dict:
    sources = manifest["sources"]
    meta = {
        "model": model_label,
        "run_dir": ckpt_dir.name,
        "checkpoint": latest_name,
        "split": f"{data_dir}/{split_meta['file']}",
        "split_kind": kind,
        "split_sha256": split_sha,
        "split_rows": rows,
        "split_id": manifest["split_id"],
        "disjoint_filter": manifest["filter"],
        "source_clean_split": sources["clean_split"]["file"],
        "source_clean_split_sha256": sources["clean_split"]["sha256"],
        "source_lexicon": sources["lexicon"]["file"],
        "source_lexicon_sha256": sources["lexicon"]["sha256"],
        "lexicon_entries": sources["lexicon"]["entries"],
        "clean_rows_lexicon_hit_excluded": manifest["counts"]["lexicon_hit_rows"],
        "input_transform": split_meta["input_transform"],
        "decode": DECODE,
        "evaluation_script": "scripts/eval_thai_disjoint.py",
        "evaluation_script_sha256": sha256_file(script_path),
        "tone_metric_script_sha256": sha256_file(HERE / "eval_thai_tone.py"),
    }
    for key in ("segmenter", "engine", "marker", "pythainlp_version"):
        if split_meta.get(key) is not None:
            meta[key] = split_meta[key]
    return meta


def decode_pairs(ckpt_dir: Path, dev: list[tuple[str, str]],
                 model_label: str) -> tuple[str, list[tuple[str, str]]]:
    import torch
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

    eps = sorted(ckpt_dir.glob("oepoch-*"), key=lambda p: int(p.name.split("-")[1]))
    if not eps:
        raise SystemExit(f"no oepoch-* checkpoints in {ckpt_dir}")
    latest = eps[-1]
    model = AutoModelForSeq2SeqLM.from_pretrained(latest).cuda().eval()
    tok = AutoTokenizer.from_pretrained(latest)
    print(f"[eval-disjoint] {model_label} {ckpt_dir.name}/{latest.name}, "
          f"{len(dev)} rows", flush=True)

    pairs: list[tuple[str, str]] = []
    with torch.no_grad():
        for i, (src, tgt) in enumerate(dev, 1):
            ids = tok(src, return_tensors="pt", truncation=True,
                      max_length=MAX_INPUT_LENGTH).input_ids.cuda()
            out = model.generate(ids, max_new_tokens=MAX_NEW_TOKENS, num_beams=1)
            pred = tok.decode(out[0], skip_special_tokens=True)
            pairs.append((pred, tgt))
            if i % 500 == 0:
                print(f"[eval-disjoint] decoded {i}/{len(dev)}", flush=True)
    return latest.name, pairs


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=os.environ.get("E_ROOT", "/ckpt"))
    ap.add_argument("--data-dir", default=os.environ.get(
        "E_DATA", "run-080-thai-evaldisjoint"))
    ap.add_argument("--manifest", default=os.environ.get("E_MANIFEST"))
    ap.add_argument("--split-kind", default=os.environ.get("E_SPLIT_KIND", "raw"))
    ap.add_argument("--ckpt-run", default=os.environ.get(
        "E_CKPT", "run-080-thai-lex-v6a"))
    ap.add_argument("--out", default=os.environ.get("E_OUT"))
    ap.add_argument("--model", default=os.environ.get("E_MODEL", "tha-phonemic-1.0"))
    args = ap.parse_args()

    from huggingface_hub import HfApi

    root = Path(args.root)
    data_dir_str = args.data_dir
    data_dir = resolve_path(root, data_dir_str)
    ckpt_dir = resolve_path(root, args.ckpt_run)
    manifest_path = (resolve_path(root, args.manifest) if args.manifest
                     else data_dir / "manifest.json")
    out_path = (resolve_path(root, args.out) if args.out
                else data_dir / f"verdict-{args.split_kind}.json")

    split_path, split_meta, manifest = resolve_split(
        manifest_path, data_dir, args.split_kind)
    split_sha, dev = verify_split_file(split_path, split_meta)
    latest_name, pairs = decode_pairs(ckpt_dir, dev, args.model)

    meta = build_meta(
        data_dir=data_dir_str, manifest=manifest, kind=args.split_kind,
        split_meta=split_meta, split_sha=split_sha, rows=len(dev),
        ckpt_dir=ckpt_dir, latest_name=latest_name, model_label=args.model,
        script_path=Path(__file__).resolve(),
    )
    verdict = score_pairs(pairs, meta=meta)
    summary = {
        "model": verdict["model"],
        "checkpoint": verdict["checkpoint"],
        "split_kind": verdict["split_kind"],
        "split_sha256": verdict["split_sha256"],
        "rows": verdict["rows"],
        "per": verdict["per"],
        "string_cer": verdict["string_cer"],
        "token_errors": verdict["token_errors"],
        "phoneme_tokens": verdict["phoneme_tokens"],
        "aligned_pairs": verdict["tone"]["aligned_pairs"],
        "tone_accuracy": verdict["tone"]["tone_accuracy"],
        "tone_accuracy_gold_toned": verdict["tone"]["tone_accuracy_gold_toned"],
        "tone_error_count": verdict["tone"]["tone_error_count"],
        "gold_toned_pairs": verdict["tone"]["gold_toned_pairs"],
        "gold_toned_error_count": verdict["tone"]["gold_toned_error_count"],
    }
    print(json.dumps(summary), flush=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(verdict, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")
    HfApi(token=True)  # mounted-bucket writeback flushes on shutdown


if __name__ == "__main__":
    main()
