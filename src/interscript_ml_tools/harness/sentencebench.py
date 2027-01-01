"""The SentenceBench Persian G2P protocol — public gold and official scoring.

Protocol source: Qharabagh, Dehghanian & Rabiee (2025), "Fast, Not Fancy:
Rethinking G2P with Rich Data and Rule-Based Models", arXiv 2505.12973,
Table 3. Evaluation code is published in
github.com/MahtaFetrat/Persian-G2P-Tools-Benchmark (MIT) at commit
8ca3e7e9ae907cc5654bd705c6e4c25930c443ef: `benchmarking-scripts/`
(`Benchmark_Homo_GE2PE.ipynb` is the notebook whose five runs produced
PER 3.9804 / Homograph 76.8868 for Homo-GE2PE, the published row).

Gold: huggingface.co/datasets/MahtaFetrat/SentenceBench (dataset card:
"GNU license" / GPL), revision 7662d421ac3ba5b63952c74df70332dfc98095a6,
`SentenceBench.csv`, sha256 `858e42f4...`; 400 rows = 100 `mana-tts` +
88 `commonvoice` + 212 `homograph`. The benchmark is the pinned dataset
as-is — no re-splitting and no row filtering.

Benchmark construction (verbatim from the notebook):
- benchmark = mana-tts rows + commonvoice rows + homograph rows, each
  `(grapheme, phoneme, '', '')` except homograph rows which carry
  `(grapheme, phoneme, homograph word, pronunciation)`; then
  `benchmark = benchmark[:400]`. The current CSV has exactly 400 rows
  across the three subsets, so all rows are scored; the order is
  mana-tts (100), commonvoice (88), homograph (212) — the CSV order, by
  subset.
- PER (the notebook's "PER"): for each row, clean the prediction and the
  gold phoneme with
      clean(t) = collapse_ws(re.sub(r'[^\\w\\s\\?]', ' ', t.replace('-', '')))
  then score `jiwer.cer(pred_clean, gold_clean)` (jiwer 4.0.0); rows
  whose cleaned prediction or gold is empty are dropped. The notebook
  calls `get_texts_cer(o, ref)` -> `cer(pred_clean, gold_clean)`, i.e.
  the cleaned PREDICTION is jiwer's `reference` argument, so —
  jiwer.cer being `Levenshtein(a, b) / len(a)` on stripped char lists,
  spaces counted as characters — the denominator is the cleaned
  prediction length. The mean over scored rows, times 100, is reported.
  This quirk is part of the published protocol and is reproduced
  verbatim (a `prediction -> gold` call with the gold-length
  denominator would not reproduce the published rows).
- Homograph accuracy: over the rows with a non-empty `homograph word`,
  the fraction whose `pronunciation` string is a substring of the model
  output for that sentence (`right in outputs[idx]` in the notebook —
  a containment test on the whole sentence output, not word alignment).
- Output alphabet: GE2PE emits a repr-2 alphabet (`$`, `/`, `@`, `;`,
  `c`, `1`) and the notebook applies the character map
  `a->A, $->S, /->a, 1->'', ;->Z, @->?, c->C` before scoring. Repr 1
  (the SentenceBench/HomoRich plain phoneme alphabet: `A a u i o e S C
  Z q x r y j v ?`) needs no map — `apply_ge2pe_mapping` exists for
  repr-2 outputs only.

Nothing in this module writes corpus text except `fetch_gold`'s CSV
download into a caller-selected cache path.
"""

from __future__ import annotations

import csv
import hashlib
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path

SENTENCEBENCH_REPO = "https://huggingface.co/datasets/MahtaFetrat/SentenceBench"
SENTENCEBENCH_REVISION = "7662d421ac3ba5b63952c74df70332dfc98095a6"
SENTENCEBENCH_CSV_URL = f"{SENTENCEBENCH_REPO}/resolve/{SENTENCEBENCH_REVISION}/SentenceBench.csv"
SENTENCEBENCH_CSV_SHA256 = "858e42f4e223ae68e9abe9cc79785b5d7fd2e87740ff4e468efb4a3540aabf5e"
SENTENCEBENCH_LICENSE = "GPL-3.0 (dataset card: 'released under a GNU license')"
SENTENCEBENCH_ROWS = 400
SENTENCEBENCH_SUBSETS = {
    "mana-tts": 100,
    "commonvoice": 88,
    "homograph": 212,
}

BENCHMARK_REPO = "https://github.com/MahtaFetrat/Persian-G2P-Tools-Benchmark"
BENCHMARK_COMMIT = "8ca3e7e9ae907cc5654bd705c6e4c25930c443ef"
BENCHMARK_NOTEBOOK = "benchmarking-scripts/Benchmark_Homo_GE2PE.ipynb"
BENCHMARK_LICENSE = "MIT"

