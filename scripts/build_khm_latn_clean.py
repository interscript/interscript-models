#!/usr/bin/env python3
"""WO68 B7 follow-up (issue #650) — cleaned khm-latn corpus builder.

Builds the cleaned Khmer -> Latin romanization corpus from the pinned
secryst lineage pair files (`data_kh.csv` / `data_rom.csv`, 17,911
line-aligned pairs each) plus a clean re-registration of the khm-latn
eval split. Follow-up to the #579 latn-target alignment audit
(`tools/audit_khm_latn_corruption.py`), which showed the upstream
romanization column is machine-generated Google Translate output
(provenance: the secryst README cites the viblo.asia articles — the
Khmer word list from the word-segmentation article, romanizations from
the seq2seq article's Google Translate scrape). The column mixes:

  * phrase expansions / context bleed (multi-token targets, e.g. a
    function word whose target is a phrase romanization);
  * target copies (one romanization string shared by many words);
  * language-detection/format glitches (uppercase, punctuation,
    non-Latin script leakage);
  * pronunciation contradictions against the MekongPhon seed lexicon
    (the same difflib heuristic as the #579 audit, threshold 0.45).

No deterministic repair of a target is defensible (the column is
machine output with no human gold: a phrase expansion's single-word
target is not recoverable without inventing a label), so the builder
FILTERS with documented deterministic rules and never rewrites a target.
Normalisation is whitespace-only (strip + internal-whitespace collapse)
plus NFC and U+200B removal on the source.

Filter rules (first match wins; classes are mutually exclusive):
  1. empty_target        target empty after normalisation
  2. multi_token_target  target contains internal whitespace
  3. non_khmer_source    source contains a character outside U+1780..U+17FF
  4. non_latin_target    target does not match ^[a-z]+$
  5. duplicate_target    normalised target shared by >= 2 rows corpus-wide
  6. ipa_contradicted    source in the MekongPhon IPA reference and
                         difflib ratio(target, strip_ipa(ipa)) < 0.45
  7. clean               everything else

The clean rows are assigned to train / val / test by the existing
run-081 recovery split membership (`khmer-translit/run-081-recovery/
{split}.jsonl`; sorted pairs, seed-42 shuffle, 5/5/90) and emitted in
the split's row order — the clean splits are the clean subsets of the
khm-latn lineage split, so `test` is the re-registered clean `<latn>`
eval split and train/val/test stay disjoint by construction.

Outputs ({"src","tgt"} JSONL in the lineage split files):
  khm-latn-clean-train.jsonl   7,998 rows
  khm-latn-clean-val.jsonl       435 rows
  khm-latn-clean-test.jsonl      440 rows  (clean <latn> eval split)
  khm-latn-clean-multitest-latn.jsonl
                               421 rows — clean subset of the existing
                               997-row run-090 dev split's `<latn>` arm
                               (863 rows); diagnostic only, NOT an eval
                               split for the retrained models (375 of
                               its 421 words are in clean-train via the
                               run-081 partition). Rows carry the 0-based
                               khm-multi-test.jsonl index as "i".
  MANIFEST.json                counts-only manifest (sha256, counts,
                               rules; no corpus text)
  SHA256SUMS.txt

Prints counts and sha256 only — never corpus text.

Usage (HF Job; bucket mounted rw at /ckpt):
  python /ckpt/run-092-khm-latn-clean/build_khm_latn_clean.py \\
      --ckpt /ckpt --out /ckpt/run-092-khm-latn-clean
"""

from __future__ import annotations

import argparse
import collections
import difflib
import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

