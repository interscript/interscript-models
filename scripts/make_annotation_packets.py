#!/usr/bin/env python3
"""Generate annotation packets for an eval-slice seed pool (WO96 / WO98).

Usage:
    python3 scripts/make_annotation_packets.py --corpus ota --out packets/ota \
        --annotators A1 A2 [--seed 0] [--qc-fraction 0.1]

Writes into ``--out`` (a fresh or empty directory):
  * one CSV packet per annotator (blank ``tgt``, metadata columns, aids, QC flags);
  * ``README.md`` -- annotator instructions including the committed guidelines;
  * ``adjudication-plan.md`` -- the QC double-annotation / adjudication plan;
  * ``assignment-manifest.json`` -- counts, row ids and sha256s (no corpus text);
  * ``.gitignore`` -- ignores the generated directory (packet data is never committed).

Nothing is gold here: the packets hold skeleton candidates only.  The gold
slice exists only after human annotation under the owner's license call and
annotator budget.  Output never goes into the repository tree by default;
pick a gitignored/out-of-tree directory.

Exit status 0 = written, 1 = validation/usage error.
"""

from __future__ import annotations

import argparse
import sys
from fractions import Fraction
from pathlib import Path

import annotation_packets as kit


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate per-annotator annotation packets for an eval-slice seed pool."
    )
    parser.add_argument("--corpus", required=True, choices=sorted(kit.CORPORA))
    parser.add_argument(
        "--out", required=True, help="fresh/empty output directory for the packet package"
    )
    parser.add_argument("--annotators", nargs="+", required=True, help="annotator ids (e.g. A1 A2)")
    parser.add_argument(
        "--seed", type=int, default=0, help="deterministic assignment/QC sampling seed"
    )
    parser.add_argument(
        "--qc-fraction",
        default="0.1",
        help="fraction of rows double-annotated, stratified (default 0.1; 0 disables QC)",
    )
    parser.add_argument(
        "--seed-file", default=None, help="override the committed seed-candidates JSONL"
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="overwrite generated files in a non-empty --out directory",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        qc_fraction = Fraction(str(args.qc_fraction))
    except (ValueError, ZeroDivisionError):
        print(
            f"ERROR --qc-fraction must be a number between 0 and 1 (got {args.qc_fraction!r})",
            file=sys.stderr,
        )
        return 1
    try:
        manifest = kit.generate_packets(
            args.corpus,
            Path(args.out),
            args.annotators,
            random_seed=args.seed,
            qc_fraction=qc_fraction,
            seed_file=Path(args.seed_file) if args.seed_file else None,
            force=args.force,
        )
    except kit.KitError as exc:
        for error in exc.errors:
            print(f"ERROR {error}", file=sys.stderr)
        return 1
    assignment = manifest["assignment"]
    assert isinstance(assignment, dict)
    print(
        f"wrote corpus={manifest['corpus']} out={args.out} "
        f"annotators={len(manifest['annotators'])} packets={len(manifest['packets'])} "
        f"rows={assignment['total_rows']} qc_rows={assignment['qc_rows']} "
        f"seed={assignment['random_seed']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
