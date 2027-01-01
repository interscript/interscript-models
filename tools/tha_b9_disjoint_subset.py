"""WO70 B9: thai-g2p-v4 training-disjoint subset row for tha-phonemic-1.0 (issue #624).

The shipped `tha-phonemic-1.0` (`run-080-thai-lex-v6a`) trained on the
v5 Thai lexicon corpus `run-080-thai-lexicon-v5/tha-phonemic-v5-train.jsonl`
(92,669 rows, sha256 0083788a...), not the v1 split (28,644 rows,
sha256 68a79971...) the original WO70 B9 audit (PR #609) measured
against. Against the actual training corpus 2,519/8,076 test rows
(31.19%) and 3,115/10,055 validation rows (30.98%) are seen words
(portfolio overlap audit, issue #612).

This script selects the training-disjoint rows — words absent from the
v5 training lexicon under the portfolio audit's row-key normalization
(`src/harness/thai_g2p_v4.py::normalize_word`) — and rescores the
existing pinned full-set prediction files under the unchanged protocol
(exact match, character CER, phoneme-token PER; no inference runs here).
Both full-set prediction files are read from the bucket, sha256-verified
and aligned against the pinned parquet splits before rescoring; the
full-set rescore must reproduce the pinned WO70 B9 scores as an
alignment check. It also emits the v5-corpus overlap audit
(`overlap-audit-v5.json`) and the subset manifest.

The disjoint-subset predictions carry CC0 dataset text: write them to
the private bucket, never into git.

Usage (HF Job, bucket mounted at /ckpt):
  python3 tools/tha_b9_disjoint_subset.py \\
      --preds-dir /ckpt/wo70-b9-thai-g2p-v4 \\
      --out-dir /ckpt/wo70-b9-thai-g2p-v4/disjoint-subset \\
      --work-dir /tmp/tha-b9-disjoint-work
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import platform
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
for extra in (REPO / "src", Path(__file__).resolve().parent):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import tha_b9_overlap_audit as audit  # noqa: E402

import harness.thai_g2p_v4 as thai  # noqa: E402

MODEL_ID = "tha-phonemic-1.0"
MODEL_ZIP_SHA256 = "cbee359e3d7ac4be05800044463ea4d3bdcb4bdd8dcb5a6545aaeca1e2aa6993"
V5_TRAIN_REL = Path("run-080-thai-lexicon-v5/tha-phonemic-v5-train.jsonl")
V5_TRAIN_SHA256 = audit.V5_TRAIN_SHA256
V5_TRAIN_ROWS = audit.V5_TRAIN_ROWS

# Pinned full-set predictions (WO70 B9, PR #609; sha256 in RESULTS + verdict.json).
SPLITS = {
    "test": {
        "predictions_file": "tha-phonemic-1.0.test.preds.jsonl",
        "predictions_sha256": "276008794f8363355da8f746f4b0e0bc77cf162ffc87c58c1980d5f49f2735ac",
        "full_set_scores": {
            "n_rows": 8076,
            "exact_match": 3459,
            "exact_match_pct": 42.8306,
            "char_edits": 39892,
            "gold_chars": 157800,
            "char_cer_corpus_pct": 25.2801,
            "char_cer_row_mean_pct": 18.1619,
            "token_edits": 29358,
            "gold_tokens": 111245,
            "pred_tokens": 89397,
            "token_per_corpus_pct": 26.3904,
            "token_per_row_mean_pct": 18.8742,
        },
    },
    "validation": {
        "predictions_file": "tha-phonemic-1.0.validation.preds.jsonl",
        "predictions_sha256": "9c212f3a34661948b36c747caafb6aae208f44a2898bd65bdcfdd9966bf13451",
        "full_set_scores": {
            "n_rows": 10055,
            "exact_match": 3979,
            "exact_match_pct": 39.5724,
            "char_edits": 49178,
            "gold_chars": 195311,
            "char_cer_corpus_pct": 25.1793,
            "char_cer_row_mean_pct": 18.885,
            "token_edits": 36355,
            "gold_tokens": 139119,
            "pred_tokens": 113427,
            "token_per_corpus_pct": 26.1323,
            "token_per_row_mean_pct": 19.4897,
        },
    },
}

# Portfolio overlap audit (issue #612): overlap rows vs the shipped v5 corpus.
EXPECTED_SPLITS = {
    "test": {"rows": 8076, "overlap": 2519, "disjoint": 5557},
    "validation": {"rows": 10055, "overlap": 3115, "disjoint": 6940},
}

DEFINITION = (
    "thai-g2p-v4 rows whose NFC/whitespace-normalized word does not occur in the "
    "shipped tha-phonemic-1.0 training corpus "
    "(run-080-thai-lexicon-v5/tha-phonemic-v5-train.jsonl, 92,669 rows, "
    "sha256 0083788af3a7a934996cf365ed0da6cb0141fb2c41613523f5a756553d3430d8); "
    "exact-row overlap semantics of the portfolio audit (issue #612)"
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def partition_indices(
    rows: list[thai.ThaiG2PRow], vocabulary: set[str]
) -> tuple[list[int], list[int]]:
    """Split row indices into (lexicon-disjoint, lexicon-overlap)."""
    disjoint: list[int] = []
    overlap: list[int] = []
    for idx, row in enumerate(rows):
        (overlap if thai.normalize_word(row.word) in vocabulary else disjoint).append(idx)
    return disjoint, overlap


def read_predictions(
    path: Path, rows: list[thai.ThaiG2PRow], expected_sha256: str
) -> tuple[list[str], list[str]]:
    """Read a full-set predictions JSONL, verifying sha256 and row alignment.

    Returns (raw JSONL lines, predictions). Errors name indices and field
    names only — never corpus text.
    """
    got = sha256_file(path)
    if got != expected_sha256:
        raise SystemExit(f"{path.name} sha256 mismatch: {got}")
    raw_lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(raw_lines) != len(rows):
        raise SystemExit(f"{path.name} rows {len(raw_lines)} != split {len(rows)}")
    predictions: list[str] = []
    for idx, (line, row) in enumerate(zip(raw_lines, rows, strict=True)):
        rec = json.loads(line)
        if rec.get("i") != idx:
            raise SystemExit(f"{path.name} row {idx}: index field mismatch")
        expected = {
            "word": row.word,
            "gold_ipa": row.ipa,
            "gold_tokens": thai.tokenize_ipa(row.gold),
        }
        for key, value in expected.items():
            if rec.get(key) != value:
                raise SystemExit(f"{path.name} row {idx}: {key} does not match gold")
        predictions.append(rec["prediction"])
    return raw_lines, predictions


def library_versions() -> dict:
    from importlib import metadata

    out: dict[str, str] = {"python": platform.python_version()}
    for pkg in ("pyarrow",):
        with contextlib.suppress(metadata.PackageNotFoundError):
            out[pkg] = metadata.version(pkg)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--preds-dir", type=Path, required=True, help="dir with full-set predictions"
    )
    parser.add_argument("--out-dir", type=Path, required=True, help="disjoint-subset outputs")
    parser.add_argument(
        "--v5-train-jsonl", type=Path, default=None, help="local v5 training lexicon JSONL"
    )
    parser.add_argument("--test-parquet", type=Path, default=None, help="local pinned test parquet")
    parser.add_argument(
        "--validation-parquet", type=Path, default=None, help="local pinned validation parquet"
    )
    parser.add_argument("--work-dir", type=Path, default=Path("/tmp/tha-b9-disjoint-work"))
    args = parser.parse_args()

    t0 = time.time()
    work = args.work_dir
    work.mkdir(parents=True, exist_ok=True)

    train_path = args.v5_train_jsonl or args.preds_dir.parent / V5_TRAIN_REL
    if sha256_file(train_path) != V5_TRAIN_SHA256:
        raise SystemExit("v5 training lexicon sha256 mismatch")
    vocabulary, lex_rows, lex_unloadable = thai.lexicon_word_set(train_path)
    if lex_rows != V5_TRAIN_ROWS or lex_unloadable:
        raise SystemExit(
            f"v5 lexicon loadable rows {lex_rows} / unloadable {lex_unloadable} "
            f"!= {V5_TRAIN_ROWS} / 0"
        )

    split_parquets: dict[str, Path | None] = {
        "test": args.test_parquet,
        "validation": args.validation_parquet,
    }
    parquet_paths: dict[str, Path] = {}
    rows_by_split: dict[str, list[thai.ThaiG2PRow]] = {}
    for name in ("test", "validation"):
        given = split_parquets[name]
        parquet = given or thai.fetch_split(name, work / f"thai-g2p-v4-{name}.parquet")
        if sha256_file(parquet) != thai.split_sha256(name):
            raise SystemExit(f"{name} parquet sha256 mismatch")
        rows = thai.read_split(parquet)
        if len(rows) != thai.split_rows(name):
            raise SystemExit(f"{name} split rows {len(rows)} != {thai.split_rows(name)}")
        parquet_paths[name] = parquet
        rows_by_split[name] = rows

    overlap_audit = audit.audit(train_path, parquet_paths, work)
    audit_test = overlap_audit["overlap"]["test"]["words_in_train"]
    audit_val = overlap_audit["overlap"]["validation"]["words_in_train"]
    if (audit_test, audit_val) != (
        EXPECTED_SPLITS["test"]["overlap"],
        EXPECTED_SPLITS["validation"]["overlap"],
    ):
        raise SystemExit(f"v5 overlap counts drifted: test={audit_test} validation={audit_val}")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    inputs: dict = {
        "model": MODEL_ID,
        "model_zip_sha256": MODEL_ZIP_SHA256,
        "dataset_repo": thai.DATASET_REPO,
        "dataset_revision": thai.DATASET_REVISION,
        "dataset_license": thai.DATASET_LICENSE,
        "train_corpus": {
            "file": str(V5_TRAIN_REL),
            "sha256": V5_TRAIN_SHA256,
            "rows": V5_TRAIN_ROWS,
            "loadable_rows": lex_rows,
            "unloadable_rows": lex_unloadable,
            "unique_word_keys": len(vocabulary),
            "word_key_normalization": "NFC + whitespace-collapsed + trimmed",
        },
        "splits": {
            name: {
                "parquet_sha256": thai.split_sha256(name),
                "split_file": thai.SPLITS[name][0],
                "rows": thai.split_rows(name),
                "predictions_file": SPLITS[name]["predictions_file"],
                "predictions_sha256": SPLITS[name]["predictions_sha256"],
            }
            for name in ("test", "validation")
        },
    }

    counts: dict[str, dict] = {}
    sums: list[str] = []
    disjoint_preds = {}
    for name in ("test", "validation"):
        rows = rows_by_split[name]
        keep, overlap_idx = partition_indices(rows, vocabulary)
        expected = EXPECTED_SPLITS[name]
        if (len(rows), len(overlap_idx), len(keep)) != (
            expected["rows"],
            expected["overlap"],
            expected["disjoint"],
        ):
            raise SystemExit(
                f"{name} partition drifted: rows={len(rows)} overlap={len(overlap_idx)} "
                f"disjoint={len(keep)}"
            )
        if overlap_audit["overlap"][name]["words_in_train"] != len(overlap_idx):
            raise SystemExit(f"{name} audit overlap does not match partition")
        counts[name] = {
            "rows": len(rows),
            "lexicon_overlap_rows": len(overlap_idx),
            "lexicon_overlap_pct": round(len(overlap_idx) / len(rows) * 100, 2),
            "disjoint_rows": len(keep),
            "disjoint_pct": round(len(keep) / len(rows) * 100, 2),
        }
        raw_lines, predictions = read_predictions(
            args.preds_dir / SPLITS[name]["predictions_file"],
            rows,
            SPLITS[name]["predictions_sha256"],
        )
        full_scores = thai.score(predictions, rows)
        for key, value in SPLITS[name]["full_set_scores"].items():
            if full_scores[key] != value:
                raise SystemExit(
                    f"{name} full-set rescore {key}={full_scores[key]} != pinned {value}"
                )
        out_name = f"{MODEL_ID}.{name}.disjoint.preds.jsonl"
        out_path = args.out_dir / out_name
        with out_path.open("w", encoding="utf-8") as fh:
            for i in keep:
                fh.write(raw_lines[i] + "\n")
        out_sha = sha256_file(out_path)
        sums.append(f"{out_sha}  {out_name}\n")
        disjoint_scores = thai.score_subset(predictions, rows, keep)
        overlap_scores = thai.score_subset(predictions, rows, overlap_idx)
        disjoint_preds[name] = {
            "scores": disjoint_scores,
            "overlap_scores": overlap_scores,
            "full_set_scores": full_scores,
            "predictions_file": out_name,
            "predictions_sha256": out_sha,
            "source_predictions_file": SPLITS[name]["predictions_file"],
            "source_predictions_sha256": SPLITS[name]["predictions_sha256"],
        }

    audit_name = "overlap-audit-v5.json"
    audit_path = args.out_dir / audit_name
    audit_path.write_text(
        json.dumps(overlap_audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    audit_sha = sha256_file(audit_path)
    sums.append(f"{audit_sha}  {audit_name}\n")

    manifest = {
        "run": "tha-b9-g2p-v4-disjoint-subset",
        "issue": "interscript/interscript-models#624",
        "definition": DEFINITION,
        "inputs": inputs,
        "counts": counts,
        "note": (
            "Counts and hashes only; the disjoint prediction files carry the CC0 "
            "thai-g2p-v4 text and live in the private bucket. Full-set scores "
            "reproduce WO70 B9 (PR #609) exactly before subset rescoring."
        ),
    }
    manifest_name = "manifest.json"
    manifest_path = args.out_dir / manifest_name
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    manifest_sha = sha256_file(manifest_path)
    sums.append(f"{manifest_sha}  {manifest_name}\n")

    sums_name = "SHA256SUMS.txt"
    sums_path = args.out_dir / sums_name
    sums_path.write_text("".join(sums), encoding="utf-8")

    verdict = {
        "run": "tha-b9-g2p-v4-disjoint-subset",
        "issue": "interscript/interscript-models#624",
        "definition": DEFINITION,
        "inputs": inputs,
        "subset": counts,
        "systems": {MODEL_ID: disjoint_preds},
        "stratified": {
            name: {
                "overlap_rows": counts[name]["lexicon_overlap_rows"],
                "overlap_exact_match_pct": disjoint_preds[name]["overlap_scores"][
                    "exact_match_pct"
                ],
                "disjoint_rows": counts[name]["disjoint_rows"],
                "disjoint_exact_match_pct": disjoint_preds[name]["scores"]["exact_match_pct"],
                "exact_match_gap_overlap_minus_disjoint_pp": round(
                    disjoint_preds[name]["overlap_scores"]["exact_match_pct"]
                    - disjoint_preds[name]["scores"]["exact_match_pct"],
                    4,
                ),
            }
            for name in ("test", "validation")
        },
        "overlap_audit": {"file": audit_name, "sha256": audit_sha},
        "manifest": {"file": manifest_name, "sha256": manifest_sha},
        "library_versions": library_versions(),
        "sha256sums": sums,
        "wall_s": round(time.time() - t0, 1),
    }
    verdict_path = args.out_dir / "verdict.json"
    verdict_path.write_text(
        json.dumps(verdict, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    verdict_sha = sha256_file(verdict_path)
    print(
        "THA_B9_DISJOINT_VERDICT "
        + json.dumps(
            {
                "verdict_sha256": verdict_sha,
                "sha256sums_sha256": sha256_file(sums_path),
                "verdict": verdict,
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