# --- pinned inputs (sha256 + rows) -----------------------------------------
KH_PATH = "khmer-translit/data_kh.csv"
KH_SHA256 = "48f9924ac50c941c1fd52a7e5a9152e4478ba6d9679e1732333ed9f76b598a81"
KH_ROWS = 17911
ROM_PATH = "khmer-translit/data_rom.csv"
ROM_SHA256 = "7dff342f4ed214c05d147e71baa10482d80f4ff6d182ee15a2abbdbafb6bc71b"
ROM_ROWS = 17911
LEX_PATH = "khmer-mekongphon/mekongphon-ipa-all.jsonl"
LEX_SHA256 = "0ff22a7314d4a9e85704cbd0e67845fc7d04c661ce4e404304bb5dd9da46a446"
LEX_ROWS = 8040
SPLIT_PATHS = {
    "train": "khmer-translit/run-081-recovery/train.jsonl",
    "val": "khmer-translit/run-081-recovery/val.jsonl",
    "test": "khmer-translit/run-081-recovery/test.jsonl",
}
SPLIT_SHA256 = {
    "train": "204004d6e53e147780843032e80b05fd3624f56f4c586f1e695539e64a578463",
    "val": "929f992a3895129dedbb30fceff41b3d8496b41a5f88164ca58af89f452326ab",
    "test": "8173d8c65645a69ad98c2dd5b20e741b2063b70837df6e9a36e81a2dd435f286",
}
SPLIT_ROWS = {"train": 16120, "val": 895, "test": 895}
MULTI_TEST_PATH = "run-090-khm-multi/khm-multi-test.jsonl"
MULTI_TEST_SHA256 = \
    "65fd851f2d17fa2807fdbc50c49d91a15b7b39d9edfc39ab617b5fc14bf98944"
MULTI_TEST_ROWS = 997

# --- cleaning parameters (mirrors tools/audit_khm_latn_corruption.py) -------
SIM_THRESHOLD = 0.45
_IPA_FOLD = {
    "ɨ": "i", "ə": "a", "ɔ": "o", "ɑ": "a", "ɛ": "e", "ʊ": "u",
    "ɯ": "u", "ŋ": "ng", "ɲ": "ny", "ʔ": "", "ʰ": "h", "ː": "",
    "ˈ": "", "ˌ": "",
}
_LATIN_RE = re.compile(r"^[a-z]+$")
FILTER_CLASSES = (
    "empty_target",
    "multi_token_target",
    "non_khmer_source",
    "non_latin_target",
    "duplicate_target",
    "ipa_contradicted",
    "clean",
)

# expected counts for the pinned inputs (asserted when not skipped)
EXPECTED_CLASSES = {
    "clean": 8873,
    "duplicate_target": 4590,
    "multi_token_target": 4090,
    "ipa_contradicted": 313,
    "non_latin_target": 40,
    "non_khmer_source": 4,
    "empty_target": 1,
}
EXPECTED_SPLITS = {
    "train": {"rows": 7998, "ref_chars": 63444, "lex_covered": 3543},
    "val": {"rows": 435, "ref_chars": 3491, "lex_covered": 200},
    "test": {"rows": 440, "ref_chars": 3533, "lex_covered": 186},
}
EXPECTED_MULTITEST_LATN = {
    "rows": 421,
    "ref_chars": 3394,
    "classes": {
        "clean": 421,
        "duplicate_target": 219,
        "multi_token_target": 204,
        "ipa_contradicted": 19,
    },
}
EXPECTED_LEX_OVERLAP_CLEAN = 3929

OUT_FILES = {
    "train": "khm-latn-clean-train.jsonl",
    "val": "khm-latn-clean-val.jsonl",
    "test": "khm-latn-clean-test.jsonl",
    "multitest_latn": "khm-latn-clean-multitest-latn.jsonl",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def norm_source(s: str) -> str:
    """NFC, drop U+200B, strip outer whitespace."""
    return unicodedata.normalize("NFC", s.replace("\u200b", "").strip())


def norm_target(s: str) -> str:
    """Strip outer whitespace, collapse internal whitespace runs."""
    return " ".join(s.strip().split())


def strip_ipa(s: str) -> str:
    """Audit-tool IPA fold (identical to audit_khm_latn_corruption)."""
    return "".join(_IPA_FOLD.get(c, c) for c in s
                   if not unicodedata.combining(c)).lower().replace(" ", "")


def sim(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b).ratio()


def read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in
            path.read_text(encoding="utf-8").splitlines() if line.strip()]


