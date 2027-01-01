#!/usr/bin/env python3
"""WO68 B7 — MekongPhon Khmer seed-lexicon ingest (issue #579).

Audits the public MekongPhon artifacts, pins the upstream file hashes,
and stages the Khmer seed lexicon as a sha-pinned, decontaminated
multi-task ``<ipa>`` split.

Upstream (audited 2027-01-01): github.com/byu-matrix-lab/MekongPhon
@ f80f6c1840c4818b51e05f2e00cded4701a5b662 — repo carries NO LICENSE
file (GitHub API license null; README has no licence section); the
LREC 2026 paper (ACL Anthology 2026.lrec-1.129) is CC BY 4.0 for the
paper only; the HF model card (byumatrixlab/khmer-ipa) declares
apache-2.0 for the weights. Owner accepted the licence/terms risk on
#579 (2027-01-01) and approved the ingest + B7 retrain.

What is public today:
  data/lexicons/khmer_lexicon.csv   8,040 Khmer word->IPA pairs (tone-free)
  data/splits/khmer_train.csv       7,940-word lexicon split
  data/splits/khmer_eval.csv        100-word lexicon split
  data/sampled/khmer_500.csv        500-entry qualitative sample
  data/opus_download/*.sh           raw OPUS mono URLs
  pipeline/, training/              scripts (pipeline `clean.KhmerCleaner`
                                    is not published; the 1.3M-sentence
                                    corpus is reproducible from OPUS, not
                                    distributed as a file)
The 1,314,779-sentence Khmer corpus and its train/val/test split
(1,194,923 / 60,460 / 60,461 in the paper) are NOT committed upstream;
only the seed lexicon is ingested here.

Decontamination (exact word match, the house word-level rule): an
upstream entry is dropped from training if its orth matches any source
of the pinned evaluable splits — multi-test 997 (run-090) and the
run-081 latn test 895 — or the upstream eval split (100).

Outputs ({"src": "<ipa> {orth}", "tgt": "{ipa}"} JSONL lines):
  mekongphon-ipa-all.jsonl       8,040 rows (train + test + excluded)
  mekongphon-ipa-train.jsonl     7,141 rows (decontaminated train)
  mekongphon-ipa-test.jsonl      100 rows (upstream khmer_eval.csv)
  mekongphon-ipa-excluded.jsonl  799 rows (held-out overlap, audit)
  khm-multi-mekong-train.jsonl   26,094 rows = run-090 multi-train
                                 18,953 + MekongPhon 7,141 (run-091 mix)
  MANIFEST.json

Prints counts and sha256 only — never corpus text.

Usage:
  python scripts/build_khm_mekongphon.py \
      --upstream /path/to/MekongPhon \
      --multi-train /path/to/khm-multi-train.jsonl \
      --multi-test /path/to/khm-multi-test.jsonl \
      --latn-test /path/to/khmer-translit/run-081-recovery/test.jsonl \
      --out /out/dir
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

UPSTREAM_REPO = "byu-matrix-lab/MekongPhon"
UPSTREAM_COMMIT = "f80f6c1840c4818b51e05f2e00cded4701a5b662"
UPSTREAM_SNAPSHOT = "2027-01-01"

UPSTREAM_FILES = {
    "data/lexicons/khmer_lexicon.csv": (
        "10b7b2fde9bcedbc300461aa7a4e788581c411de2fbefabeeae30489ac0d4911",
        8040),
    "data/splits/khmer_train.csv": (
        "804c76aa5aca2e3d141338b94ce9dbf1d994d0e7258da6fc474caf7c485c4ca4",
        7940),
    "data/splits/khmer_eval.csv": (
        "3d93a49c0162b5de4374c51d742fab0d2f5f975251c09664faefc9870535df49",
        100),
    "data/sampled/khmer_500.csv": (
        "586c7b7885f999b3fbe972747ad44ed4e9801fb168a62881155b2a8c2232a160",
        500),
}

# pinned eval split hashes (run-090 dev + run-081 latn test)
MULTI_TEST_SHA = \
    "65fd851f2d17fa2807fdbc50c49d91a15b7b39d9edfc39ab617b5fc14bf98944"
LATN_TEST_SHA = \
    "8173d8c65645a69ad98c2dd5b20e741b2063b70837df6e9a36e81a2dd435f286"
MULTI_TRAIN_SHA = \
    "3d250854b3d3a616001d6cd775083e782e1aac979b2731974fa9514dbc9a3a7c"

EXPECTED_MULTI_TEST_ROWS = 997
EXPECTED_LATN_TEST_ROWS = 895
EXPECTED_MULTI_TRAIN_ROWS = 18953


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def strip_prefix(src: str) -> str:
    return src.split(" ", 1)[1] if src.startswith("<") else src


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in
            path.read_text(encoding="utf-8").splitlines() if line.strip()]


def read_csv_pairs(path: Path) -> list[tuple[str, str]]:
    with path.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))
    header = rows[0]
    if header != ["orth", "pron_no_tones"]:
        raise SystemExit(f"unexpected header in {path}: {header}")
    return [(orth, pron) for orth, pron in rows[1:]]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def decontaminate(
    lexicon: list[tuple[str, str]],
    our_eval: set[str],
    upstream_eval_orth: set[str],
) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    """Split the lexicon into (all, train, test, excluded) <ipa> rows.

    Exact word match only (the house word-level decontamination rule):
    a row is train only if its orth is absent from both our pinned eval
    sources and the upstream eval split.
    """
    all_rows: list[dict] = []
    train_rows: list[dict] = []
    test_rows: list[dict] = []
    excluded_rows: list[dict] = []
    for orth, pron in lexicon:
        src = f"<ipa> {orth}"
        if orth in upstream_eval_orth:
            split = "test"
            test_rows.append({"src": src, "tgt": pron, "split": "test"})
        elif orth in our_eval:
            split = "excluded"
            excluded_rows.append(
                {"src": src, "tgt": pron, "split": "excluded"})
        else:
            split = "train"
            train_rows.append({"src": src, "tgt": pron, "split": "train"})
        all_rows.append({"src": src, "tgt": pron, "split": split})
    if len({r["src"] for r in all_rows}) != len(all_rows):
        raise SystemExit("duplicate orth in MekongPhon lexicon")
    train_orth = {r["src"].split(" ", 1)[1] for r in train_rows}
    if train_orth & our_eval:
        raise SystemExit("decontamination failed: train overlaps our eval")
    if train_orth & upstream_eval_orth:
        raise SystemExit("decontamination failed: train overlaps upstream eval")
    return all_rows, train_rows, test_rows, excluded_rows


def combine(multi_train: list[dict],
            train_rows: list[dict]) -> list[dict]:
    """run-091 mixture: run-090 multi-train rows + MekongPhon <ipa> rows."""
    combined = [{"src": r["src"], "tgt": r["tgt"]} for r in multi_train]
    combined += [{"src": r["src"], "tgt": r["tgt"]} for r in train_rows]
    return combined


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--upstream", type=Path, required=True,
                    help="MekongPhon checkout at the pinned commit")
    ap.add_argument("--multi-train", type=Path, required=True)
    ap.add_argument("--multi-test", type=Path, required=True)
    ap.add_argument("--latn-test", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    # --- verify upstream snapshot ---
    for rel, (want_sha, want_rows) in UPSTREAM_FILES.items():
        path = args.upstream / rel
        got = sha256_file(path)
        if got != want_sha:
            raise SystemExit(f"upstream sha256 mismatch {rel}: {got}")
        n = len(read_csv_pairs(path))
        if n != want_rows:
            raise SystemExit(f"upstream rows mismatch {rel}: {n} != {want_rows}")

    # --- verify pinned eval splits ---
    for path, want_sha, want_rows in (
        (args.multi_test, MULTI_TEST_SHA, EXPECTED_MULTI_TEST_ROWS),
        (args.latn_test, LATN_TEST_SHA, EXPECTED_LATN_TEST_ROWS),
        (args.multi_train, MULTI_TRAIN_SHA, EXPECTED_MULTI_TRAIN_ROWS),
    ):
        got = sha256_file(path)
        if got != want_sha:
            raise SystemExit(f"split sha256 mismatch {path.name}: {got}")
        rows = load_jsonl(path)
        if len(rows) != want_rows:
            raise SystemExit(
                f"split rows mismatch {path.name}: {len(rows)} != {want_rows}")

    lexicon = read_csv_pairs(
        args.upstream / "data/lexicons/khmer_lexicon.csv")
    upstream_eval = read_csv_pairs(
        args.upstream / "data/splits/khmer_eval.csv")

    our_eval = {strip_prefix(r["src"]) for r in load_jsonl(args.multi_test)}
    our_eval |= {strip_prefix(r["src"]) for r in load_jsonl(args.latn_test)}
    upstream_eval_orth = {orth for orth, _ in upstream_eval}

    out = args.out
    out.mkdir(parents=True, exist_ok=True)

    all_rows, train_rows, test_rows, excluded_rows = decontaminate(
        lexicon, our_eval, upstream_eval_orth)
    multi_train = load_jsonl(args.multi_train)
    combined = combine(multi_train, train_rows)

    paths = {
        "mekongphon-ipa-all.jsonl": all_rows,
        "mekongphon-ipa-train.jsonl": train_rows,
        "mekongphon-ipa-test.jsonl": test_rows,
        "mekongphon-ipa-excluded.jsonl": excluded_rows,
        "khm-multi-mekong-train.jsonl": combined,
    }
    files = {}
    for name, rows in paths.items():
        write_jsonl(out / name, rows)
        files[name] = {
            "rows": len(rows),
            "sha256": sha256_file(out / name),
            "bytes": (out / name).stat().st_size,
        }

    manifest = {
        "corpus": "khm-mekongphon",
        "built_utc": datetime.now(timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"),
        "upstream": {
            "repo": UPSTREAM_REPO,
            "commit": UPSTREAM_COMMIT,
            "url": f"https://github.com/{UPSTREAM_REPO}",
            "snapshot": UPSTREAM_SNAPSHOT,
            "files": {
                rel: {"sha256": sha, "rows": rows}
                for rel, (sha, rows) in UPSTREAM_FILES.items()
            },
            "license": "UNVERIFIED — no LICENSE file (GitHub API license "
                       "null; README no licence section); LREC 2026 paper "
                       "2026.lrec-1.129 CC BY 4.0 covers the paper only; "
                       "HF model card byumatrixlab/khmer-ipa declares "
                       "apache-2.0 for the weights",
            "license_review": {
                "status": "owner-approved",
                "date": "2027-01-01",
                "note": "owner approval on #579: proceed with MekongPhon "
                        "ingest + B7 retrain, accepting the licence/terms "
                        "risk (audit 2026-12-31)",
            },
        },
        "what_is_public": {
            "seed_lexicon_rows": 8040,
            "sentence_corpus_available": False,
            "sentence_corpus_note": "paper 1,314,779 Khmer sentences are "
                                    "reproducible from OPUS mono + the seed "
                                    "lexicon via pipeline/convert_khmer.py; "
                                    "the pipeline imports an unpublished "
                                    "`clean.KhmerCleaner` module and no "
                                    "sentence split is committed upstream",
        },
        "decontamination": {
            "rule": "exact word match against the pinned eval sources",
            "multi_test": {"sha256": MULTI_TEST_SHA,
                           "rows": EXPECTED_MULTI_TEST_ROWS},
            "latn_test": {"sha256": LATN_TEST_SHA,
                          "rows": EXPECTED_LATN_TEST_ROWS},
            "upstream_eval_rows": len(upstream_eval_orth),
            "excluded_rows": len(excluded_rows),
            "train_rows": len(train_rows),
        },
        "mixture": {
            "base": {"file": "run-090-khm-multi/khm-multi-train.jsonl",
                     "sha256": MULTI_TRAIN_SHA,
                     "rows": EXPECTED_MULTI_TRAIN_ROWS},
            "added": {"file": "mekongphon-ipa-train.jsonl",
                      "rows": len(train_rows)},
            "combined_rows": len(combined),
        },
        "files": files,
    }
    (out / "MANIFEST.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")
    summary = {
        "lexicon_rows": len(all_rows),
        "train_rows": len(train_rows),
        "test_rows": len(test_rows),
        "excluded_rows": len(excluded_rows),
        "combined_rows": len(combined),
        "files": files,
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
