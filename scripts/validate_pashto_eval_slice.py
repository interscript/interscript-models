#!/usr/bin/env python3
"""Validator for the Pashto vocalization eval slice (WO98 · SOTA-2027 R4).

Usage:
    python3 scripts/validate_pashto_eval_slice.py <slice.jsonl>

The annotation law, enforced at load time:
  * every line is a JSON object with the required string fields
  * `src` is a skeleton — it carries NO harakat
  * `tgt` carries at least one harakat, and `strip_harakat(tgt) == src`
    (marks added only: no letter, spacing or punctuation edits)
  * `dialect` and `register` are from the declared vocabularies
  * no duplicate ids; no duplicate srcs

Prints the slice's dialect / register split and the harakat density.
Exit status 0 = clean, 1 = invalid.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

HARAKAT = set(range(0x064B, 0x0653)) | {0x0670}  # tanwin..sukun + dagger alef
DIALECTS = {"south", "north", "unspecified"}
REGISTERS = {"news", "literary", "religious", "poetry", "other"}
REQUIRED = ("id", "src", "tgt", "dialect", "register", "source")


def strip_harakat(s: str) -> str:
    return "".join(ch for ch in s if ord(ch) not in HARAKAT)


def validate(path: Path) -> int:
    errors: list[str] = []
    ids: set[str] = set()
    srcs: set[str] = set()
    dialects: Counter = Counter()
    registers: Counter = Counter()
    rows = marks = letters = 0
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as e:
            errors.append(f"line {i}: invalid JSON ({e})")
            continue
        rows += 1
        missing = [k for k in REQUIRED if not isinstance(row.get(k), str) or not row[k].strip()]
        if missing:
            errors.append(f"line {i}: missing/empty fields {missing}")
            continue
        rid, src, tgt = row["id"], row["src"], row["tgt"]
        if rid in ids:
            errors.append(f"line {i}: duplicate id {rid!r}")
        ids.add(rid)
        if src in srcs:
            errors.append(f"line {i}: duplicate src {src!r}")
        srcs.add(src)
        if any(ord(c) in HARAKAT for c in src):
            errors.append(f"line {i}: src carries harakat (must be a skeleton)")
        if not any(ord(c) in HARAKAT for c in tgt):
            errors.append(f"line {i}: tgt has no harakat")
        if strip_harakat(tgt) != src:
            errors.append(f"line {i}: strip_harakat(tgt) != src")
        if row["dialect"] not in DIALECTS:
            errors.append(f"line {i}: dialect {row['dialect']!r} not in {sorted(DIALECTS)}")
        if row["register"] not in REGISTERS:
            errors.append(f"line {i}: register {row['register']!r} not in {sorted(REGISTERS)}")
        dialects[row["dialect"]] += 1
        registers[row["register"]] += 1
        marks += sum(1 for c in tgt if ord(c) in HARAKAT)
        letters += sum(1 for c in tgt if ord(c) not in HARAKAT and c.isalpha())

    print(f"rows={rows} errors={len(errors)}")
    print(f"dialect={dict(dialects)} register={dict(registers)}")
    print(f"harakat_marks={marks} letters={letters} density={marks / max(1, letters):.4f}")
    for e in errors[:50]:
        print("ERROR", e)
    return 1 if errors else 0


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    return validate(Path(sys.argv[1]))


if __name__ == "__main__":
    sys.exit(main())