def read_lexicon(path: Path) -> dict[str, str]:
    """MekongPhon seed lexicon: orth -> IPA (tone-free)."""
    lex: dict[str, str] = {}
    for row in read_jsonl(path):
        orth = row["src"].split(" ", 1)[1]
        lex[norm_source(orth)] = row["tgt"]
    return lex


def is_khmer_only(s: str) -> bool:
    return bool(s) and all("\u1780" <= c <= "\u17ff" for c in s)


def classify(src: str, tgt: str, target_counts: collections.Counter,
             lex: dict[str, str]) -> str:
    """First-match filter class for a normalised (src, tgt) pair."""
    if not tgt:
        return "empty_target"
    if " " in tgt:
        return "multi_token_target"
    if not is_khmer_only(src):
        return "non_khmer_source"
    if not _LATIN_RE.match(tgt):
        return "non_latin_target"
    if target_counts.get(tgt, 0) > 1:
        return "duplicate_target"
    if src in lex and sim(tgt.replace(" ", ""), strip_ipa(lex[src])) < SIM_THRESHOLD:
        return "ipa_contradicted"
    return "clean"


def target_counts_of(raw_pairs: list[tuple[str, str]]) -> collections.Counter:
    """Normalised target counts over all rows with a non-empty target."""
    return collections.Counter(
        t for t in (norm_target(x) for _, x in raw_pairs) if t)


def classify_rows(raw_pairs: list[tuple[str, str]],
                  lex: dict[str, str]) -> tuple[list[str], list[tuple[str, str]]]:
    """Classify every raw row.

    Returns (row_classes, clean_pairs) — one class per raw row (the
    corpus keeps duplicate normalised pairs as separate rows) and the
    normalised (src, tgt) clean pairs in raw row order.
    """
    pairs = [(norm_source(s), norm_target(t)) for s, t in raw_pairs]
    target_counts = target_counts_of(raw_pairs)
    classes: list[str] = []
    clean: list[tuple[str, str]] = []
    for s, t in pairs:
        cls = classify(s, t, target_counts, lex)
        classes.append(cls)
        if cls == "clean":
            clean.append((s, t))
    return classes, clean


def clean_split_rows(split_rows: list[dict],
                     target_counts: collections.Counter,
                     lex: dict[str, str]) -> list[dict]:
    """Keep the clean rows of a lineage split in the split's row order."""
    out = []
    for row in split_rows:
        src = norm_source(row["src"])
        tgt = norm_target(row["tgt"])
        if classify(src, tgt, target_counts, lex) == "clean":
            out.append({"src": src, "tgt": tgt})
    return out


def clean_multitest_latn(multi_rows: list[dict],
                         target_counts: collections.Counter,
                         lex: dict[str, str]
                         ) -> tuple[list[dict], dict[str, int]]:
    """Clean subset of the run-090 multi-test `<latn>` arm.

    Returns (rows, class_counts) where rows are {"i","src","tgt"} with
    the 0-based khm-multi-test.jsonl index `i`.
    """
    out: list[dict] = []
    classes: collections.Counter = collections.Counter()
    for idx, row in enumerate(multi_rows):
        src = row["src"]
        if not src.startswith("<latn> "):
            continue
        word = norm_source(src.split(" ", 1)[1])
        tgt = norm_target(row["tgt"])
        cls = classify(word, tgt, target_counts, lex)
        classes[cls] += 1
        if cls == "clean":
            out.append({"i": idx, "src": word, "tgt": tgt})
    return out, {c: classes.get(c, 0) for c in FILTER_CLASSES if classes.get(c)}


def jsonl_payload(rows: list[dict]) -> bytes:
    return "".join(json.dumps(r, ensure_ascii=False) + "\n"
                   for r in rows).encode("utf-8")


def rows_stats(rows: list[dict], lex: dict[str, str]) -> dict:
    return {
        "rows": len(rows),
        "ref_chars": sum(max(len(r["tgt"]), 1) for r in rows),
        "lex_covered": sum(1 for r in rows if r["src"] in lex),
    }


