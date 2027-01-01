"""The PyThaiNLP thai-g2p-v4 Thai G2P protocol — public gold and scoring.

Dataset: huggingface.co/datasets/pythainlp/thai-g2p-v4-dataset (CC0-1.0),
revision a85c204f8893ee58d1d33b2ca708fd3be6476a74 — a word-level Thai
G2P dataset built from Thai W2P and the Wiktionary th-pron transliterator,
split by the first 2 characters of the word into train 126,718 /
validation 10,055 / test 8,076 rows. Source repo:
github.com/PyThaiNLP/thai-g2p-v4 (Apache-2.0). Each row carries
`word`, `pronunciation` (Thai respelling, not used here) and `ipa`
(a `/.../`-wrapped, syllable-`.`-separated IPA string with Chao tone
letters U+02E5..U+02E9, e.g. `/kop̚˨˩/`).

Published protocol: the dataset authors' model `pythainlp/thaig2p-v4`
(Apache-2.0, Apache-2.0 dataset; trained on the train split, early
stopped on the validation split) reports "Best validation exact-match
accuracy: 0.8829" — exact whole-target-string match on the 10,055-row
validation split (`train.py::evaluate`: `torch.equal(pred, target)` over
the target IPA characters). No model card or paper publishes a test-split
number or a separate PER definition for this dataset.

This harness adds the standard G2P derived metrics on both splits:
- exact match: predicted phoneme string == gold phoneme string, slashes
  stripped (`strip_wrappers`); prediction string = whitespace tokens
  joined without spaces (the shipped `tha-phonemic-1.0` token protocol:
  base phoneme tokens, `.` syllable separators and pure Chao-tone tokens).
- character error rate: Levenshtein over the joined strings, corpus-level
  (total edits / total gold chars) and row-mean.
- phoneme-token PER: token Levenshtein over the whitespace token
  protocol, corpus-level (total edits / total gold tokens, the WO67 /
  WO20u Thai convention) and row-mean. Gold tokens come from
  `tokenize_ipa`, validated to reproduce the 3,210-row clean-v1 gold
  whitespace tokens exactly.

Dataset noise kept as-is (no rows dropped): 12 test rows carry Thai
script residue inside `ipa` and 1 row carries comma-separated alternate
pronunciations; `dataset_noise()` counts rows whose tokenization falls
back to non-inventory characters.

Training-corpus overlap (issue #624). The shipped `tha-phonemic-1.0`
(`run-080-thai-lex-v6a`) trained on the v5 Thai lexicon split
`run-080-thai-lexicon-v5/tha-phonemic-v5-train.jsonl` (92,669 rows,
sha256 0083788a...), not the v1 split (28,644 rows, sha256 68a79971...,
which is 27,621/28,644 contained in v5). Against the actual v5 corpus
2,519/8,076 test rows (31.19%) and 3,115/10,055 validation rows
(30.98%) are seen words. `normalize_word` + `lexicon_word_set` give the
portfolio-audit row-key overlap semantics, and `restrict` /
`score_subset` rescore the pinned full-set predictions on the
training-disjoint subset without changing `score`.
"""

from __future__ import annotations

import hashlib
import json
import unicodedata
import urllib.request
from dataclasses import dataclass
from pathlib import Path

DATASET_REPO = "https://huggingface.co/datasets/pythainlp/thai-g2p-v4-dataset"
DATASET_REVISION = "a85c204f8893ee58d1d33b2ca708fd3be6476a74"
DATASET_LICENSE = "CC0-1.0"
DATASET_SOURCE_REPO = "https://github.com/PyThaiNLP/thai-g2p-v4"
DATASET_SOURCE_LICENSE = "Apache-2.0"
DATASET_AUTHOR = "Wannaphong Phatthiyaphaibun (PyThaiNLP)"

# Pinned split files: (path, sha256, rows).
SPLITS = {
    "train": (
        "data/train-00000-of-00001.parquet",
        "880618f66e3f4e1f201d450651b352184e97646ea5da4e65e62b9a0dfd3a2518",
        126718,
    ),
    "validation": (
        "data/validation-00000-of-00001.parquet",
        "c66f52083262a38da9ea4ef282477e3458280dd4d103766e2724540a5c6b1684",
        10055,
    ),
    "test": (
        "data/test-00000-of-00001.parquet",
        "9b61ee354b6203ade616e8b362a1463cf8e4e963b3dddafd3f2aa8e07d05af2a",
        8076,
    ),
}

DATASET_NOISE_EXPECTED = {
    "test": {"thai_script_rows": 12, "comma_alternate_rows": 1},
}

# Published anchor: pythainlp/thaig2p-v4 model card (Apache-2.0), revision
# 3e16d5f70f34398f6f915c1af714f871082f315f.
PYTHAINLP_MODEL = "pythainlp/thaig2p-v4"
PYTHAINLP_MODEL_REVISION = "3e16d5f70f34398f6f915c1af714f871082f315f"
PYTHAINLP_MODEL_LICENSE = "Apache-2.0"
PYTHAINLP_VALIDATION_EXACT_MATCH_PCT = 88.29

