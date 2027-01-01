"""WO70 B9: shipped Thai G2P artifact on the public PyThaiNLP thai-g2p-v4 test set.

Runs a shipped IMF v1 artifact (`tha-phonemic-1.0`) over the pinned
`pythainlp/thai-g2p-v4-dataset` splits (CC0-1.0, revision a85c204f, word
-> `/.../`-wrapped Thai IPA) and scores exact match, character CER and
phoneme-token PER (`interscript_ml_tools.harness.thai_g2p_v4`). The
dataset's authors' own model `pythainlp/thaig2p-v4` publishes
validation-split exact-match 88.29%; the official held-out split is `test`
(8,076 rows).

Decode protocol: single-row greedy (num_beams=1) via the repo's frozen
reference runtime (`runtime/src/interscript_ml`, `Model.translate(max_len=256)`),
byte-level ByT5 input; the model's whitespace token output (base phonemes,
`.` separators, pure Chao-tone tokens) is joined without spaces to form
the IPA string compared with the slash-stripped dataset target.

Predictions JSONL carries the CC0 dataset text: write to the private
bucket, not git. Provenance JSON carries hashes/counts/metrics only.

Model decode needs the Python runtime (`interscript_ml`) importable;
`--score-only` needs no model runtime.

Usage:
  interscript-tha-g2p-v4-eval --model tha-phonemic-1.0.zip \\
      --split test --out preds.jsonl --provenance provenance.json
  interscript-tha-g2p-v4-eval --score-only --preds preds.jsonl --split test
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import time
from pathlib import Path

from interscript_ml_tools.harness import thai_g2p_v4 as thai

DEFAULT_MAX_LEN = 256
DECODE_PROTOCOL = (
    "single-row greedy (num_beams=1), byte-level ByT5 input (byte+3, trailing EOS), "
    "max_len=256; whitespace-token phoneme output joined without spaces"
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def model_id_from_zip(path: Path) -> str:
    import zipfile

    import yaml

    with zipfile.ZipFile(path) as zf:
        if "metadata.yaml" in zf.namelist():
            meta = yaml.safe_load(zf.read("metadata.yaml")) or {}
            return str(meta.get("id", ""))
    return ""


def write_predictions(
    out: Path, preds: list[str], rows: list[thai.ThaiG2PRow], index_offset: int = 0
) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fh:
        for i, (pred, row) in enumerate(zip(preds, rows, strict=True)):
            i += index_offset
            gold = row.gold
            pred_str = thai.prediction_string(pred)
            ptoks = thai.prediction_tokens(pred)
            gtoks = thai.tokenize_ipa(gold)
            char_edits = thai.lev_tokens(list(pred_str), list(gold))
            token_edits = thai.lev_tokens(ptoks, gtoks)
            rec = {
                "i": i,
                "word": row.word,
                "gold_ipa": row.ipa,
                "gold_tokens": gtoks,
                "prediction": pred,
                "pred_string": pred_str,
                "exact": pred_str == gold,
                "char_edits": char_edits,
                "gold_chars": len(gold),
                "token_edits": token_edits,
                "gold_tokens_n": len(gtoks),
                "row_cer": round(char_edits / max(1, len(gold)), 6),
                "row_per": round(token_edits / max(1, len(gtoks)), 6),
            }
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="interscript-tha-g2p-v4-eval", description=__doc__
    )
    parser.add_argument("--model", type=Path, help="shipped IMF v1 zip")
    parser.add_argument("--score-only", action="store_true")
    parser.add_argument("--preds", type=Path, help="existing predictions JSONL")
    parser.add_argument("--split", choices=sorted(thai.SPLITS), default="test")
    parser.add_argument("--gold-parquet", type=Path, help="local pinned split parquet")
    parser.add_argument("--out", type=Path, help="predictions JSONL output (bucket path)")
    parser.add_argument("--provenance", type=Path, help="provenance JSON output")
    parser.add_argument("--max-len", type=int, default=DEFAULT_MAX_LEN)
    parser.add_argument(
        "--work-dir", type=Path, default=Path("/tmp/tha-g2p-v4-work")
    )
    parser.add_argument("--expected-sha256", default=None)
    parser.add_argument("--shard-index", type=int, default=0)
    parser.add_argument("--shard-count", type=int, default=1)
    args = parser.parse_args(argv)
    if not (0 <= args.shard_index < args.shard_count):
        parser.error("--shard-index must be in [0, --shard-count)")
    if not args.model and not args.score_only:
        parser.error("--model is required unless --score-only")

    t0 = time.time()
    work = args.work_dir
    work.mkdir(parents=True, exist_ok=True)
    if args.gold_parquet:
        parquet = args.gold_parquet
        if sha256_file(parquet) != thai.split_sha256(args.split):
            raise SystemExit("split parquet sha256 mismatch")
    else:
        parquet = thai.fetch_split(args.split, work / f"thai-g2p-v4-{args.split}.parquet")
    all_rows = thai.read_split(parquet)
    if len(all_rows) != thai.split_rows(args.split):
        raise SystemExit(f"split rows {len(all_rows)} != {thai.split_rows(args.split)}")
    n_all = len(all_rows)
    start = n_all * args.shard_index // args.shard_count
    end = n_all * (args.shard_index + 1) // args.shard_count
    rows = all_rows[start:end]
    noise = thai.dataset_noise(rows)

    prov: dict = {
        "run": "tha-b9-g2p-v4",
        "protocol": {
            "name": "PyThaiNLP thai-g2p-v4 split scoring (exact match + char CER + token PER)",
            "dataset_repo": thai.DATASET_REPO,
            "dataset_revision": thai.DATASET_REVISION,
            "dataset_license": thai.DATASET_LICENSE,
            "dataset_source_repo": thai.DATASET_SOURCE_REPO,
            "dataset_source_license": thai.DATASET_SOURCE_LICENSE,
            "split": args.split,
            "split_file": thai.SPLITS[args.split][0],
            "split_sha256": thai.split_sha256(args.split),
            "split_rows": thai.split_rows(args.split),
            "published_anchor": {
                "model": thai.PYTHAINLP_MODEL,
                "model_revision": thai.PYTHAINLP_MODEL_REVISION,
                "model_license": thai.PYTHAINLP_MODEL_LICENSE,
                "split": "validation",
                "exact_match_pct": thai.PYTHAINLP_VALIDATION_EXACT_MATCH_PCT,
                "note": "model card: 'Best validation exact-match accuracy: 0.8829'",
            },
            "dataset_noise": noise,
            "shard_index": args.shard_index,
            "shard_count": args.shard_count,
            "row_range": [start, end],
        },
        "python": platform.python_version(),
        "platform": platform.platform(),
    }

    if args.score_only:
        if not args.preds:
            raise SystemExit("--score-only requires --preds")
        preds = []
        with args.preds.open(encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    preds.append(json.loads(line)["prediction"])
        if len(preds) != len(rows):
            raise SystemExit(f"predictions {len(preds)} != rows {len(rows)}")
        prov["mode"] = "score-only"
        prov["predictions_sha256"] = sha256_file(args.preds)
        prov["scores"] = thai.score(preds, rows)
    else:
        assert args.model is not None
        model_sha = sha256_file(args.model)
        if args.expected_sha256 and model_sha != args.expected_sha256:
            raise SystemExit(f"model zip sha256 mismatch: {model_sha}")
        from interscript_ml.model import Model

        model = Model.load(args.model)
        t1 = time.time()
        preds = []
        for i, row in enumerate(rows, 1):
            preds.append(model.translate(row.word, max_len=args.max_len))
            if i % 250 == 0 or i == len(rows):
                rate = i / max(1e-9, time.time() - t1)
                print(f"[gen] {i}/{len(rows)} ({rate:.3f} word/s)", flush=True)
        prov["mode"] = "imf"
        prov["model_id"] = model_id_from_zip(args.model)
        prov["model_file"] = args.model.name
        prov["model_sha256"] = model_sha
        prov["model_size"] = args.model.stat().st_size
        prov["decode_protocol"] = DECODE_PROTOCOL
        prov["max_len"] = args.max_len
        prov["generate_s"] = round(time.time() - t1, 1)
        prov["scores"] = thai.score(preds, rows)
        if args.out:
            write_predictions(args.out, preds, rows, index_offset=start)
            prov["predictions_sha256"] = sha256_file(args.out)

    prov["wall_s"] = round(time.time() - t0, 1)
    if args.provenance:
        args.provenance.parent.mkdir(parents=True, exist_ok=True)
        args.provenance.write_text(json.dumps(prov, indent=2) + "\n", encoding="utf-8")
        prov["provenance_sha256"] = sha256_file(args.provenance)
    print("THA_G2P_V4_VERDICT " + json.dumps(prov, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