def build(raw_pairs: list[tuple[str, str]], lex: dict[str, str],
          split_rows: dict[str, list[dict]],
          multi_test_rows: list[dict] | None = None) -> tuple[dict, dict]:
    """Pure build: classify, filter, split, hash (no file I/O).

    Returns (result, outputs) where outputs maps output-file basename to
    its JSONL bytes.
    """
    row_classes, clean_pairs = classify_rows(raw_pairs, lex)
    target_counts = target_counts_of(raw_pairs)
    classes = collections.Counter(row_classes)
    class_counts = {c: classes.get(c, 0) for c in FILTER_CLASSES}
    clean_set = set(clean_pairs)

    splits: dict[str, list[dict]] = {}
    for name in ("train", "val", "test"):
        splits[name] = clean_split_rows(split_rows[name], target_counts, lex)
    union = [(r["src"], r["tgt"]) for name in ("train", "val", "test")
             for r in splits[name]]
    if len(union) != len(set(union)):
        raise SystemExit("clean splits share rows")
    if set(union) != clean_set:
        raise SystemExit(
            f"clean split union {len(set(union))} != clean corpus {len(clean_set)}")
    if len({r["src"] for r in (r for rows in splits.values() for r in rows)}) \
            != len(union):
        raise SystemExit("clean corpus has duplicate sources")
    if len({r["tgt"] for rows in splits.values() for r in rows}) != len(union):
        raise SystemExit("clean corpus has duplicate targets")

    outputs: dict[str, bytes] = {}
    result: dict = {
        "raw_rows": len(raw_pairs),
        "classes": class_counts,
        "clean_rows": len(clean_pairs),
        "clean_ref_chars": sum(max(len(t), 1) for _, t in clean_pairs),
        "lex_overlap_clean": sum(1 for s, _ in clean_pairs if s in lex),
        "splits": {},
        "files": {},
    }
    for name in ("train", "val", "test"):
        payload = jsonl_payload(splits[name])
        sha = hashlib.sha256(payload).hexdigest()
        result["splits"][name] = {
            **rows_stats(splits[name], lex),
            "bytes": len(payload),
            "sha256": sha,
            "source": SPLIT_PATHS[name],
        }
        outputs[OUT_FILES[name]] = payload
        result["files"][OUT_FILES[name]] = {
            "rows": len(splits[name]), "bytes": len(payload), "sha256": sha,
        }
    if multi_test_rows is not None:
        mt_rows, mt_classes = clean_multitest_latn(
            multi_test_rows, target_counts, lex)
        payload = jsonl_payload(mt_rows)
        sha = hashlib.sha256(payload).hexdigest()
        result["diagnostic_multitest_latn"] = {
            **rows_stats(mt_rows, lex),
            "bytes": len(payload),
            "sha256": sha,
            "source": MULTI_TEST_PATH,
            "classes_over_latn_arm": mt_classes,
            "note": "diagnostic only; NOT an eval split for retrained models "
                    "(shares words with clean-train via the run-081 partition)",
        }
        outputs[OUT_FILES["multitest_latn"]] = payload
        result["files"][OUT_FILES["multitest_latn"]] = {
            "rows": len(mt_rows), "bytes": len(payload), "sha256": sha,
        }
    return result, outputs