TONE_LO = 0x02E5
TONE_HI = 0x02E9
CODA_MARK = "\u031a"

# Base phoneme token inventory of the shipped Thai token protocol
# (derived from the clean-v1 gold whitespace tokens; 44 tokens).
BASE_TOKENS = (
    "t͡ɕʰ",
    "t͡ɕ",
    "kʰ",
    "pʰ",
    "tʰ",
    "rʰ",
    "aː",
    "iː",
    "eː",
    "oː",
    "uː",
    "ɔː",
    "ɛː",
    "ɤː",
    "ɯː",
    "a̯",
    "a",
    "b",
    "d",
    "e",
    "f",
    "h",
    "i",
    "j",
    "k",
    "k̚",
    "l",
    "m",
    "n",
    "o",
    "p",
    "p̚",
    "r",
    "s",
    "t",
    "t̚",
    "u",
    "w",
    "ŋ",
    "ɔ",
    "ɛ",
    "ɤ",
    "ɯ",
    "ʔ",
)
_BASE_ORDERED = tuple(sorted(BASE_TOKENS, key=len, reverse=True))
_BASE_SET = frozenset(BASE_TOKENS)


@dataclass(frozen=True)
class ThaiG2PRow:
    word: str
    pronunciation: str
    ipa: str

    @property
    def gold(self) -> str:
        return strip_wrappers(self.ipa)


def is_tone(ch: str) -> bool:
    return TONE_LO <= ord(ch) <= TONE_HI


def strip_wrappers(ipa: str) -> str:
    """`/.../` dataset target -> bare phoneme string."""
    if len(ipa) >= 2 and ipa.startswith("/") and ipa.endswith("/"):
        return ipa[1:-1]
    return ipa


def normalize_word(text: str | None) -> str:
    """Overlap key for a Thai word: NFC, whitespace-collapsed, trimmed.

    Mirrors the portfolio overlap audit's row-key normalization
    (`normalize_row(..., "none")`, issue #612) used to measure the
    thai-g2p-v4 vs v5 training-corpus overlap.
    """
    if text is None:
        return ""
    return " ".join(unicodedata.normalize("NFC", text).split())


def split_sha256(split: str) -> str:
    return SPLITS[split][1]


def split_rows(split: str) -> int:
    return SPLITS[split][2]


def split_url(split: str) -> str:
    return f"{DATASET_REPO}/resolve/{DATASET_REVISION}/{SPLITS[split][0]}"


def fetch_split(split: str, dest: Path | str) -> Path:
    """Download the pinned split parquet, verifying sha256 and row count."""
    if split not in SPLITS:
        raise ValueError(f"unknown split {split!r}")
    dest = Path(dest)
    expected_sha = split_sha256(split)
    if not (dest.exists() and hashlib.sha256(dest.read_bytes()).hexdigest() == expected_sha):
        dest.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(split_url(split)) as response:
            blob = response.read()
        got = hashlib.sha256(blob).hexdigest()
        if got != expected_sha:
            raise ValueError(f"thai-g2p-v4 {split} sha256 mismatch: {got}")
        dest.write_bytes(blob)
    rows = read_split(dest)
    if len(rows) != split_rows(split):
        raise ValueError(f"thai-g2p-v4 {split} rows {len(rows)} != {split_rows(split)}")
    return dest


def read_split(path: Path | str) -> list[ThaiG2PRow]:
    import pyarrow.parquet as pq

    table = pq.read_table(Path(path))
    words = table.column("word").to_pylist()
    pro = table.column("pronunciation").to_pylist()
    ipa = table.column("ipa").to_pylist()
    return [
        ThaiG2PRow(word=w or "", pronunciation=p or "", ipa=i or "")
        for w, p, i in zip(words, pro, ipa, strict=True)
    ]


def lexicon_word_set(path: Path | str) -> tuple[set[str], int, int]:
    """Return (word set, loadable rows, unloadable rows) of a Thai lexicon JSONL.

    Loadable = non-empty stripped ``word`` and ``phonemic`` (the lexicon
    filter semantics of ``scripts/build_thai_disjoint_split.py``); keys are
    ``normalize_word`` values so eval words match the portfolio-audit
    overlap key. Unique keys, first-target-kept membership only.
    """
    words: set[str] = set()
    rows = unloadable = 0
    with Path(path).open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            row = json.loads(line)
            word = (row.get("word") or "").strip()
            phonemic = (row.get("phonemic") or "").strip()
            if not (word and phonemic):
                unloadable += 1
                continue
            rows += 1
            words.add(normalize_word(word))
    return words, rows, unloadable


