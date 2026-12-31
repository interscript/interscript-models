"""The MILIM-Bench Hebrew G2P protocol — public gold and leaderboard scoring.

Protocol source: Melichov, Kolani & Alper (2026), "ReNikud: Audio-Supervised
Hebrew Grapheme-to-Phoneme Conversion", arXiv 2606.20179, §III-B (MILIM
benchmark: 1,653 sentences, 3,110 target words, 11 categories). Dataset and
evaluator: huggingface.co/datasets/renikud/MILIM-Bench (MIT), revision
8bf223bf7dd844e660a74bf2545f05440267ad9f — `data/gold.tsv`,
`data/predictions.tsv`, `src/evaluate.py`, and the leaderboard scorer
(huggingface.co/spaces/renikud/milim-bench-leaderboard).

Each gold row is a Hebrew sentence (`Text`) plus `Label`, a list of
`token_index=IPA` targets indexing `Text.split()`. Only the labelled target
words are scored, so sentence context matters for disambiguation.

Scoring (ported verbatim from `src/evaluate.py` and the leaderboard JS):
- phoneme normalization: x->χ, r->ʁ, g->ɡ, then keep only PHONEME_CHARS;
- ref = space-joined normalized target pronunciations (label order);
- hyp = space-joined predictions at the same label indexes (missing -> "");
  a cell is either indexed `i=IPA` pairs or a whole-sentence token list;
- WER = word edit distance / ref words, CER = char edit distance / ref chars,
  pooled (micro) over all rows; macro = mean over the 11 categories;
- exact = fraction of rows where ref == hyp.

WER/CER are error rates (lower is better); the leaderboard shows 1-WER and
1-CER and ranks by exact.
"""

from __future__ import annotations

import csv
import hashlib
import urllib.request
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

MILIM_REPO = "https://huggingface.co/datasets/renikud/MILIM-Bench"
MILIM_REVISION = "8bf223bf7dd844e660a74bf2545f05440267ad9f"
MILIM_LICENSE = "MIT"
MILIM_GOLD_URL = f"{MILIM_REPO}/resolve/{MILIM_REVISION}/data/gold.tsv"
MILIM_GOLD_SHA256 = "3168f4658d50dab2fcb66d6313a67e6aa0119035d3b00b66a4f8c867caea0e5b"
MILIM_GOLD_ROWS = 1653
MILIM_CATEGORIES = 11

PHONEME_CHARS = frozenset("abdefhijklmnopstuvwzɡʁʃʒʔˈχ")
PHONEME_TRANSLATION = str.maketrans({"x": "χ", "r": "ʁ", "g": "ɡ"})


def normalize_phonemes(text: str) -> str:
    """evaluate.normalize_phonemes: translate, then keep the phoneme set."""
    text = text.translate(PHONEME_TRANSLATION)
    return "".join(ch for ch in text if ch in PHONEME_CHARS)


def parse_label(label: str) -> dict[int, str]:
    """evaluate.parse_label: `1=ʔelˈajiχ 4=kibˈalt` -> {1: ..., 4: ...}."""
    targets: dict[int, str] = {}
    for part in label.split():
        if "=" not in part:
            continue
        index, ipa = part.split("=", 1)
        targets[int(index)] = normalize_phonemes(ipa)
    return targets


@dataclass(frozen=True)
class MilimRow:
    category: str
    text: str
    label: str

    @property
    def targets(self) -> dict[int, str]:
        return parse_label(self.label)

    def tokens(self) -> list[str]:
        return self.text.split()


def load_gold(path: Path | str) -> list[MilimRow]:
    with Path(path).open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))
    return [MilimRow(r["Category"], r["Text"], r["Label"]) for r in rows]


def fetch_gold(dest: Path | str) -> Path:
    """Download the pinned gold.tsv, verifying its sha256."""
    dest = Path(dest)
    if dest.exists() and hashlib.sha256(dest.read_bytes()).hexdigest() == MILIM_GOLD_SHA256:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(MILIM_GOLD_URL) as response:
        blob = response.read()
    got = hashlib.sha256(blob).hexdigest()
    if got != MILIM_GOLD_SHA256:
        raise ValueError(f"milim gold.tsv sha256 mismatch: {got}")
    dest.write_bytes(blob)
    return dest


def format_targets(targets: dict[int, str]) -> str:
    """Indexed prediction cell: `1=ipa 4=ipa` (label order preserved)."""
    return " ".join(f"{i}={ipa}" for i, ipa in targets.items())


def hypothesis(label: str, cell: str) -> str:
    """evaluate.target_prediction / leaderboard hypFor."""
    targets = parse_label(label)
    parts = cell.split()
    if parts and all("=" in part for part in parts):
        got = parse_label(cell)
        return " ".join(got.get(i, "") for i in targets)
    return " ".join(normalize_phonemes(parts[i]) if i < len(parts) else "" for i in targets)


def reference(label: str) -> str:
    return " ".join(parse_label(label).values())


def lev(a: list[str] | str, b: list[str] | str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _bucket() -> dict[str, float]:
    return {"items": 0, "word_err": 0, "word_ref": 0, "char_err": 0, "char_ref": 0, "exact": 0}


def _summarize(bucket: dict[str, float]) -> dict[str, float]:
    return {
        "items": int(bucket["items"]),
        "word_refs": int(bucket["word_ref"]),
        "char_refs": int(bucket["char_ref"]),
        "wer": bucket["word_err"] / bucket["word_ref"] if bucket["word_ref"] else 0.0,
        "cer": bucket["char_err"] / bucket["char_ref"] if bucket["char_ref"] else 0.0,
        "exact": bucket["exact"] / bucket["items"] if bucket["items"] else 0.0,
    }


def score(rows: Iterable[MilimRow], cells: Iterable[str], *, strip_stress: bool = False) -> dict:
    """Score prediction cells against gold rows (leaderboard protocol).

    Returns {"micro": ..., "macro": ..., "categories": {name: ...}}. `micro`
    is the pooled ALL row (word/char error rates over all targets); `macro`
    is the mean of per-category error rates (the paper's OVERALL columns).
    `strip_stress=True` removes the stress mark (U+02C8) from both sides
    first — an informational view, NOT part of the MILIM protocol, for a
    chain that structurally emits no stress (the phonikud-row convention).
    """
    rows = list(rows)
    cells = list(cells)
    if len(cells) != len(rows):
        raise ValueError(f"predictions/gold length mismatch: {len(cells)} vs {len(rows)}")
    overall = _bucket()
    by_category: dict[str, dict[str, float]] = defaultdict(_bucket)
    for row, cell in zip(rows, cells, strict=True):
        ref = reference(row.label)
        hyp = hypothesis(row.label, cell)
        if strip_stress:
            ref = ref.replace("ˈ", "")
            hyp = hyp.replace("ˈ", "")
        ref_words, hyp_words = ref.split(), hyp.split()
        word_err = lev(ref_words, hyp_words)
        char_err = lev(list(ref), list(hyp))
        exact = int(ref == hyp)
        for bucket in (overall, by_category[row.category]):
            bucket["items"] += 1
            bucket["word_err"] += word_err
            bucket["word_ref"] += len(ref_words)
            bucket["char_err"] += char_err
            bucket["char_ref"] += len(ref)
            bucket["exact"] += exact
    categories = {name: _summarize(b) for name, b in sorted(by_category.items())}
    macro = {
        key: sum(c[key] for c in categories.values()) / len(categories) if categories else 0.0
        for key in ("wer", "cer", "exact")
    }
    macro["items"] = len(categories)
    return {"micro": _summarize(overall), "macro": macro, "categories": categories}