def check_pins(ckpt: Path) -> dict[str, dict]:
    """Verify every pinned input sha256/row count; return input metadata."""
    specs = [
        ("khmer_translit", "data_kh.csv", ckpt / KH_PATH, KH_SHA256, KH_ROWS,
         "lines"),
        ("khmer_translit", "data_rom.csv", ckpt / ROM_PATH, ROM_SHA256,
         ROM_ROWS, "lines"),
        ("ipa_reference", "mekongphon-ipa-all.jsonl", ckpt / LEX_PATH,
         LEX_SHA256, LEX_ROWS, "jsonl"),
        ("lineage_split", "train.jsonl", ckpt / SPLIT_PATHS["train"],
         SPLIT_SHA256["train"], SPLIT_ROWS["train"], "jsonl"),
        ("lineage_split", "val.jsonl", ckpt / SPLIT_PATHS["val"],
         SPLIT_SHA256["val"], SPLIT_ROWS["val"], "jsonl"),
        ("lineage_split", "test.jsonl", ckpt / SPLIT_PATHS["test"],
         SPLIT_SHA256["test"], SPLIT_ROWS["test"], "jsonl"),
        ("eval_reference", "khm-multi-test.jsonl", ckpt / MULTI_TEST_PATH,
         MULTI_TEST_SHA256, MULTI_TEST_ROWS, "jsonl"),
    ]
    meta: dict[str, dict] = {}
    for group, name, path, want_sha, want_rows, kind in specs:
        got = sha256_file(path)
        if got != want_sha:
            raise SystemExit(f"input sha256 mismatch {name}: {got} != {want_sha}")
        rows = (len(read_lines(path)) if kind == "lines"
                else len(read_jsonl(path)))
        if rows != want_rows:
            raise SystemExit(f"input rows mismatch {name}: {rows} != {want_rows}")
        meta.setdefault(group, {})[name] = {
            "path": path.relative_to(ckpt).as_posix(),
            "sha256": got,
            "rows": rows,
            "bytes": path.stat().st_size,
        }
    return meta


