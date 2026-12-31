#!/usr/bin/env python3
"""Computed-tone rule check for Thai (WO82).

Scores the standard Thai tone rules (`scripts/thai_tone_rules.py`)
against the tones carried by the gold Thai phonemic lexicon (clean v1
split, 3,210 rows). For every syllable of an aligned row:

  * consonant class and tone mark come from the ORTHOGRAPHIC syllable
    (pythainlp 5.3.5 pronunciation spelling first, syllable-dictionary
    tokenizer fallback when the pronunciations' syllable count does
    not match the gold phonemic syllable count);
  * syllable type (live / dead) and vowel length come from the GOLD
    PHONEMIC syllable body (tone tokens stripped);
  * computed tone = compute_tone(class, mark, live, vowel_length);
  * gold tone = the syllable's Chao tone token when it is one of the
    five canonical tones (mid, low, falling, high, rising).

Alignment is positional (j-th orthographic syllable <-> j-th gold
phonemic syllable) and is verified per syllable by onset
compatibility: the onset phoneme(s) expected from the orthographic
initial consonant must equal the phonemic syllable's onset tokens.
Syllables that fail verification are counted as `onset_mismatch` and
excluded; rows whose syllable counts differ are counted as
`unaligned_rows` and excluded. Rows with a dot-run (empty syllable) or
an adjacent repeated syllable body (the thai-g2p model's repeat-loop
defect) are counted as defect rows and excluded from the primary
metric.

Input: JSONL with `word` and `phonemic` fields, streamed from stdin
(`--input -`, the default) or `--input PATH`; the input is hashed as
it streams. The verdict is counts only — no corpus text is printed or
written.

Metric (C2): `thai_computed_tone_rule_agreement_v1`;
convention and anchor are embedded in the verdict (`convention`,
`anchor`).

Usage (local stream, no local corpus copy):
  hf buckets cp hf://buckets/Interscript/isx-training/\\
    run-080-thai-evalclean/tha-phonemic-test.jsonl - | \\
    python scripts/eval_thai_tone_rule.py --out verdict.json \\
        --expect-sha256 dfd748b7ee8940b73368999b7eaedc9b80859fea4ce8444c4952788927cd4f98
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import thai_tone_rules as ttr  # noqa: E402

METRIC_NAME = "thai_computed_tone_rule_agreement_v1"
PYTHAINLP_PIN = "5.3.5"
PRONUNCIATE_CORPUS = "thai_w2p_npz 0.2"
ANCHOR = (
    "interscript/interscript-models docs/RESULTS.md"
    "#wo82-thai-computed-tone-rule-check--standard-tone-rules-vs-lexicon-tones-"
    "on-the-clean-v1-split-2026-12-31"
)
CONVENTION = (
    "Standard Thai tone rules (consonant class mid/high/low x tone mark "
    "none/mai ek/mai tho/mai tri/mai chattawa x syllable type live/dead "
    "short/dead long -> mid/low/falling/high/rising; scripts/thai_tone_rules.py) "
    "computed against the gold lexicon's tones on the clean v1 split. Gold "
    "syllables are dot-separated segments of the whitespace-tokenised phonemic "
    "string; a PURE TONE token is all codepoints in U+02E5..U+02E9; a segment's "
    "tone group is its pure-tone tokens and its body is every other token. "
    "Gold tone is scored only when the segment carries exactly one tone token "
    "equal to one of the five canonical Chao contours (mid U+02E7, low U+02E8 "
    "U+02E9, falling U+02E5 U+02E9, high U+02E6 U+02E5, rising U+02E9 U+02E9 "
    "U+02E6). Consonant class is the class of the first Thai consonant in the "
    "orthographic syllable (leading ห = high, leading อ = mid); the tone mark "
    "is the syllable's ่/้/๊/๋ (at most one). Syllable type and vowel length are "
    "read from the gold phonemic body: live = sonorant coda (n ŋ m j w) or open "
    "long vowel (long vowels carry U+02D0; a diphthong with the non-syllabic "
    "glide a̯ U+0061 U+032F counts long); dead = stop coda (t̚ k̚ p̚), glottal "
    "coda ʔ, or open short vowel. Orthographic syllables come from pythainlp "
    "5.3.5: the pronunciation spelling (pronunciate, w2p model thai_w2p_npz 0.2) "
    "split on '-', used when its syllable count equals the gold count; otherwise "
    "the syllable-dictionary tokenizer (syllable_tokenize engine='dict') when "
    "its count equals the gold count; otherwise the row is unaligned. Rows with "
    "an empty dot-separated syllable or an adjacent repeated syllable body "
    "(thai-g2p repeat-loop defect) are defect rows and excluded. Alignment is "
    "positional and onset-verified: the onset phoneme string expected from the "
    "orthographic initial (first consonant; leading ห/อ + low sonorant -> the "
    "sonorant's onset; phinthu or second ร/ล/ว -> consonant cluster) must equal "
    "the gold phonemic syllable's onset tokens (ʔ accepts ʔ or empty); "
    "mismatched syllables are excluded. metric = agree / scored_syllables over "
    "onset-verified aligned syllables with a single canonical gold tone; cells "
    "are (consonant_class, tone_mark, syllable_type). A secondary dict-only "
    "alignment is reported for sensitivity."
)


def _row_defect(gold_syllables: list[tuple[list[str], list[str], str | None]]) -> str | None:
    for _, _, anomaly in gold_syllables:
        if anomaly == "empty":
            return "empty_syllable"
    for _, _, anomaly in gold_syllables:
        if anomaly == "leading_tone":
            return "leading_tone"
    segments = [
        (tuple(body), tuple(tones))
        for body, tones, _ in gold_syllables
        if body
    ]
    if any(segments[i] == segments[i - 1] for i in range(1, len(segments))):
        return "duplicate_syllable"
    return None


def _cell_key(shape: ttr.OrthographicShape, phon: ttr.PhonemicShape) -> str:
    if phon.live:
        kind = "live"
    elif phon.vowel_length == "long":
        kind = "dead_long"
    else:
        kind = "dead_short"
    return f"{shape.consonant_class}|{shape.tone_mark or 'none'}|{kind}"


def _new_bucket() -> dict:
    return {
        "rows": 0,
        "defect_rows": 0,
        "eligible_rows": 0,
        "aligned_rows": 0,
        "unaligned_rows": 0,
        "aligned_by": Counter(),
        "aligned_syllables": 0,
        "onset_verified_syllables": 0,
        "excluded": Counter(),
        "gold_untone_syllables": 0,
        "gold_multi_tone_syllables": 0,
        "gold_noncanonical_tone_syllables": 0,
        "scored_syllables": 0,
        "agree": 0,
        "disagree": 0,
        "cells": Counter(),
        "cell_agree": Counter(),
        "error_cells": Counter(),
    }


def _score_pair(
    bucket: dict,
    gold_syllables: list[tuple[list[str], list[str], str | None]],
    ortho_syllables: list[str],
    source: str,
) -> None:
    """Score one aligned row into a bucket."""
    bucket["aligned_rows"] += 1
    bucket["aligned_by"][source] += 1
    for (body, tones, anomaly), ortho in zip(
        gold_syllables, ortho_syllables, strict=True
    ):
        bucket["aligned_syllables"] += 1
        if anomaly is not None:
            bucket["excluded"][anomaly] += 1
            continue
        phon, phon_err = ttr.analyze_phonemic_body(body)
        if phon_err is not None or phon is None:
            bucket["excluded"][phon_err or "phonemic_error"] += 1
            continue
        shape, ortho_err = ttr.analyze_orthographic_syllable(ortho)
        if ortho_err is not None or shape is None:
            bucket["excluded"][ortho_err or "orthographic_error"] += 1
            continue
        if not ttr.onset_compatible(shape.expected_onset, phon.onset):
            bucket["excluded"]["onset_mismatch"] += 1
            continue
        bucket["onset_verified_syllables"] += 1
        if not tones:
            bucket["gold_untone_syllables"] += 1
            continue
        if len(tones) != 1:
            bucket["gold_multi_tone_syllables"] += 1
            continue
        gold_tone = ttr.CHAO_TONE.get(tones[0])
        if gold_tone is None:
            bucket["gold_noncanonical_tone_syllables"] += 1
            continue
        computed = ttr.compute_tone(
            shape.consonant_class, shape.tone_mark, phon.live, phon.vowel_length
        )
        cell = _cell_key(shape, phon)
        bucket["cells"][cell] += 1
        bucket["scored_syllables"] += 1
        if computed == gold_tone:
            bucket["agree"] += 1
            bucket["cell_agree"][cell] += 1
        else:
            bucket["disagree"] += 1
            bucket["error_cells"][f"{cell}->computed:{computed},gold:{gold_tone}"] += 1


def _render_bucket(bucket: dict) -> dict:
    scored = bucket["scored_syllables"]
    cells = {}
    for cell, n in sorted(bucket["cells"].items()):
        ok = bucket["cell_agree"][cell]
        cells[cell] = {"n": n, "agree": ok, "rate": round(ok / n, 4) if n else 0.0}
    errors = [
        {"cell": k, "n": v}
        for k, v in sorted(bucket["error_cells"].items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    return {
        "rows": bucket["rows"],
        "defect_rows": bucket["defect_rows"],
        "eligible_rows": bucket["eligible_rows"],
        "aligned_rows": bucket["aligned_rows"],
        "unaligned_rows": bucket["unaligned_rows"],
        "aligned_by": dict(sorted(bucket["aligned_by"].items())),
        "aligned_syllables": bucket["aligned_syllables"],
        "onset_verified_syllables": bucket["onset_verified_syllables"],
        "excluded": dict(sorted(bucket["excluded"].items())),
        "gold_untone_syllables": bucket["gold_untone_syllables"],
        "gold_multi_tone_syllables": bucket["gold_multi_tone_syllables"],
        "gold_noncanonical_tone_syllables": bucket["gold_noncanonical_tone_syllables"],
        "scored_syllables": scored,
        "agree": bucket["agree"],
        "disagree": bucket["disagree"],
        "agreement": round(bucket["agree"] / scored, 4) if scored else 0.0,
        "cells": cells,
        "top_error_cells": errors[:30],
        "n_error_cell_types": len(errors),
    }


def score_rows(
    rows: Iterable[dict],
    pron_syllabify: Callable[[str], list[str]],
    dict_syllabify: Callable[[str], list[str]] | None = None,
    meta: dict | None = None,
) -> dict:
    """Score an iterable of `{"word", "phonemic"}` rows.

    pron_syllabify / dict_syllabify turn a Thai word into orthographic
    syllables; the primary alignment prefers pron_syllabify when its
    count matches the gold phonemic syllable count, else dict_syllabify.
    """
    primary = _new_bucket()
    dict_only = _new_bucket() if dict_syllabify is not None else None
    defects: Counter = Counter()
    gold = Counter()
    gold_tones: Counter = Counter()
    for row in rows:
        word = str(row.get("word", "")).strip()
        phonemic = str(row.get("phonemic", "")).strip()
        if not word or not phonemic:
            gold["blank_rows"] += 1
            continue
        gold["rows"] += 1
        gold_syllables = ttr.parse_phonemic_syllables(phonemic)
        gold["syllables"] += len(gold_syllables)
        for body, tones, _ in gold_syllables:
            if body:
                gold["syllables_with_body"] += 1
            else:
                gold["empty_syllables"] += 1
            if not tones:
                gold["untone_syllables"] += 1
            for token in tones:
                gold_tones[token] += 1
        primary["rows"] += 1
        if dict_only is not None:
            dict_only["rows"] += 1
        defect = _row_defect(gold_syllables)
        if defect is not None:
            defects[defect] += 1
            primary["defect_rows"] += 1
            if dict_only is not None:
                dict_only["defect_rows"] += 1
            continue
        primary["eligible_rows"] += 1
        if dict_only is not None:
            dict_only["eligible_rows"] += 1
        gold_count = len(gold_syllables)
        pron_seg: list[str] = []
        try:
            pron_seg = [s for s in pron_syllabify(word) if s]
        except Exception:
            pron_seg = []
        dict_seg: list[str] = []
        if dict_syllabify is not None:
            try:
                dict_seg = list(dict_syllabify(word))
            except Exception:
                dict_seg = []
        if len(pron_seg) == gold_count and pron_seg:
            _score_pair(primary, gold_syllables, pron_seg, "pronunciate")
        elif dict_syllabify is not None and len(dict_seg) == gold_count and dict_seg:
            _score_pair(primary, gold_syllables, dict_seg, "syllable_dict")
        else:
            primary["unaligned_rows"] += 1
        if dict_only is not None:
            if len(dict_seg) == gold_count and dict_seg:
                _score_pair(dict_only, gold_syllables, dict_seg, "syllable_dict")
            else:
                dict_only["unaligned_rows"] += 1

    gold_tone_counts = {
        "canonical": sum(v for k, v in gold_tones.items() if k in ttr.CHAO_TONE),
        "noncanonical": sum(v for k, v in gold_tones.items() if k not in ttr.CHAO_TONE),
        "distinct_token_types": len(gold_tones),
        "by_token": {
            " ".join(f"{ord(c):04X}" for c in k): v
            for k, v in sorted(gold_tones.items(), key=lambda kv: (-kv[1], kv[0]))
        },
    }
    out: dict = {
        "metric": METRIC_NAME,
        "anchor": ANCHOR,
        "convention": CONVENTION,
        "gold_totals": {
            "rows": gold["rows"],
            "syllables": gold["syllables"],
            "syllables_with_body": gold["syllables_with_body"],
            "empty_syllables": gold["empty_syllables"],
            "untone_syllables": gold["untone_syllables"],
            "defect_rows": dict(sorted(defects.items())),
            "tone_tokens": gold_tone_counts,
        },
        "primary": _render_bucket(primary),
    }
    if dict_only is not None:
        out["dict_only"] = _render_bucket(dict_only)
    if meta:
        out = {**meta, **out}
    return out


def iter_rows(stream, hasher=None) -> Iterator[dict]:
    """Yield JSON rows from a binary stream, hashing raw bytes as they pass."""
    for raw in stream:
        if hasher is not None:
            hasher.update(raw)
        text = raw.decode("utf-8").strip()
        if text:
            yield json.loads(text)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--input", default="-", help="JSONL path or '-' for stdin")
    ap.add_argument("--out", help="verdict JSON output path (default stdout)")
    ap.add_argument("--expect-sha256", help="fail unless the input sha256 matches")
    ap.add_argument("--label", default="clean v1 split (3,210 rows)",
                    help="input label recorded in the verdict")
    args = ap.parse_args()

    try:
        import pythainlp
        from pythainlp.tokenize import syllable_tokenize
        from pythainlp.transliterate import pronunciate
    except ImportError as exc:  # pragma: no cover - env guard
        raise SystemExit(
            "pythainlp is required for this evaluator "
            f"(pin pythainlp=={PYTHAINLP_PIN}); install it in the eval env"
        ) from exc

    def pron_syllabify(word: str) -> list[str]:
        return [part for part in pronunciate(word).split("-") if part]

    def dict_syllabify(word: str) -> list[str]:
        return list(syllable_tokenize(word, engine="dict"))

    hasher = hashlib.sha256()
    meta = {
        "input": {"label": args.label, "path": args.input},
        "environment": {
            "python": platform.python_version(),
            "pythainlp": getattr(pythainlp, "__version__", "unknown"),
            "pythainlp_pin": PYTHAINLP_PIN,
            "pronunciate_corpus": PRONUNCIATE_CORPUS,
            "syllable_dict": "pythainlp bundled syllables_th.txt (engine='dict')",
            "script_sha256": hashlib.sha256(
                Path(__file__).resolve().read_bytes()).hexdigest(),
        },
    }
    if args.input == "-":
        verdict = score_rows(iter_rows(sys.stdin.buffer, hasher),
                             pron_syllabify, dict_syllabify, meta=meta)
    else:
        with open(args.input, "rb") as fh:
            verdict = score_rows(iter_rows(fh, hasher),
                                 pron_syllabify, dict_syllabify, meta=meta)
    digest = hasher.hexdigest()
    verdict["input"]["sha256"] = digest
    if args.expect_sha256 and digest != args.expect_sha256:
        raise SystemExit(
            f"input sha256 {digest} != expected {args.expect_sha256}")
    text = json.dumps(verdict, indent=2, sort_keys=True)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    summary = {
        "metric": verdict["metric"],
        "input_sha256": digest,
        "eligible_rows": verdict["primary"]["eligible_rows"],
        "aligned_rows": verdict["primary"]["aligned_rows"],
        "onset_verified_syllables": verdict["primary"]["onset_verified_syllables"],
        "scored_syllables": verdict["primary"]["scored_syllables"],
        "agree": verdict["primary"]["agree"],
        "agreement": verdict["primary"]["agreement"],
    }
    print(json.dumps(summary), file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