# The character map the official notebook applies to GE2PE (repr-2) outputs.
GE2PE_MAPPING = {
    "a": "A",
    "$": "S",
    "/": "a",
    "1": "",
    ";": "Z",
    "@": "?",
    "c": "C",
}

# Published Table 3 rows (README of the benchmark repo) — PER % / homograph %.
PUBLISHED_ROWS = {
    "GE2PE": {"per_pct": 4.81, "homograph_acc_pct": 47.17},
    "Homo-T5": {"per_pct": 4.12, "homograph_acc_pct": 76.32},
    "Homo-GE2PE": {"per_pct": 3.98, "homograph_acc_pct": 76.89},
    "HomoFast eSpeak": {"per_pct": 6.33, "homograph_acc_pct": 74.53},
    "eSpeak NG": {"per_pct": 6.92, "homograph_acc_pct": 43.87},
}

# The five identical runs recorded in the official Homo-GE2PE notebook.
HOMOGE2PE_RUN = {"per_pct": 3.9804, "homograph_acc_pct": 76.8868}

_WORD_ONLY = re.compile(r"[^\w\s\?]")
_WS = re.compile(r"\s+")


@dataclass(frozen=True)
class SentenceBenchRow:
    dataset: str
    grapheme: str
    phoneme: str
    homograph: str
    pronunciation: str


@dataclass(frozen=True)
class BenchmarkRow:
    grapheme: str
    phoneme: str
    homograph: str
    pronunciation: str
    dataset: str


def fetch_gold(dest: Path | str) -> Path:
    """Download the pinned SentenceBench.csv, verifying its sha256."""
    dest = Path(dest)
    if dest.exists() and hashlib.sha256(dest.read_bytes()).hexdigest() == SENTENCEBENCH_CSV_SHA256:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(SENTENCEBENCH_CSV_URL) as response:
        blob = response.read()
    got = hashlib.sha256(blob).hexdigest()
    if got != SENTENCEBENCH_CSV_SHA256:
        raise ValueError(f"sentencebench csv sha256 mismatch: {got}")
    dest.write_bytes(blob)
    return dest


def read_rows(path: Path | str) -> list[SentenceBenchRow]:
    """Read SentenceBench.csv into dataclasses (CSV order preserved)."""
    rows: list[SentenceBenchRow] = []
    with Path(path).open(encoding="utf-8", newline="") as fh:
        for rec in csv.DictReader(fh):
            rows.append(
                SentenceBenchRow(
                    dataset=(rec.get("dataset") or "").strip(),
                    grapheme=rec.get("grapheme") or "",
                    phoneme=rec.get("phoneme") or "",
                    homograph=rec.get("homograph word") or "",
                    pronunciation=rec.get("pronunciation") or "",
                )
            )
    return rows


def benchmark_rows(
    rows: list[SentenceBenchRow], limit: int = SENTENCEBENCH_ROWS
) -> list[BenchmarkRow]:
    """The notebook's `benchmark` list: mana-tts, commonvoice, homograph; [:400]."""
    ordered = [r for r in rows if r.dataset == "mana-tts"]
    ordered += [r for r in rows if r.dataset == "commonvoice"]
    ordered += [r for r in rows if r.dataset == "homograph"]
    out = [
        BenchmarkRow(
            grapheme=r.grapheme,
            phoneme=r.phoneme,
            homograph=r.homograph if r.dataset == "homograph" else "",
            pronunciation=r.pronunciation if r.dataset == "homograph" else "",
            dataset=r.dataset,
        )
        for r in ordered
    ]
    return out[:limit]


def apply_ge2pe_mapping(text: str) -> str:
    """The notebook's character map for GE2PE (repr-2) outputs."""
    return "".join(GE2PE_MAPPING.get(ch, ch) for ch in text)


def get_word_only_text(text: str) -> str:
    """Notebook `get_word_only_text`: non-word chars -> space, collapse, strip.

    Python's `\\w` is Unicode-aware, so Persian/Arabic letters stay; only the
    ASCII `?` survives among punctuation (kept explicitly by the class).
    """
    return _WS.sub(" ", _WORD_ONLY.sub(" ", text)).strip()


def clean_phoneme_text(text: str) -> str:
    """`get_word_only_text(text.replace('-', ''))` — ezafe hyphen glued on."""
    return get_word_only_text(text.replace("-", ""))


