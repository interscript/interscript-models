#!/usr/bin/env python3
"""WO68 B7 — secryst latn corpus alignment audit (issue #579).

The khm-phonemic `<latn>` arm and the khm-latn lineage are trained and
evaluated on the secryst `data-khmer-translit` CSVs (`data_kh.csv` /
`data_rom.csv`). While scoring the MekongPhon round this script's audit
found that a large share of the source->romanization pairs are
misaligned: the same romanization string is assigned to several
different words, and the romanization contradicts the word's
MekongPhon (Headley) pronunciation.

Independent signals (counts only — never corpus text):
  1. duplicated target: rows whose stripped romanization string is
     shared by >= 1 other word in the 17,911-pair corpus;
  2. IPA contradiction: rows whose word has a MekongPhon entry and
     whose romanization similarity to the stripped IPA is < 0.45
     (difflib ratio after IPA diacritic folding);
  3. per-split: the same two counts on the multi-test `<latn>` arm
     (run-090, 863 rows) and the run-081 latn test (895 rows);
  4. the implied floor: corrupted ref-char share of the multi-test
     `<latn>` arm extrapolated to the 997-row khm-phonemic dev split.

Reads the pinned files from the mounted bucket (default /ckpt).
Writes `khm-b7-corruption-audit.json` under --out (counts + sha256).

Usage:
  python /ckpt/run-091-khm-mekong/audit_khm_latn_corruption.py \
      --ckpt /ckpt --out /ckpt/run-091-khm-mekong
"""

from __future__ import annotations

import argparse
import collections
import difflib
import hashlib
import json
import unicodedata
from pathlib import Path

_IPA_FOLD = {
    "ɨ": "i", "ə": "a", "ɔ": "o", "ɑ": "a", "ɛ": "e", "ʊ": "u",
    "ɯ": "u", "ŋ": "ng", "ɲ": "ny", "ʔ": "", "ʰ": "h", "ː": "",
    "ˈ": "", "ˌ": "",
}
SIM_THRESHOLD = 0.45


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def strip_ipa(s: str) -> str:
    return "".join(_IPA_FOLD.get(c, c) for c in s
                   if not unicodedata.combining(c)).lower().replace(" ", "")


def sim(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b).ratio()