def tokenize_ipa(ipa: str) -> list[str]:
    """Deterministic tokenizer of a Thai IPA string.

    Tokens: `.` separators, maximal Chao-tone runs (with an attached
    combining coda mark U+031A, the mixed-token case in 2/3210 clean-v1
    rows), and greedy longest-match base phoneme tokens; any other
    character becomes its own token (dataset residue, counted by
    `dataset_noise`). Reproduces the clean-v1 gold whitespace tokens
    exactly (0/3210 mismatches).
    """
    out: list[str] = []
    i = 0
    n = len(ipa)
    while i < n:
        ch = ipa[i]
        if ch == ".":
            out.append(".")
            i += 1
            continue
        if is_tone(ch):
            j = i
            while j < n and is_tone(ipa[j]):
                j += 1
            if j < n and ipa[j] == CODA_MARK:
                j += 1
            out.append(ipa[i:j])
            i = j
            continue
        matched = None
        for base in _BASE_ORDERED:
            if ipa.startswith(base, i):
                matched = base
                break
        if matched is not None:
            out.append(matched)
            i += len(matched)
        else:
            out.append(ch)
            i += 1
    return out


def prediction_string(prediction: str) -> str:
    """Join a whitespace-token prediction into the dataset IPA string form."""
    return "".join(prediction.split())


def prediction_tokens(prediction: str) -> list[str]:
    """The shipped model's token protocol: whitespace-separated tokens."""
    return prediction.split()


def lev_tokens(a: list[str], b: list[str]) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def dataset_noise(rows: list[ThaiG2PRow]) -> dict:
    """Count non-inventory tokens (Thai residue / comma alternates) in gold."""
    non_canonical_rows = 0
    non_canonical_tokens = 0
    thai_rows = 0
    comma_rows = 0
    for row in rows:
        gold = row.gold
        if any(0x0E00 <= ord(ch) <= 0x0E7F for ch in gold):
            thai_rows += 1
        if "," in gold:
            comma_rows += 1
        bad = 0
        for tok in tokenize_ipa(gold):
            if tok == "." or all(is_tone(c) for c in tok) or tok in _BASE_SET:
                continue
            bad += 1
        if bad:
            non_canonical_rows += 1
            non_canonical_tokens += bad
    return {
        "rows": len(rows),
        "non_canonical_token_rows": non_canonical_rows,
        "non_canonical_tokens": non_canonical_tokens,
        "thai_script_rows": thai_rows,
        "comma_alternate_rows": comma_rows,
    }


def score(predictions: list[str], rows: list[ThaiG2PRow]) -> dict:
    """Exact match, character CER and token PER on a split."""
    if len(predictions) != len(rows):
        raise ValueError(f"predictions {len(predictions)} != rows {len(rows)}")
    exact = 0
    char_edits = gold_chars = 0
    token_edits = gold_tokens = 0
    pred_tokens_total = 0
    row_cers: list[float] = []
    row_pers: list[float] = []
    for pred, row in zip(predictions, rows, strict=True):
        gold_str = row.gold
        pred_str = prediction_string(pred)
        if pred_str == gold_str:
            exact += 1
        ce = lev_tokens(list(pred_str), list(gold_str))
        gtoks = tokenize_ipa(gold_str)
        ptoks = prediction_tokens(pred)
        te = lev_tokens(ptoks, gtoks)
        char_edits += ce
        gold_chars += len(gold_str)
        token_edits += te
        gold_tokens += len(gtoks)
        pred_tokens_total += len(ptoks)
        row_cers.append(ce / max(1, len(gold_str)))
        row_pers.append(te / max(1, len(gtoks)))
    n = len(rows)
    return {
        "n_rows": n,
        "exact_match": exact,
        "exact_match_pct": round(exact / max(1, n) * 100, 4),
        "char_edits": char_edits,
        "gold_chars": gold_chars,
        "char_cer_corpus_pct": round(char_edits / max(1, gold_chars) * 100, 4),
        "char_cer_row_mean_pct": round(sum(row_cers) / max(1, n) * 100, 4),
        "token_edits": token_edits,
        "gold_tokens": gold_tokens,
        "pred_tokens": pred_tokens_total,
        "token_per_corpus_pct": round(token_edits / max(1, gold_tokens) * 100, 4),
        "token_per_row_mean_pct": round(sum(row_pers) / max(1, n) * 100, 4),
    }


def restrict(
    predictions: list[str], rows: list[ThaiG2PRow], indices: list[int]
) -> tuple[list[str], list[ThaiG2PRow]]:
    """Select the rows at `indices` (order preserved) as aligned (predictions, rows)."""
    if len(predictions) != len(rows):
        raise ValueError(f"predictions {len(predictions)} != rows {len(rows)}")
    if any(not 0 <= i < len(rows) for i in indices):
        raise ValueError(f"subset indices out of range for {len(rows)} rows")
    return [predictions[i] for i in indices], [rows[i] for i in indices]


def score_subset(
    predictions: list[str], rows: list[ThaiG2PRow], indices: list[int]
) -> dict:
    """Protocol verdict over the row subset at `indices`.

    Row selection only: `score` (exact match, char CER, token PER) is
    unchanged and applied to the selected rows.
    """
    sub_predictions, sub_rows = restrict(predictions, rows, indices)
    return score(sub_predictions, sub_rows)