def lev(a: str, b: str) -> int:
    """Unit-cost Levenshtein edit distance over characters."""
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def row_per(prediction: str, gold_phoneme: str) -> float | None:
    """The notebook's per-row `jiwer.cer(pred_clean, gold_clean)` (0..1).

    Returns None where the notebook returns float('inf') (empty cleaned
    prediction or gold), which the caller drops from the mean. Verified
    equal to jiwer 4.0.0 `cer` on cleaned strings: `Strip` has already run
    in `get_word_only_text`, and `Levenshtein(a, b) / len(a)` over char
    lists includes internal spaces.
    """
    pred = clean_phoneme_text(prediction)
    gold = clean_phoneme_text(gold_phoneme)
    if not pred or not gold:
        return None
    return lev(pred, gold) / len(pred)


def per(predictions: list[str], bench: list[BenchmarkRow]) -> dict:
    """Mean per-sentence jiwer CER x 100, dropping empty cleaned rows."""
    if len(predictions) != len(bench):
        raise ValueError(f"predictions {len(predictions)} != benchmark {len(bench)}")
    scores: list[float] = []
    excluded = 0
    for pred, row in zip(predictions, bench, strict=True):
        value = row_per(pred, row.phoneme)
        if value is None:
            excluded += 1
        else:
            scores.append(value)
    mean = sum(scores) / len(scores) if scores else float("nan")
    return {
        "per_pct": round(mean * 100, 4),
        "n_scored": len(scores),
        "n_excluded_empty": excluded,
    }


def homograph_accuracy(predictions: list[str], bench: list[BenchmarkRow]) -> dict:
    """Notebook `get_homograph_performance`: pronunciation substring of output."""
    if len(predictions) != len(bench):
        raise ValueError(f"predictions {len(predictions)} != benchmark {len(bench)}")
    correct = total = 0
    for pred, row in zip(predictions, bench, strict=True):
        if row.homograph != "":
            total += 1
            if row.pronunciation in pred:
                correct += 1
    acc = correct / total * 100 if total else float("nan")
    return {
        "homograph_acc_pct": round(acc, 4),
        "homograph_correct": correct,
        "homograph_total": total,
    }


def score(predictions: list[str], bench: list[BenchmarkRow]) -> dict:
    """Full SentenceBench protocol verdict (PER + homograph accuracy)."""
    out: dict = {"n_rows": len(bench)}
    out.update(per(predictions, bench))
    out.update(homograph_accuracy(predictions, bench))
    return out


def restrict(
    predictions: list[str], bench: list[BenchmarkRow], indices: list[int]
) -> tuple[list[str], list[BenchmarkRow]]:
    """Select the rows at `indices` (order preserved) as aligned (predictions, bench)."""
    if len(predictions) != len(bench):
        raise ValueError(f"predictions {len(predictions)} != benchmark {len(bench)}")
    if any(not 0 <= i < len(bench) for i in indices):
        raise ValueError(f"subset indices out of range for {len(bench)} rows")
    return [predictions[i] for i in indices], [bench[i] for i in indices]


def score_subset(
    predictions: list[str], bench: list[BenchmarkRow], indices: list[int]
) -> dict:
    """SentenceBench protocol verdict over the row subset at `indices`.

    Row selection only: the protocol functions (`per`, `homograph_accuracy`)
    are the same ones `score` applies to the full benchmark.
    """
    sub_predictions, sub_bench = restrict(predictions, bench, indices)
    return score(sub_predictions, sub_bench)


def row_verdicts(predictions: list[str], bench: list[BenchmarkRow]) -> list[dict]:
    """Per-row scoring detail for the prediction file (index-aligned)."""
    rows = []
    for idx, (pred, row) in enumerate(zip(predictions, bench, strict=True)):
        value = row_per(pred, row.phoneme)
        rows.append(
            {
                "i": idx,
                "dataset": row.dataset,
                "grapheme": row.grapheme,
                "gold_phoneme": row.phoneme,
                "prediction": pred,
                "homograph": row.homograph,
                "pronunciation": row.pronunciation,
                "per_row": None if value is None else round(value, 6),
                "homograph_hit": bool(row.homograph != "" and row.pronunciation in pred),
            }
        )
    return rows


def verify_rows(rows: list[SentenceBenchRow]) -> dict:
    """Check the pinned dataset invariants (counts by subset)."""
    counts: dict[str, int] = {}
    for row in rows:
        counts[row.dataset] = counts.get(row.dataset, 0) + 1
    if len(rows) != SENTENCEBENCH_ROWS or counts != SENTENCEBENCH_SUBSETS:
        raise ValueError(
            f"sentencebench row counts drifted: total={len(rows)} subsets={counts}"
        )
    return counts