def check_expect(result: dict) -> None:
    if result["classes"] != EXPECTED_CLASSES:
        raise SystemExit(
            f"class counts drifted: {result['classes']} != {EXPECTED_CLASSES}")
    for name, want in EXPECTED_SPLITS.items():
        got = result["splits"][name]
        for key, val in want.items():
            if got[key] != val:
                raise SystemExit(
                    f"split {name}.{key} drifted: {got[key]} != {val}")
    got_mt = result.get("diagnostic_multitest_latn")
    if got_mt is None:
        raise SystemExit("missing diagnostic_multitest_latn")
    if got_mt["rows"] != EXPECTED_MULTITEST_LATN["rows"]:
        raise SystemExit(f"multitest clean rows drifted: {got_mt['rows']}")
    if got_mt["ref_chars"] != EXPECTED_MULTITEST_LATN["ref_chars"]:
        raise SystemExit(
            f"multitest ref chars drifted: {got_mt['ref_chars']}")
    if got_mt["classes_over_latn_arm"] != EXPECTED_MULTITEST_LATN["classes"]:
        raise SystemExit(
            f"multitest class counts drifted: "
            f"{got_mt['classes_over_latn_arm']}")
    if result["lex_overlap_clean"] != EXPECTED_LEX_OVERLAP_CLEAN:
        raise SystemExit(
            f"clean lex overlap drifted: {result['lex_overlap_clean']}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ckpt", type=Path, default=Path("/ckpt"))
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--skip-pins", action="store_true",
                    help="skip sha/row pin checks (synthetic self-tests only)")
    ap.add_argument("--skip-expect", action="store_true",
                    help="skip expected-count assertions (synthetic only)")
    args = ap.parse_args(argv)
    out = args.out or (args.ckpt / "run-092-khm-latn-clean")

    inputs_meta = {} if args.skip_pins else check_pins(args.ckpt)
    kh = [norm_source(x) for x in read_lines(args.ckpt / KH_PATH)]
    rom = [norm_target(x) for x in read_lines(args.ckpt / ROM_PATH)]
    if len(kh) != len(rom):
        raise SystemExit(f"column length mismatch: {len(kh)} != {len(rom)}")
    raw_pairs = list(zip(kh, rom, strict=True))
    lex = read_lexicon(args.ckpt / LEX_PATH)
    split_rows = {name: read_jsonl(args.ckpt / SPLIT_PATHS[name])
                  for name in ("train", "val", "test")}
    multi_rows = read_jsonl(args.ckpt / MULTI_TEST_PATH)

    result, outputs = build(raw_pairs, lex, split_rows, multi_rows)
    if not args.skip_expect:
        check_expect(result)
    if not args.skip_pins and result["raw_rows"] != KH_ROWS:
        raise SystemExit(f"raw rows drifted: {result['raw_rows']} != {KH_ROWS}")

    out.mkdir(parents=True, exist_ok=True)
    for name, payload in outputs.items():
        dest = out / name
        dest.write_bytes(payload)
        if sha256_file(dest) != result["files"][name]["sha256"]:
            raise SystemExit(f"{name} write hash mismatch")

    manifest = {
        "corpus": "khm-latn-clean",
        "issue": "interscript/interscript-models#650",
        "parent": "WO68 B7 follow-up to #579 (latn-target alignment audit)",
        "built_utc": datetime.now(timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"),
        "license": (
            "UNVERIFIED — derived from secryst/data-khmer-translit "
            "(predecessor repo, no license file); publication owner-gated "
            "(see corpora/khm-latn.yaml); #579 owner approval 2027-01-01 "
            "covers the B7 retrain round on this line"
        ),
        "counts_only": True,
        "inputs": inputs_meta,
        "ipa_reference_role": (
            "cross-check only: the MekongPhon seed lexicon "
            "(khmer-mekongphon/mekongphon-ipa-all.jsonl) is used for the "
            "ipa_contradicted filter; no MekongPhon row or target enters "
            "the clean corpus"
        ),
        "method": {
            "normalisation": [
                "source: NFC + strip U+200B (ZWSP) + strip outer whitespace",
                "target: strip outer whitespace + collapse internal whitespace runs",
            ],
            "filter_rules": {
                "order": "first match wins",
                "rules": [
                    "empty_target: target empty after normalisation",
                    "multi_token_target: target contains internal whitespace",
                    "non_khmer_source: source not wholly within U+1780..U+17FF",
                    "non_latin_target: target does not match ^[a-z]+$",
                    "duplicate_target: normalised target shared by >= 2 rows "
                    "corpus-wide (counted over all 17,911 normalised rows)",
                    "ipa_contradicted: source in the 8,040-row MekongPhon "
                    "IPA reference and difflib.SequenceMatcher ratio(target, "
                    "strip_ipa(ipa)) < 0.45 (fold table identical to "
                    "tools/audit_khm_latn_corruption.py)",
                    "clean: everything else",
                ],
            },
            "repair": (
                "none — deterministic target repair is not defensible: the "
                "romanization column is machine-generated Google Translate "
                "output (secryst README origin) mixing phrase expansions, "
                "copied targets and convention variants; a dropped row's "
                "single-word target cannot be recovered without inventing a "
                "label"
            ),
            "ipa_fold": _IPA_FOLD,
            "ipa_similarity_lt": SIM_THRESHOLD,
            "split_assignment": (
                "clean rows keep their run-081-recovery split membership "
                "(sorted pairs, seed-42 shuffle, 5/5/90), emitted in split "
                "row order; train/val/test disjoint by construction"
            ),
        },
        "result": result,
        "files": result["files"],
        "provenance": {
            "generator": "scripts/build_khm_latn_clean.py",
            "generator_sha256": sha256_file(Path(__file__).resolve()),
        },
    }
    (out / "MANIFEST.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")
    sums = [f"{meta['sha256']}  {name}"
            for name, meta in result["files"].items()]
    sums.append(f"{sha256_file(out / 'MANIFEST.json')}  MANIFEST.json")
    (out / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n",
                                        encoding="utf-8")
    print(json.dumps({
        "clean_rows": result["clean_rows"],
        "classes": result["classes"],
        "splits": {k: {kk: vv for kk, vv in v.items()
                       if kk in ("rows", "ref_chars", "lex_covered",
                                 "sha256")}
                   for k, v in result["splits"].items()},
        "multitest_latn": {
            "rows": result["diagnostic_multitest_latn"]["rows"],
            "sha256": result["diagnostic_multitest_latn"]["sha256"],
        },
        "manifest_sha256": sha256_file(out / "MANIFEST.json"),
    }, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
