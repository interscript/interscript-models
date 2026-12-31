#!/usr/bin/env python3
"""Tone/IPA data-supply audit for the staged Thai phonemic lexicons (WO82).

Streams a word -> phonemic JSONL file and reports COUNTS ONLY: how
much tone information the staged lexicon carries, in what token forms,
on which syllable types, and how much of it sits in rows with the
thai-g2p repeat-loop defect (adjacent repeated syllable body+tones) or a
dot-run (empty syllable). No corpus text is printed or written; the
input is hashed as it streams.

Input: JSONL with `word` and `phonemic` fields (optional `source`),
from stdin (`--input -`, the default) or `--input PATH`.

Usage (no local corpus copy):
  hf buckets cp hf://buckets/Interscript/isx-training/\\
    run-080-thai-lexicon-v5/tha-phonemic-v5-train.jsonl - | \\
    python scripts/audit_thai_tone_supply.py --label v5-train --out audit-v5-train.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import thai_tone_rules as ttr  # noqa: E402

ORTHOGRAPHIC_TONE_MARKS = {
    "\u0e48": "mai_ek",
    "\u0e49": "mai_tho",
    "\u0e4a": "mai_tri",
    "\u0e4b": "mai_chattawa",
}
INVENTORY_NAME = "thai_tone_supply_audit_v1"


def _tone_key(token: str) -> str:
    return " ".join(f"{ord(c):04X}" for c in token)


def _syllable_type(body: list[str]) -> str:
    shape, err = ttr.analyze_phonemic_body(body)
    if err is not None or shape is None:
        return f"unparsed:{err}"
    if shape.live:
        return "live"
    return "dead_long" if shape.vowel_length == "long" else "dead_short"


def audit_rows(rows: Iterable[dict]) -> dict:
    """Aggregate tone supply counts over `{"word", "phonemic"}` rows."""
    rows_total = 0
    blank_rows = 0
    words: set[str] = set()
    sources: Counter = Counter()
    tone_tokens: Counter = Counter()
    canonical_tones: Counter = Counter()
    tone_by_type: Counter = Counter()
    syllables_by_type: Counter = Counter()
    marks: Counter = Counter()
    rows_with_mark = 0
    rows_mark_no_tone = 0
    rows_tone_no_mark = 0
    rows_with_tone = 0
    rows_without_tone = 0
    syllables_total = 0
    syllables_with_body = 0
    empty_syllables = 0
    toned_syllables = 0
    untone_syllables = 0
    multi_tone_syllables = 0
    max_tone_run = 0
    leading_tone_segments = 0
    defect_dup_rows = 0
    defect_dup_syllables = 0
    defect_dup_tones = 0
    defect_empty_rows = 0
    defect_empty_syllables = 0
    defect_empty_tones = 0
    nondefect_rows = 0
    nondefect_syllables = 0
    nondefect_toned_syllables = 0
    nondefect_tone_tokens = 0
    by_source: dict[str, Counter] = {}
    for row in rows:
        word = str(row.get("word", "")).strip()
        phonemic = str(row.get("phonemic", "")).strip()
        if not word or not phonemic:
            blank_rows += 1
            continue
        rows_total += 1
        words.add(word)
        src = row.get("source")
        src_key = str(src) if src is not None else None
        if src_key is not None:
            sources[src_key] += 1
        sylls = ttr.parse_phonemic_syllables(phonemic)
        n_tones = sum(len(tones) for _, tones, _ in sylls)
        has_empty = any(anomaly == "empty" for _, _, anomaly in sylls)
        segments = [
            (tuple(body), tuple(tones))
            for body, tones, _ in sylls
            if body
        ]
        has_dup = any(
            segments[i] == segments[i - 1] for i in range(1, len(segments))
        )
        leading = sum(1 for _, _, a in sylls if a == "leading_tone")
        leading_tone_segments += leading
        syllables_total += len(sylls)
        if n_tones:
            rows_with_tone += 1
        else:
            rows_without_tone += 1
        word_marks = [name for ch, name in ORTHOGRAPHIC_TONE_MARKS.items()
                      if ch in word]
        if word_marks:
            rows_with_mark += 1
            for name in word_marks:
                marks[name] += 1
            if not n_tones:
                rows_mark_no_tone += 1
        elif n_tones:
            rows_tone_no_mark += 1
        for body, tones, _anomaly in sylls:
            if body:
                syllables_with_body += 1
            else:
                empty_syllables += 1
            stype = _syllable_type(body)
            syllables_by_type[stype] += 1
            if not body:
                tone_by_type["empty|untone"] += 1
            elif not tones:
                untone_syllables += 1
                tone_by_type[f"{stype}|untone"] += 1
            elif len(tones) == 1:
                toned_syllables += 1
                token = tones[0]
                tone_tokens[token] += 1
                name = ttr.CHAO_TONE.get(token)
                if name is None:
                    canonical_tones["noncanonical"] += 1
                    tone_by_type[f"{stype}|noncanonical"] += 1
                else:
                    canonical_tones[name] += 1
                    tone_by_type[f"{stype}|{name}"] += 1
                max_tone_run = max(max_tone_run, 1)
            else:
                multi_tone_syllables += 1
                for token in tones:
                    tone_tokens[token] += 1
                    name = ttr.CHAO_TONE.get(token)
                    canonical_tones[name or "noncanonical"] += 1
        ps = by_source.setdefault(src_key, Counter()) if src_key is not None else None
        if ps is not None:
            ps["rows"] += 1
            ps["syllables"] += len(sylls)
            ps["tone_tokens"] += n_tones
        if has_empty:
            defect_empty_rows += 1
            defect_empty_syllables += len(sylls)
            defect_empty_tones += n_tones
            if ps is not None:
                ps["empty_syllable_rows"] += 1
            continue
        if has_dup:
            defect_dup_rows += 1
            defect_dup_syllables += len(sylls)
            defect_dup_tones += n_tones
            if ps is not None:
                ps["repeated_syllable_rows"] += 1
            continue
        nondefect_rows += 1
        nondefect_syllables += len(sylls)
        nondefect_tone_tokens += n_tones
        nondefect_toned_syllables += sum(1 for _, tones, _ in sylls if tones)
        if ps is not None:
            ps["non_defect_rows"] += 1

    tone_tokens_total = sum(tone_tokens.values())
    return {
        "inventory": INVENTORY_NAME,
        "rows": rows_total,
        "blank_rows": blank_rows,
        "distinct_words": len(words),
        "sources": dict(sorted(sources.items())),
        "by_source": {
            k: dict(sorted(v.items())) for k, v in sorted(by_source.items())
        },
        "rows_with_tone": rows_with_tone,
        "rows_without_tone": rows_without_tone,
        "share_rows_toned": round(rows_with_tone / rows_total, 6) if rows_total else 0.0,
        "syllables": syllables_total,
        "syllables_with_body": syllables_with_body,
        "empty_syllables": empty_syllables,
        "toned_syllables": toned_syllables,
        "untone_syllables": untone_syllables,
        "multi_tone_syllables": multi_tone_syllables,
        "share_syllables_toned": (
            round(toned_syllables / syllables_total, 6) if syllables_total else 0.0
        ),
        "tone_tokens_total": tone_tokens_total,
        "tone_token_types": len(tone_tokens),
        "canonical_tone_tokens": {
            name: canonical_tones[name] for name in ttr.TONE_NAMES
        },
        "canonical_share_of_tone_tokens": (
            round((tone_tokens_total - canonical_tones["noncanonical"])
                  / tone_tokens_total, 6)
            if tone_tokens_total else 0.0
        ),
        "noncanonical_tone_tokens": canonical_tones["noncanonical"],
        "tone_tokens_by_type": {
            " ".join(f"{ord(c):04X}" for c in k): v
            for k, v in sorted(tone_tokens.items(), key=lambda kv: (-kv[1], kv[0]))
        },
        "syllables_by_type": dict(sorted(syllables_by_type.items())),
        "syllable_type_by_tone": dict(sorted(tone_by_type.items())),
        "leading_tone_segments": leading_tone_segments,
        "orthographic_tone_marks": dict(sorted(marks.items())),
        "rows_with_orthographic_tone_mark": rows_with_mark,
        "rows_tone_mark_but_no_phonemic_tone": rows_mark_no_tone,
        "rows_phonemic_tone_but_no_tone_mark": rows_tone_no_mark,
        "defect": {
            "repeated_syllable_rows": defect_dup_rows,
            "repeated_syllable_row_syllables": defect_dup_syllables,
            "repeated_syllable_row_tones": defect_dup_tones,
            "empty_syllable_rows": defect_empty_rows,
            "empty_syllable_row_syllables": defect_empty_syllables,
            "empty_syllable_row_tones": defect_empty_tones,
        },
        "non_defect": {
            "rows": nondefect_rows,
            "syllables": nondefect_syllables,
            "toned_syllables": nondefect_toned_syllables,
            "tone_tokens": nondefect_tone_tokens,
            "share_syllables_toned": (
                round(nondefect_toned_syllables / nondefect_syllables, 6)
                if nondefect_syllables else 0.0
            ),
        },
        "share_tone_tokens_in_defect_rows": (
            round((defect_dup_tones + defect_empty_tones) / tone_tokens_total, 6)
            if tone_tokens_total else 0.0
        ),
    }


def iter_rows(stream, hasher=None):
    for raw in stream:
        if hasher is not None:
            hasher.update(raw)
        text = raw.decode("utf-8").strip()
        if text:
            yield json.loads(text)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--input", default="-", help="JSONL path or '-' for stdin")
    ap.add_argument("--out", help="audit JSON output path (default stdout)")
    ap.add_argument("--expect-sha256", help="fail unless the input sha256 matches")
    ap.add_argument("--label", default="tha-phonemic lexicon")
    args = ap.parse_args()

    hasher = hashlib.sha256()
    if args.input == "-":
        result = audit_rows(iter_rows(sys.stdin.buffer, hasher))
    else:
        with open(args.input, "rb") as fh:
            result = audit_rows(iter_rows(fh, hasher))
    digest = hasher.hexdigest()
    if args.expect_sha256 and digest != args.expect_sha256:
        raise SystemExit(
            f"input sha256 {digest} != expected {args.expect_sha256}")
    result["input"] = {
        "label": args.label,
        "path": args.input,
        "sha256": digest,
    }
    result["script_sha256"] = hashlib.sha256(
        Path(__file__).resolve().read_bytes()).hexdigest()
    text = json.dumps(result, indent=2, sort_keys=True)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)


if __name__ == "__main__":
    main()