def read_lines(path: Path) -> list[str]:
    return [ln.strip() for ln in
            path.read_text(encoding="utf-8").splitlines()]


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(ln) for ln in
            path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def analyze(pairs: list[tuple[str, str]],
            lex: dict[str, str],
            corpus_targets: collections.Counter | None = None) -> dict:
    """Counts for a list of (source word, target romanization) pairs.

    dup_target_* counts duplicate targets WITHIN the given pairs; when
    corpus_targets (the whole-corpus target counts) is supplied, the
    corpus_dup_* fields flag split rows whose target is shared with
    another word of the full 17,911-pair corpus.
    """
    targets = collections.Counter(t for _, t in pairs)
    dup_rows = [i for i, (_, t) in enumerate(pairs) if targets[t] > 1]
    total_chars = sum(max(len(t), 1) for _, t in pairs)
    dup_chars = sum(len(pairs[i][1]) for i in dup_rows)
    overlap = [(w, t) for w, t in pairs if w in lex]
    bad = [(w, t) for w, t in overlap
           if sim(t.replace(" ", ""), strip_ipa(lex[w])) < SIM_THRESHOLD]
    ov_chars = sum(max(len(t), 1) for _, t in overlap)
    bad_chars = sum(len(t) for _, t in bad)
    out = {
        "rows": len(pairs),
        "ref_chars": total_chars,
        "distinct_targets": len(targets),
        "dup_target_rows": len(dup_rows),
        "dup_target_row_share": round(len(dup_rows) / max(len(pairs), 1), 4),
        "dup_target_ref_char_share": round(
            dup_chars / max(total_chars, 1), 4),
        "ipa_overlap_rows": len(overlap),
        "ipa_contradicted_rows": len(bad),
        "ipa_contradicted_row_share": round(
            len(bad) / max(len(overlap), 1), 4),
        "ipa_contradicted_ref_char_share": round(
            bad_chars / max(ov_chars, 1), 4),
    }
    if corpus_targets is not None:
        cdup = [i for i, (_, t) in enumerate(pairs)
                if corpus_targets[t] > 1]
        out["corpus_dup_target_rows"] = len(cdup)
        out["corpus_dup_target_row_share"] = round(
            len(cdup) / max(len(pairs), 1), 4)
        out["corpus_dup_target_ref_char_share"] = round(
            sum(len(pairs[i][1]) for i in cdup) / max(total_chars, 1), 4)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", type=Path, default=Path("/ckpt"))
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--preds", type=Path, default=None,
                    help="optional baseline multi_test.latn preds jsonl "
                         "(for the prediction-disagreement floor)")
    args = ap.parse_args()
    out = args.out or (args.ckpt / "run-091-khm-mekong")

    kh_path = args.ckpt / "khmer-translit/data_kh.csv"
    rom_path = args.ckpt / "khmer-translit/data_rom.csv"
    lex_path = args.ckpt / "khmer-mekongphon/mekongphon-ipa-all.jsonl"
    multi_test_path = args.ckpt / "run-090-khm-multi/khm-multi-test.jsonl"
    latn_test_path = args.ckpt / "khmer-translit/run-081-recovery/test.jsonl"

    kh = read_lines(kh_path)
    rom = read_lines(rom_path)
    if len(kh) != len(rom):
        raise SystemExit(f"column length mismatch: {len(kh)} != {len(rom)}")
    lex_rows = read_jsonl(lex_path)
    lex = {r["src"].split(" ", 1)[1]: r["tgt"] for r in lex_rows}

    corpus_pairs = list(zip(kh, rom, strict=True))
    corpus_targets = collections.Counter(t for _, t in corpus_pairs)
    corpus = analyze(corpus_pairs, lex)

    multi = read_jsonl(multi_test_path)
    multi_latn = [(r["src"].split(" ", 1)[1], r["tgt"])
                  for r in multi if r["src"].startswith("<latn>")]
    multi_ipa = [r for r in multi if r["src"].startswith("<ipa>")]
    latn_test = [(r["src"], r["tgt"]) for r in read_jsonl(latn_test_path)]

    dev_latn = analyze(multi_latn, lex, corpus_targets)
    dev_ipa_chars = sum(max(len(r["tgt"]), 1) for r in multi_ipa)
    dev_chars = dev_latn["ref_chars"] + dev_ipa_chars
    # heuristic floor: IPA-contradicted ref-char share of the latn arm,
    # extrapolated to the 997-row dev (upper-ish estimate: the similarity
    # heuristic also flags legitimately different romanization conventions)
    corrupted_chars = dev_latn["ipa_contradicted_ref_char_share"] * \
        dev_latn["ref_chars"]
    floor_ipa = corrupted_chars / max(dev_chars, 1)

    # operational floor from the baseline predictions: rows whose target
    # disagrees sharply with the model output (edit ratio >= 0.5) carry a
    # per-row distance that no re-trained model can close from the source
    floor_pred = None
    if args.preds and args.preds.is_file():
        preds = read_jsonl(args.preds)
        off = 0
        for p in preds:
            tgt = p["tgt"]
            pred = p["pred"].strip()
            e = _lev(pred, tgt)
            if e / max(len(tgt), 1) >= 0.5:
                off += e
        floor_pred = round(off / max(dev_chars, 1), 4)

    report = {
        "audit": "khm-latn-alignment",
        "thresholds": {"ipa_similarity_lt": SIM_THRESHOLD,
                       "prediction_edit_ratio_ge": 0.5},
        "files": {
            p.name: {"sha256": sha256_file(p), "rows": len(read_jsonl(p))
                     if p.suffix == ".jsonl" else len(read_lines(p))}
            for p in (kh_path, rom_path, lex_path, multi_test_path,
                      latn_test_path)
        },
        "raw_corpus": corpus,
        "multi_test_latn_arm": dev_latn,
        "multi_test_ipa_arm": {"rows": len(multi_ipa),
                               "ref_chars": dev_ipa_chars},
        "latn_test_895": analyze(latn_test, lex, corpus_targets),
        "floor": {
            "note": "implied floor CER on the unchanged 997-row dev if "
                    "the model were perfect on all non-corrupted rows: "
                    "(1) ipa_floor = IPA-contradicted latn ref chars / "
                    "all dev ref chars (heuristic, incl. some convention "
                    "false positives); (2) prediction_floor = baseline "
                    "edits on rows whose target edit-ratio is >= 0.5 / "
                    "all dev ref chars (operational proxy)",
            "dev_ref_chars": dev_chars,
            "ipa_floor_cer": round(floor_ipa, 4),
            "prediction_floor_cer": floor_pred,
        },
    }
    out.mkdir(parents=True, exist_ok=True)
    dest = out / "khm-b7-corruption-audit.json"
    dest.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


def _lev(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1,
                           prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


if __name__ == "__main__":
    raise SystemExit(main())
