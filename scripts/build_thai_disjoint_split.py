#!/usr/bin/env python3
"""Disjoint Thai evaluation split builder (WO82, issue #610).

Evaluation-integrity split: the clean v1 Thai eval split is not disjoint
from the v5 training lexicon (783 / 3,210 rows = 24.39% exact lexicon
hits; WO82 lexicon-first audit). This script keeps only the clean-split
rows whose stripped ``word`` is absent from the v5 training lexicon word
set (2,427 rows) and writes two protocol-aligned inputs:

  tha-phonemic-test.jsonl               raw words (baseline protocol input;
                                        byte-identical source lines)
  test-syllable/tha-phonemic-test.jsonl syllable-marked words, using the
                                        pre-registered WO20u transform
                                        (pythainlp==5.3.5
                                        syllable_tokenize(word,
                                        engine="dict"), "|".join(syllables),
                                        marker U+007C; input ``word`` only,
                                        every other field byte-identical) —
                                        the syllable-boundary arm input

Every retained marked row is verified byte-identical to the corresponding
row of the pre-registered marked clean split
(run-wo20u-thai-syllable-4ep/test-syllable/tha-phonemic-test.jsonl, sha256
fd08ada8...) at its source index.

Sources are sha256-verified and expected counts asserted before any output
is written. Prints counts and sha256 only — never corpus text.

Usage (HF Job, bucket mounted at /ckpt):
  python /ckpt/run-080-thai-evaldisjoint/build_thai_disjoint_split.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_ROOT = Path("/ckpt")
SPLIT_DIRNAME = "run-080-thai-evaldisjoint"
CLEAN_REL = "run-080-thai-evalclean/tha-phonemic-test.jsonl"
LEXICON_REL = "run-080-thai-lexicon-v5/tha-phonemic-v5-train.jsonl"
MARKED_REF_REL = "run-wo20u-thai-syllable-4ep/test-syllable/tha-phonemic-test.jsonl"

RAW_REL = "tha-phonemic-test.jsonl"
MARKED_REL = "test-syllable/tha-phonemic-test.jsonl"

CLEAN_SHA = "dfd748b7ee8940b73368999b7eaedc9b80859fea4ce8444c4952788927cd4f98"
LEXICON_SHA = "0083788af3a7a934996cf365ed0da6cb0141fb2c41613523f5a756553d3430d8"
MARKED_REF_SHA = "fd08ada89435d686bec4cdfff0d16a517bdf3142781afe26c22c4b3d8014c3cc"

EXPECTED = {
    "clean_sha256": CLEAN_SHA,
    "lexicon_sha256": LEXICON_SHA,
    "marked_ref_sha256": MARKED_REF_SHA,
    "clean_rows": 3210,
    "clean_loadable_rows": 3210,
    "clean_unique_words": 3210,
    "lexicon_rows": 92669,
    "lexicon_entries": 92669,
    "hit_rows": 783,
    "disjoint_rows": 2427,
}

MARKER = "|"
ENGINE = "dict"
PINNED_PYTHAINLP = "5.3.5"
MAX_INPUT_BYTES = 256
TONE_LO = 0x02E5
TONE_HI = 0x02E9

TRANSFORM_TEXT = (
    'word -> "|".join(syllables); boundaries between syllables only; '
    "no leading/trailing marker; single-syllable words unchanged"
)
SEGMENTER_TEXT = "pythainlp.tokenize.syllable_tokenize(word, engine='dict')"
FILTER_TEXT = (
    "keep clean v1 rows whose stripped `word` is absent from the v5 training "
    "lexicon word set (lexicon rows with non-empty stripped word and phonemic; "
    "first-target setdefault semantics); exclude lexicon-hit rows"
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def lexicon_word_set(path: Path) -> tuple[set[str], int, int]:
    """Return (word set, loadable rows, unloadable rows) of a lexicon JSONL.

    Loadable = non-empty stripped ``word`` and ``phonemic``; the word set
    mirrors ``build_lexicon`` in ``eval_thai_lexicon_first.py`` (unique
    stripped words, first target kept).
    """
    words: set[str] = set()
    rows = unloadable = 0
    with path.open(encoding="utf-8") as fin:
        for line in fin:
            if not line.strip():
                continue
            row = json.loads(line)
            word = (row.get("word") or "").strip()
            phonemic = (row.get("phonemic") or "").strip()
            if not (word and phonemic):
                unloadable += 1
                continue
            rows += 1
            words.add(word)
    return words, rows, unloadable


def mark_word(word: str, segment) -> tuple[str, int]:
    """Return (marked_word, boundary_count); asserts the transform is lossless."""
    if MARKER in word:
        raise SystemExit(f"marker {MARKER!r} already present in a source word")
    syls = segment(word)
    if not syls:
        raise SystemExit("segmenter returned no syllables for a non-empty word")
    if "".join(syls) != word:
        raise SystemExit("segmenter round-trip mismatch on a source word")
    return MARKER.join(syls), len(syls) - 1


def is_pure_tone(token: str) -> bool:
    return bool(token) and all(TONE_LO <= ord(c) <= TONE_HI for c in token)


def _nonblank_lines(path: Path) -> list[str]:
    return [line for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def _check(expected: dict, key: str, actual) -> None:
    if key in expected and expected[key] != actual:
        raise SystemExit(f"{key}: actual {actual!r} != expected {expected[key]!r} "
                         "— aborting")


def build_disjoint(clean_path: Path, lexicon_path: Path, marked_ref_path: Path,
                   dst_dir: Path, segment, *, expected: dict | None = None,
                   pythainlp_version: str | None = None,
                   script_path: Path | None = None) -> dict:
    """Build the disjoint raw + syllable-marked splits and return the manifest."""
    expected = expected or {}
    clean_sha = sha256_file(clean_path)
    lexicon_sha = sha256_file(lexicon_path)
    marked_ref_sha = sha256_file(marked_ref_path)
    _check(expected, "clean_sha256", clean_sha)
    _check(expected, "lexicon_sha256", lexicon_sha)
    _check(expected, "marked_ref_sha256", marked_ref_sha)

    lex_words, lex_rows, lex_unloadable = lexicon_word_set(lexicon_path)
    _check(expected, "lexicon_rows", lex_rows)
    _check(expected, "lexicon_entries", len(lex_words))

    clean_lines = _nonblank_lines(clean_path)
    ref_lines = _nonblank_lines(marked_ref_path)
    if len(ref_lines) != len(clean_lines):
        raise SystemExit(f"marked reference rows {len(ref_lines)} != clean rows "
                         f"{len(clean_lines)}")

    raw_out: list[str] = []
    marked_out: list[str] = []
    unique_words: set[str] = set()
    loadable = unloadable = hit = 0
    ref_mismatches = 0
    rows_with_boundary = total_boundaries = max_boundaries = 0
    total_syllables = gold_dot_plus1 = gold_tones = gold_tokens = 0
    max_marked_bytes = over_max_bytes = words_with_ws = 0
    matched = more = fewer = 0
    syl_hist: Counter = Counter()
    marked_bytes = 0

    for idx, line in enumerate(clean_lines):
        row = json.loads(line)
        word = (row.get("word") or "").strip()
        phonemic = (row.get("phonemic") or "").strip()
        if not (word and phonemic):
            unloadable += 1
            continue
        loadable += 1
        unique_words.add(word)
        if word in lex_words:
            hit += 1
            continue

        raw_out.append(line)
        marked, nb = mark_word(word, segment)
        out = dict(row)
        out["word"] = marked
        marked_line = json.dumps(out, ensure_ascii=False)
        marked_out.append(marked_line)
        if marked_line != ref_lines[idx]:
            ref_mismatches += 1

        if nb:
            rows_with_boundary += 1
        total_boundaries += nb
        max_boundaries = max(max_boundaries, nb)
        nbytes = len(marked.encode("utf-8"))
        marked_bytes += nbytes
        max_marked_bytes = max(max_marked_bytes, nbytes)
        if nbytes > MAX_INPUT_BYTES:
            over_max_bytes += 1
        if any(c.isspace() for c in word):
            words_with_ws += 1
        nsyl = nb + 1
        total_syllables += nsyl
        syl_hist[min(nsyl, 10)] += 1

        toks = phonemic.split()
        gold_tokens += len(toks)
        gold_tones += sum(1 for t in toks if is_pure_tone(t))
        gold_syl = sum(1 for t in toks if t == ".") + 1
        gold_dot_plus1 += gold_syl
        if nsyl == gold_syl:
            matched += 1
        elif nsyl > gold_syl:
            more += 1
        else:
            fewer += 1

    disjoint_rows = len(raw_out)
    _check(expected, "clean_rows", len(clean_lines))
    _check(expected, "clean_loadable_rows", loadable)
    _check(expected, "clean_unique_words", len(unique_words))
    _check(expected, "hit_rows", hit)
    _check(expected, "disjoint_rows", disjoint_rows)
    if ref_mismatches:
        raise SystemExit(f"marked rows differ from pre-registered reference: "
                         f"{ref_mismatches} mismatch(es) — aborting")

    raw_text = "\n".join(raw_out) + "\n"
    marked_text = "\n".join(marked_out) + "\n"
    raw_sha = sha256_bytes(raw_text.encode("utf-8"))
    marked_sha = sha256_bytes(marked_text.encode("utf-8"))
    marked_file_bytes = len(marked_text.encode("utf-8"))

    raw_path = dst_dir / RAW_REL
    marked_path = dst_dir / MARKED_REL
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    marked_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_text(raw_text, encoding="utf-8")
    marked_path.write_text(marked_text, encoding="utf-8")

    manifest = {
        "split_id": "tha-phonemic-eval-disjoint-v1",
        "issue": "interscript/interscript-models#610",
        "purpose": ("Evaluation-integrity split: clean v1 Thai eval rows not "
                    "present in the v5 training lexicon (WO82 lexicon-first "
                    "overlap audit)."),
        "filter": FILTER_TEXT,
        "corpus_text_logged": False,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "sources": {
            "clean_split": {
                "file": CLEAN_REL,
                "sha256": clean_sha,
                "bytes": clean_path.stat().st_size,
                "rows": len(clean_lines),
            },
            "lexicon": {
                "file": LEXICON_REL,
                "sha256": lexicon_sha,
                "bytes": lexicon_path.stat().st_size,
                "rows": lex_rows,
                "entries": len(lex_words),
                "unloadable_rows": lex_unloadable,
            },
            "marked_reference": {
                "file": MARKED_REF_REL,
                "sha256": marked_ref_sha,
                "bytes": marked_ref_path.stat().st_size,
                "rows": len(ref_lines),
            },
        },
        "counts": {
            "clean_rows": len(clean_lines),
            "clean_loadable_rows": loadable,
            "clean_unloadable_rows": unloadable,
            "clean_unique_words": len(unique_words),
            "lexicon_entries": len(lex_words),
            "lexicon_hit_rows": hit,
            "lexicon_hit_rate": round(hit / max(loadable, 1), 4),
            "disjoint_rows": disjoint_rows,
            "disjoint_gold_tokens": gold_tokens,
            "disjoint_gold_pure_tone_tokens": gold_tones,
        },
        "splits": {
            "raw": {
                "file": RAW_REL,
                "rows": disjoint_rows,
                "bytes": len(raw_text.encode("utf-8")),
                "sha256": raw_sha,
                "source": CLEAN_REL,
                "source_sha256": clean_sha,
                "input_transform": "none (stripped source word, source line bytes preserved)",
                "target_unchanged": True,
            },
            "marked": {
                "file": MARKED_REL,
                "rows": disjoint_rows,
                "raw_rows": disjoint_rows,
                "bytes": marked_file_bytes,
                "marked_word_bytes_total": marked_bytes,
                "sha256": marked_sha,
                "source": CLEAN_REL,
                "source_sha256": clean_sha,
                "input_transform": TRANSFORM_TEXT,
                "segmenter": SEGMENTER_TEXT,
                "engine": ENGINE,
                "marker": MARKER,
                "marker_codepoint": "U+007C",
                "pythainlp_version": pythainlp_version,
                "fields_changed": ["word"],
                "target_unchanged": True,
                "max_input_bytes_trainer": MAX_INPUT_BYTES,
                "round_trip_exact_rows": disjoint_rows,
                "rows_with_boundary": rows_with_boundary,
                "total_boundaries": total_boundaries,
                "total_syllables": total_syllables,
                "max_boundaries": max_boundaries,
                "max_marked_input_bytes": max_marked_bytes,
                "over_256_input_bytes_rows": over_max_bytes,
                "words_with_internal_whitespace": words_with_ws,
                "syllable_count_histogram": {str(k): v for k, v in sorted(syl_hist.items())},
                "gold_dot_plus1_total": gold_dot_plus1,
                "gold_pure_tone_total": gold_tones,
                "gold_token_total": gold_tokens,
                "syllable_count_vs_gold_dot_plus1": {
                    "equal": matched,
                    "generated_more": more,
                    "generated_fewer": fewer,
                },
            },
        },
        "cross_check": {
            "reference": MARKED_REF_REL,
            "reference_sha256": marked_ref_sha,
            "checked_rows": disjoint_rows,
            "byte_identical_rows": disjoint_rows - ref_mismatches,
            "mismatches": ref_mismatches,
        },
        "provenance": {
            "generator": "scripts/build_thai_disjoint_split.py",
            "generator_sha256": (sha256_file(script_path)
                                 if script_path is not None else None),
            "pythainlp_version": pythainlp_version,
            "segmenter": SEGMENTER_TEXT,
            "engine": ENGINE,
            "marker": MARKER,
        },
    }
    (dst_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (dst_dir / "SHA256SUMS.txt").write_text(
        f"{raw_sha}  {RAW_REL}\n{marked_sha}  {MARKED_REL}\n", encoding="utf-8")
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--dst", default=None)
    args = ap.parse_args()
    root = Path(args.root)
    dst = Path(args.dst) if args.dst else root / SPLIT_DIRNAME

    import pythainlp
    from pythainlp.tokenize import syllable_tokenize

    version = getattr(pythainlp, "__version__", None)
    if version != PINNED_PYTHAINLP:
        raise SystemExit(f"pythainlp version {version!r} != pinned "
                         f"{PINNED_PYTHAINLP} — aborting")

    def segment(word: str) -> list[str]:
        return syllable_tokenize(word, engine=ENGINE)

    manifest = build_disjoint(
        root / CLEAN_REL, root / LEXICON_REL, root / MARKED_REF_REL, dst, segment,
        expected=EXPECTED, pythainlp_version=version,
        script_path=Path(__file__).resolve(),
    )
    counts = manifest["counts"]
    splits = manifest["splits"]
    print(json.dumps({
        "split_id": manifest["split_id"],
        "clean_rows": counts["clean_rows"],
        "lexicon_entries": counts["lexicon_entries"],
        "lexicon_hit_rows": counts["lexicon_hit_rows"],
        "disjoint_rows": counts["disjoint_rows"],
        "disjoint_gold_tokens": counts["disjoint_gold_tokens"],
        "disjoint_gold_pure_tone_tokens": counts["disjoint_gold_pure_tone_tokens"],
        "raw_sha256": splits["raw"]["sha256"],
        "marked_sha256": splits["marked"]["sha256"],
        "marked_rows_with_boundary": splits["marked"]["rows_with_boundary"],
        "marked_total_boundaries": splits["marked"]["total_boundaries"],
        "cross_check_mismatches": manifest["cross_check"]["mismatches"],
        "pythainlp_version": version,
    }, sort_keys=True), flush=True)
    try:
        from huggingface_hub import HfApi
        HfApi(token=True)  # mounted-bucket writeback flushes on shutdown
    except ImportError:
        pass  # data-prep image carries pythainlp only; mount flushes on exit


if __name__ == "__main__":
    main()
