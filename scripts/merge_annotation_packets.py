#!/usr/bin/env python3
"""Validate completed annotation packets and merge them into the gold-slice JSONL.

Usage:
    python3 scripts/merge_annotation_packets.py \
        --manifest packets/ota/assignment-manifest.json \
        --packets-dir packets/ota \
        --out /tmp/ota-gold.jsonl \
        [--report /tmp/ota-merge-report.json] \
        [--adjudication-out /tmp/ota-adjudication-queue.csv] \
        [--adjudications /tmp/ota-adjudication-queue.csv]

The merge enforces the committed annotation law: required columns, row-id
coverage, no duplicates, metadata vocabularies, ``strip_harakat(tgt) == src``,
non-blank targets (unless ``reject=true``) and valid JSON-serialisable rows
matching the schema accepted by ``scripts/validate_ota_eval_slice.py`` /
``scripts/validate_pashto_eval_slice.py``.

Double-annotated (QC) rows where the two annotators disagree are written to
an adjudication queue CSV and the final slice is NOT written (exit 2) until
the queue is completed and passed back with ``--adjudications``.

Logs and reports carry ids, counts, hashes and file names only -- no corpus
text.

Exit status 0 = merged slice written, 1 = validation/usage error,
2 = adjudication required.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import annotation_packets as kit


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Validate completed annotation packets and emit the gold-slice JSONL."
    )
    parser.add_argument(
        "--manifest", required=True, help="assignment-manifest.json from the generator"
    )
    parser.add_argument(
        "--packets-dir",
        default=None,
        help="directory holding the completed packet CSVs (default: manifest directory)",
    )
    parser.add_argument("--out", required=True, help="output gold-slice JSONL path")
    parser.add_argument(
        "--adjudications",
        default=None,
        help="completed adjudication queue CSV (resolves disagreements and writes the slice)",
    )
    parser.add_argument(
        "--adjudication-out",
        default=None,
        help="adjudication queue CSV path when disagreements remain (default: beside --out)",
    )
    parser.add_argument("--report", default=None, help="optional merge report JSON path")
    parser.add_argument(
        "--seed-file",
        default=None,
        help="override the seed path recorded in the manifest (sha256 is still verified)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        outcome = kit.merge_packets(
            Path(args.manifest),
            Path(args.out),
            packets_dir=Path(args.packets_dir) if args.packets_dir else None,
            adjudications_path=Path(args.adjudications) if args.adjudications else None,
            adjudication_out_path=Path(args.adjudication_out) if args.adjudication_out else None,
            report_path=Path(args.report) if args.report else None,
            seed_file=Path(args.seed_file) if args.seed_file else None,
        )
    except kit.KitError as exc:
        for error in exc.errors:
            print(f"ERROR {error}", file=sys.stderr)
        return 1

    report = outcome.report
    qc = report["qc"]
    adjudication = report["adjudication"]
    rejected = report["rejected"]
    slice_info = report["slice"]
    assert isinstance(qc, dict) and isinstance(adjudication, dict)
    assert isinstance(rejected, dict)
    agreement = qc["agreement_rate"]
    print(
        f"corpus={report['corpus']} status={report['status']} "
        f"packets={len(report['packets'])} qc_rows={qc['rows']} "
        f"qc_agree={qc['agree']} qc_both_rejected={qc['both_rejected']} "
        f"qc_disagree={qc['disagree']} "
        f"agreement_rate={'n/a' if agreement is None else agreement} "
        f"adjudicated={adjudication['resolved']} pending={adjudication['pending']} "
        f"rejected={rejected['total']}"
    )
    if outcome.exit_code == 2:
        print(
            f"adjudication needed: {adjudication['pending']} row(s); "
            f"fill {outcome.queue_path} and rerun with --adjudications {outcome.queue_path}"
        )
        return 2
    if isinstance(slice_info, dict):
        split = " ".join(f"{field}={values}" for field, values in slice_info["split"].items())
        print(
            f"slice rows={slice_info['rows']} {split} "
            f"harakat_marks={slice_info['harakat_marks']} letters={slice_info['letters']} "
            f"density={slice_info['density']} out={args.out}"
        )
    return outcome.exit_code


if __name__ == "__main__":
    sys.exit(main())
