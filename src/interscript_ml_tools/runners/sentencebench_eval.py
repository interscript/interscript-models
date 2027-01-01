"""WO70 B9: shipped Persian G2P artifact on the external SentenceBench protocol.

Runs a shipped Persian G2P model over SentenceBench (400 sentences:
100 mana-tts + 88 commonvoice + 212 homograph; huggingface.co/datasets/
MahtaFetrat/SentenceBench, revision 7662d421) and scores the predictions
with the published protocol of github.com/MahtaFetrat/
Persian-G2P-Tools-Benchmark (MIT, commit 8ca3e7e9): the notebook's
average per-sentence jiwer CER ("PER") and its substring-containment
homograph accuracy. All protocol definitions live in
`interscript_ml_tools.harness.sentencebench`.

Model modes:
  --model <zip>          a shipped IMF v1 artifact (e.g. fas-phonemic-1.0).
                         Decode: single-row greedy via the repo's frozen
                         reference runtime (`runtime/src/interscript_ml`,
                         `Model.translate(max_len=256)`), the model card's
                         protocol of record. Output alphabet: repr 1
                         (SentenceBench-compatible) — no character map.
  --ge2pe-model <dir>    protocol cross-check: the published Homo-GE2PE
                         checkpoint (model-weights/homo-ge2pe.zip unzipped)
                         through the authors' GE2PE.py (--ge2pe-code points
                         at the directory holding GE2PE.py + Parsivar/),
                         `generate(..., use_rules=True)` then the notebook's
                         repr-2 -> repr-1 character map. This must reproduce
                         the published Homo-GE2PE notebook rows
                         (PER 3.9804 / Homograph 76.8868).
  --score-only           rescore an existing predictions JSONL.

Predictions JSONL carries SentenceBench text (GPL data): write it to the
private bucket, never into git. The provenance JSON carries hashes, counts
and metrics only — no corpus text.

Model decode needs the Python runtime (`interscript_ml`) importable;
`--score-only` needs no model runtime.

Usage:
  interscript-sentencebench-eval --model fas-phonemic-1.0.zip \\
      --out preds.jsonl --provenance provenance.json
  interscript-sentencebench-eval --score-only --preds preds.jsonl
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import platform
import sys
import time
from pathlib import Path

from interscript_ml_tools.harness import sentencebench as sb

DEFAULT_MAX_LEN = 256
DECODE_PROTOCOL = (
    "single-row greedy (num_beams=1), byte-level ByT5 input (byte+3, trailing EOS), "
    "max_len=256; repr-1 output alphabet, no character map"
)
GE2PE_PROTOCOL = (
    "authors' GE2PE.py generate(use_rules=True), batch_size=10, num_beams=5, "
    "max_length=512, early_stopping; notebook repr-2->repr-1 character map "
    "(a->A, $->S, /->a, 1->'', ;->Z, @->?, c->C)"
)


def library_versions() -> dict:
    """Importable library versions (diagnostic for generation drift)."""
    from importlib import metadata

    out: dict[str, str] = {"python": platform.python_version()}
    for pkg in ("numpy", "onnxruntime", "torch", "transformers", "tokenizers", "jiwer"):
        with contextlib.suppress(metadata.PackageNotFoundError):
            out[pkg] = metadata.version(pkg)
    return out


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


def load_gold(
    gold: Path | None, work: Path
) -> tuple[Path, list[sb.SentenceBenchRow], list[sb.BenchmarkRow]]:
    path = gold if gold is not None else sb.fetch_gold(work / "SentenceBench.csv")
    got = sha256_file(path)
    if got != sb.SENTENCEBENCH_CSV_SHA256:
        raise SystemExit(f"SentenceBench.csv sha256 mismatch: {got}")
    rows = sb.read_rows(path)
    sb.verify_rows(rows)
    bench = sb.benchmark_rows(rows)
    if len(bench) != sb.SENTENCEBENCH_ROWS:
        raise SystemExit(f"benchmark rows {len(bench)} != {sb.SENTENCEBENCH_ROWS}")
    return path, rows, bench


def decode_imf(
    model_path: Path, bench: list[sb.BenchmarkRow], max_len: int, strip_sensitivity: bool = False
) -> tuple[list[str], list[str] | None]:
    from interscript_ml.model import Model

    model = Model.load(model_path)
    t0 = time.time()
    preds: list[str] = []
    preds_strip: list[str] | None = [] if strip_sensitivity else None
    for i, row in enumerate(bench, 1):
        pred = model.translate(row.grapheme, max_len=max_len)
        preds.append(pred)
        if preds_strip is not None:
            stripped = row.grapheme.strip()
            if stripped == row.grapheme:
                preds_strip.append(pred)
            else:
                preds_strip.append(model.translate(stripped, max_len=max_len))
        if i % 50 == 0 or i == len(bench):
            rate = i / max(1e-9, time.time() - t0)
            print(f"[gen] {i}/{len(bench)} ({rate:.3f} sent/s)", flush=True)
    return preds, preds_strip


def decode_ge2pe(
    model_dir: Path, code_dir: Path, bench: list[sb.BenchmarkRow]
) -> tuple[list[str], list[str]]:
    if str(code_dir) not in sys.path:
        sys.path.insert(0, str(code_dir))
    # Parsivar's DictatioinNormalizer loads './Parsivar/resource/...'
    # relative to the working directory (the notebook unzips it in cwd).
    os.chdir(code_dir)
    from GE2PE import GE2PE

    g2p = GE2PE(model_path=str(model_dir))
    graphemes = [row.grapheme for row in bench]
    raw = g2p.generate(graphemes, use_rules=True)
    mapped = [sb.apply_ge2pe_mapping(out) for out in raw]
    return raw, mapped


def rescore(preds_path: Path, bench: list[sb.BenchmarkRow]) -> tuple[list[str], list[str], dict]:
    preds: list[str] = []
    raws: list[str] = []
    with preds_path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            rec = json.loads(line)
            preds.append(rec["prediction"])
            raws.append(rec.get("prediction_raw", rec["prediction"]))
    if len(preds) != len(bench):
        raise SystemExit(f"predictions {len(preds)} != benchmark {len(bench)}")
    return raws, preds, sb.score(preds, bench)


def write_predictions(
    out: Path,
    raws: list[str],
    preds: list[str],
    bench: list[sb.BenchmarkRow],
) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    verdicts = sb.row_verdicts(preds, bench)
    with out.open("w", encoding="utf-8") as fh:
        for rec, raw in zip(verdicts, raws, strict=True):
            rec["prediction_raw"] = raw
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="interscript-sentencebench-eval", description=__doc__
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--model", type=Path, help="shipped IMF v1 zip")
    group.add_argument("--ge2pe-model", type=Path, help="unzipped Homo-GE2PE checkpoint dir")
    group.add_argument("--score-only", action="store_true", help="rescore --preds")
    parser.add_argument("--ge2pe-code", type=Path, help="dir holding GE2PE.py + Parsivar/")
    parser.add_argument("--preds", type=Path, help="existing predictions JSONL (--score-only)")
    parser.add_argument("--gold", type=Path, help="local SentenceBench.csv (else fetch pinned)")
    parser.add_argument("--out", type=Path, help="predictions JSONL output (bucket path)")
    parser.add_argument("--provenance", type=Path, help="provenance JSON output")
    parser.add_argument("--max-len", type=int, default=DEFAULT_MAX_LEN)
    parser.add_argument("--work-dir", type=Path, default=Path("/tmp/fas-sentencebench-work"))
    parser.add_argument("--expected-sha256", default=None)
    parser.add_argument(
        "--strip-sensitivity",
        action="store_true",
        help="also decode whitespace-padded inputs stripped and report the secondary score",
    )
    args = parser.parse_args(argv)

    t0 = time.time()
    work = args.work_dir
    work.mkdir(parents=True, exist_ok=True)
    gold_path, rows, bench = load_gold(args.gold, work)

    prov: dict = {
        "run": "fas-b9-sentencebench",
        "protocol": {
            "name": "SentenceBench Persian G2P (Persian-G2P-Tools-Benchmark notebook)",
            "repo": sb.BENCHMARK_REPO,
            "commit": sb.BENCHMARK_COMMIT,
            "notebook": sb.BENCHMARK_NOTEBOOK,
            "license": sb.BENCHMARK_LICENSE,
            "gold_repo": sb.SENTENCEBENCH_REPO,
            "gold_revision": sb.SENTENCEBENCH_REVISION,
            "gold_sha256": sb.SENTENCEBENCH_CSV_SHA256,
            "gold_license": sb.SENTENCEBENCH_LICENSE,
            "rows": len(bench),
            "subsets": sb.SENTENCEBENCH_SUBSETS,
            "published_rows": sb.PUBLISHED_ROWS,
            "homoge2pe_notebook_run": sb.HOMOGE2PE_RUN,
        },
        "python": platform.python_version(),
        "platform": platform.platform(),
        "library_versions": library_versions(),
    }

    if args.score_only:
        if not args.preds:
            raise SystemExit("--score-only requires --preds")
        raws, preds, scores = rescore(args.preds, bench)
        prov["mode"] = "score-only"
        prov["predictions_sha256"] = sha256_file(args.preds)
        prov["scores"] = scores
    elif args.ge2pe_model:
        if not args.ge2pe_code:
            raise SystemExit("--ge2pe-model requires --ge2pe-code")
        t1 = time.time()
        raws, preds = decode_ge2pe(args.ge2pe_model, args.ge2pe_code, bench)
        generate_s = round(time.time() - t1, 1)
        scores = sb.score(preds, bench)
        prov["mode"] = "ge2pe"
        prov["decode_protocol"] = GE2PE_PROTOCOL
        prov["generate_s"] = generate_s
        prov["scores"] = scores
        if args.out:
            write_predictions(args.out, raws, preds, bench)
            prov["predictions_sha256"] = sha256_file(args.out)
    else:
        assert args.model is not None
        model_sha = sha256_file(args.model)
        if args.expected_sha256 and model_sha != args.expected_sha256:
            raise SystemExit(f"model zip sha256 mismatch: {model_sha}")
        t1 = time.time()
        preds, preds_strip = decode_imf(args.model, bench, args.max_len, args.strip_sensitivity)
        generate_s = round(time.time() - t1, 1)
        scores = sb.score(preds, bench)
        prov["mode"] = "imf"
        prov["model_id"] = model_id_from_zip(args.model)
        prov["model_file"] = args.model.name
        prov["model_sha256"] = model_sha
        prov["model_size"] = args.model.stat().st_size
        prov["decode_protocol"] = DECODE_PROTOCOL
        prov["max_len"] = args.max_len
        prov["generate_s"] = generate_s
        prov["scores"] = scores
        if preds_strip is not None:
            changed = sum(1 for a, b in zip(preds, preds_strip, strict=True) if a != b)
            prov["strip_sensitivity"] = {
                "note": "raw grapheme field is the primary protocol; this decodes grapheme.strip()",
                "rows_changed": changed,
                "scores": sb.score(preds_strip, bench),
            }
        if args.out:
            write_predictions(args.out, preds, preds, bench)
            prov["predictions_sha256"] = sha256_file(args.out)

    prov["wall_s"] = round(time.time() - t0, 1)
    if args.provenance:
        args.provenance.parent.mkdir(parents=True, exist_ok=True)
        args.provenance.write_text(json.dumps(prov, indent=2) + "\n", encoding="utf-8")
        prov["provenance_sha256"] = sha256_file(args.provenance)
    print("FAS_SENTENCEBENCH_VERDICT " + json.dumps(prov, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
