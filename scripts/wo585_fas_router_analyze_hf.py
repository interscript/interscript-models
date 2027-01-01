# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "numpy",
# ]
# ///
"""WO585 — Persian two-model register router prototype: fit + evaluation.

Consumes the per-row decode evidence written by
`scripts/wo585_fas_router_infer_hf.py` and produces the router prototype
verdict (issue #585):

1. Overlap-free eval subsets, reproduced from the portfolio-overlap
   audit (#612) normalization (fas strip U+064B-U+0652 + U+0670, NFC,
   whitespace collapse; 40-char stride-20 windows on the letter stream)
   against the two training corpora:
     poetry 3,497 vs crown train 445,869   -> 3,492 overlap-free
     poetry 3,497 vs poetry train 215,067  -> 3,496 overlap-free
     docs clean 7,621 vs crown train       -> 7,572 overlap-free
     docs clean 7,621 vs poetry train      -> 7,621 overlap-free
2. A deterministic input-only router trained on the two training corpora
   (register label only — no gold targets, no model outputs, no LLM
   teacher): a standardized linear logistic model over surface features.
   Variants:
     struct         punctuation / line-structure / length features only
     struct_ortho   struct + orthography-indicator features
     struct_lexicon struct + compact cue-fraction features (top-64
                    poetry-indicative and top-64 docs-indicative tokens)
     full           struct + ortho + compact cue fractions
     nb             struct + 7 token-log-odds score features (smoothed
                    train-corpus log-odds lexicon, count >= 30, clipped)
     nb_full        all of the above
   The primary variant is the highest train-heldout register accuracy
   (never tuned on the eval rows). All fitted coefficients,
   standardizations and cue lists go to router-model.json (baked into
   scripts/fas_router.py + scripts/fas_router_lexicon.json).
3. Evaluation on the pinned splits: crown-only, poetry-only, per-row
   oracle (upper bound), perfect split switch, and the router-selected
   system; per-row selection confusion and gain capture vs the oracle.

Inputs (bucket mounted at /ckpt):
  /ckpt/run-089-fas-poetry-eval/fas-poetry-eval.jsonl
  /ckpt/run-076-fas-diac-retrain/test.jsonl
  /ckpt/wo94-docs-instrument/docs-test-clean/docs-test-clean.jsonl
  /ckpt/run-076-fas-diac-retrain/train.jsonl
  /ckpt/run-098-fas-acquisition/ganjoor-vocalized/ganjoor-vocalized-0000[0-6]-of-00008.jsonl
  /ckpt/wo-585-fas-router/rows-metrics.jsonl

Outputs (counts/metrics/provenance only; no corpus text):
  /ckpt/wo-585-fas-router/router-verdict.json
  /ckpt/wo-585-fas-router/router-model.json
  /ckpt/wo-585-fas-router/eval-overlap-indices.json
  /ckpt/wo-585-fas-router/SHA256SUMS.txt
  /ckpt/wo-585-fas-router/ANALYZE_DONE

Usage (cpu-xl, detached):
  hf jobs uv run --flavor cpu-xl -d --timeout 4h -s HF_TOKEN \\
    -v hf://buckets/Interscript/isx-training:/ckpt:rw \\
    --name wo585-fas-router-analyze scripts/wo585_fas_router_analyze_hf.py
"""

from __future__ import annotations

import collections
import hashlib
import json
import math
import re
import time
import unicodedata
from pathlib import Path

import numpy as np

ROOT = Path("/ckpt")
OUT = ROOT / "wo-585-fas-router"

POETRY_PATH = ROOT / "run-089-fas-poetry-eval/fas-poetry-eval.jsonl"
POETRY_SHA = "94f318f688b556bea7cb6011570c6d64043bf8b38c939e218199426ad49b48e6"
POETRY_ROWS = 3497
DOCS_FULL_PATH = ROOT / "run-076-fas-diac-retrain/test.jsonl"
DOCS_FULL_SHA = "67513aa16ec142abde1df2d1782d548aa84f3841c171150b53a7ba82cb60b95f"
DOCS_FULL_ROWS = 9288
DOCS_CLEAN_PATH = ROOT / "wo94-docs-instrument/docs-test-clean/docs-test-clean.jsonl"
DOCS_CLEAN_SHA = "61f2b760d5fc5b89569998cc8a2627588495cbdd00d1521d916d61bcc8341dc9"
DOCS_CLEAN_ROWS = 7621

CROWN_TRAIN_PATH = ROOT / "run-076-fas-diac-retrain/train.jsonl"
CROWN_TRAIN_ROWS = 445869
POETRY_TRAIN_GLOB = (
    "run-098-fas-acquisition/ganjoor-vocalized/"
    "ganjoor-vocalized-0000{}-of-00008.jsonl"
)
POETRY_TRAIN_ROWS = 215067

# audit #612 expected overlap counts (clean subsets)
EXPECTED_CLEAN = {
    "poetry_vs_crown_train": {"rows": 3497, "exact_hit_rows": 5,
                              "window_hit_rows": 0, "overlap_free_rows": 3492},
    "poetry_vs_poetry_train": {"rows": 3497, "exact_hit_rows": 1,
                               "window_hit_rows": 0, "overlap_free_rows": 3496},
    "docs_clean_vs_crown_train": {"rows": 7621, "exact_hit_rows": 1,
                                  "window_hit_rows": 48,
                                  "overlap_free_rows": 7572},
    "docs_clean_vs_poetry_train": {"rows": 7621, "exact_hit_rows": 0,
                                   "window_hit_rows": 0,
                                   "overlap_free_rows": 7621},
}

FAS_MARKS = frozenset(chr(c) for c in range(0x064B, 0x0653)) | {"\u0670"}
_FAS_TABLE = str.maketrans("", "", "".join(sorted(FAS_MARKS)))
_NONLETTER_RE = re.compile(r"[\W\d_]+", re.UNICODE)
WINDOW = 40
STRIDE = 20

# ---------------------------------------------------------------------------
# Router features (pure functions of the input text only)
# ---------------------------------------------------------------------------

STRUCT_FEATURES = [
    "bias",
    "ends_dot",
    "has_dot",
    "ends_terminal",
    "has_comma",
    "has_question",
    "has_exclaim",
    "has_quote",
    "has_newline",
    "len_le_25",
    "len_le_35",
    "len_le_45",
    "len_le_60",
    "len_le_90",
    "words_le_5",
    "words_le_8",
    "words_le_12",
]
ORTHO_FEATURES = [
    "has_zwnj",
    "has_teh_marbuta",
    "has_alef_hamza",
    "has_yeh_arabic",
    "has_keheh_arabic",
    "has_heh",
    "has_heh_doachashmee",
]
LEX_FEATURES = ["cue_poetry_frac", "cue_docs_frac", "cue_diff"]
NB_FEATURES = [
    "nb_sum_norm",
    "nb_mean",
    "nb_pos_frac",
    "nb_neg_frac",
    "nb_min",
    "nb_max",
    "nb_strong_diff",
]
ALL_FEATURES = STRUCT_FEATURES + ORTHO_FEATURES + LEX_FEATURES + NB_FEATURES
VARIANTS = {
    "struct": STRUCT_FEATURES,
    "struct_ortho": STRUCT_FEATURES + ORTHO_FEATURES,
    "struct_lexicon": STRUCT_FEATURES + LEX_FEATURES,
    "full": STRUCT_FEATURES + ORTHO_FEATURES + LEX_FEATURES,
    "nb": STRUCT_FEATURES + NB_FEATURES,
    "nb_full": ALL_FEATURES,
}
TERMINAL_CHARS = ".!؟?:؛"
QUOTE_CHARS = "«»\""
ALEF_HAMZA = "أإآ"

LEXICON_TOP_K = 64
LEXICON_MIN_COUNT = 200
LOGODDS_MIN_COUNT = 30
LOGODDS_CLIP = 4.0


def build_logodds_lexicon(docs_srcs: list[str], poetry_srcs: list[str]
                          ) -> tuple[dict[str, float], list[str], list[str]]:
    """Train-corpus token log-odds (poetry vs docs) + compact cue lists.

    Token counts come from the two training corpora only (register label
    = corpus id). Weights are smoothed log-odds, clipped to
    +-LOGODDS_CLIP, for tokens with total count >= LOGODDS_MIN_COUNT.
    The cue lists are the top-64 tokens each side among tokens with
    count >= LEXICON_MIN_COUNT. Deterministic.
    """
    cp: collections.Counter[str] = collections.Counter()
    cd: collections.Counter[str] = collections.Counter()
    for s in docs_srcs:
        cd.update(s.strip().split())
    for s in poetry_srcs:
        cp.update(s.strip().split())
    vp, vd = sum(cp.values()), sum(cd.values())
    raw: dict[str, tuple[float, int]] = {}
    for tok in set(cp) | set(cd):
        total = cp[tok] + cd[tok]
        if total < LOGODDS_MIN_COUNT or len(tok) > 24:
            continue
        lo = math.log((cp[tok] + 1) / (vp + 1)) - math.log((cd[tok] + 1) / (vd + 1))
        raw[tok] = (max(-LOGODDS_CLIP, min(LOGODDS_CLIP, lo)), total)
    weights = {tok: round(w, 6) for tok, (w, _c) in raw.items()}
    scored = sorted(raw.items(), key=lambda kv: (-kv[1][0], kv[0]))
    poetry_cues = [tok for tok, (w, c) in scored
                   if w > 0 and c >= LEXICON_MIN_COUNT][:LEXICON_TOP_K]
    docs_cues = [tok for tok, (w, c) in reversed(scored)
                 if w < 0 and c >= LEXICON_MIN_COUNT][:LEXICON_TOP_K]
    return weights, poetry_cues, docs_cues


def nb_feature_values(tokens: list[str], logodds: dict[str, float]) -> list[float]:
    """The 7 token-log-odds score features for one row."""
    n = len(tokens)
    if not n:
        return [0.0] * len(NB_FEATURES)
    ws = [logodds.get(t, 0.0) for t in tokens]
    total = sum(ws)
    pos05 = neg05 = pos20 = neg20 = 0
    for w in ws:
        if w > 0.5:
            pos05 += 1
        elif w < -0.5:
            neg05 += 1
        if w > 2.0:
            pos20 += 1
        elif w < -2.0:
            neg20 += 1
    return [
        total / math.sqrt(n),
        total / n,
        pos05 / n,
        neg05 / n,
        min(ws),
        max(ws),
        (pos20 - neg20) / n,
    ]


def extract_all(text: str, poetry_cues: frozenset[str],
                docs_cues: frozenset[str],
                logodds: dict[str, float] | None = None) -> list[float]:
    lex = logodds or {}
    s = text.strip()
    n = len(s)
    tokens = s.split()
    w = len(tokens)
    pen = sum(1 for t in tokens if t in poetry_cues) / w if w else 0.0
    den = sum(1 for t in tokens if t in docs_cues) / w if w else 0.0
    nb = nb_feature_values(tokens, lex)
    vals = {
        "bias": 1.0,
        "ends_dot": 1.0 if s.endswith(".") else 0.0,
        "has_dot": 1.0 if "." in s else 0.0,
        "ends_terminal": 1.0 if (s and s[-1] in TERMINAL_CHARS) else 0.0,
        "has_comma": 1.0 if "،" in s else 0.0,
        "has_question": 1.0 if ("؟" in s or "?" in s) else 0.0,
        "has_exclaim": 1.0 if "!" in s else 0.0,
        "has_quote": 1.0 if any(c in s for c in QUOTE_CHARS) else 0.0,
        "has_newline": 1.0 if "\n" in s else 0.0,
        "len_le_25": 1.0 if n <= 25 else 0.0,
        "len_le_35": 1.0 if n <= 35 else 0.0,
        "len_le_45": 1.0 if n <= 45 else 0.0,
        "len_le_60": 1.0 if n <= 60 else 0.0,
        "len_le_90": 1.0 if n <= 90 else 0.0,
        "words_le_5": 1.0 if w <= 5 else 0.0,
        "words_le_8": 1.0 if w <= 8 else 0.0,
        "words_le_12": 1.0 if w <= 12 else 0.0,
        "has_zwnj": 1.0 if "\u200c" in s else 0.0,
        "has_teh_marbuta": 1.0 if "ة" in s else 0.0,
        "has_alef_hamza": 1.0 if any(c in s for c in ALEF_HAMZA) else 0.0,
        "has_yeh_arabic": 1.0 if "ي" in s else 0.0,
        "has_keheh_arabic": 1.0 if "ك" in s else 0.0,
        "has_heh": 1.0 if "ه" in s else 0.0,
        "has_heh_doachashmee": 1.0 if "ھ" in s else 0.0,
        "cue_poetry_frac": pen,
        "cue_docs_frac": den,
        "cue_diff": pen - den,
        "nb_sum_norm": nb[0],
        "nb_mean": nb[1],
        "nb_pos_frac": nb[2],
        "nb_neg_frac": nb[3],
        "nb_min": nb[4],
        "nb_max": nb[5],
        "nb_strong_diff": nb[6],
    }
    return [vals[name] for name in ALL_FEATURES]


def select_columns(rows: list[list[float]], names: list[str]) -> np.ndarray:
    idx = [ALL_FEATURES.index(name) for name in names]
    return np.array([[row[j] for j in idx] for row in rows], dtype=np.float64)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def log(msg: object) -> None:
    print("[wo585-an]", msg, flush=True)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_pairs(path: Path) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            s, t = (r.get("src") or "").strip(), (r.get("tgt") or "").strip()
            if s and t:
                rows.append((s, t))
    return rows


def load_srcs(path: Path) -> list[str]:
    out: list[str] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            s = r.get("src")
            if isinstance(s, str):
                out.append(s)
    return out


def strip_marks(text: str) -> str:
    return text.translate(_FAS_TABLE)


def normalize_row(text: str) -> tuple[str, str]:
    """Audit #612 row key + letter stream (verbatim normalization)."""
    stripped = strip_marks(text)
    s = unicodedata.normalize("NFC", stripped)
    key = " ".join(s.split())
    letter = " ".join(_NONLETTER_RE.sub(" ", s).split())
    return key, letter


def windows_of(letter: str) -> tuple[str, ...]:
    if len(letter) < WINDOW:
        return ()
    return tuple({letter[i:i + WINDOW] for i in range(0, len(letter) - WINDOW + 1, STRIDE)})


def verify_pins_and_load():
    got = sha256_file(POETRY_PATH)
    if got != POETRY_SHA:
        raise SystemExit(f"PIN FAIL: poetry sha {got}")
    poetry = load_pairs(POETRY_PATH)
    if len(poetry) != POETRY_ROWS:
        raise SystemExit(f"PIN FAIL: poetry rows {len(poetry)}")
    got = sha256_file(DOCS_FULL_PATH)
    if got != DOCS_FULL_SHA:
        raise SystemExit(f"PIN FAIL: docs full sha {got}")
    docs_full = load_pairs(DOCS_FULL_PATH)
    if len(docs_full) != DOCS_FULL_ROWS:
        raise SystemExit(f"PIN FAIL: docs full rows {len(docs_full)}")
    got = sha256_file(DOCS_CLEAN_PATH)
    if got != DOCS_CLEAN_SHA:
        raise SystemExit(f"PIN FAIL: docs clean sha {got}")
    docs_clean = load_pairs(DOCS_CLEAN_PATH)
    if len(docs_clean) != DOCS_CLEAN_ROWS:
        raise SystemExit(f"PIN FAIL: docs clean rows {len(docs_clean)}")
    log("pins ok")
    return poetry, docs_full, docs_clean


def load_rows_metrics(n: dict[str, int]) -> dict[str, dict[str, list[float]]]:
    data: dict[str, dict[str, list[float]]] = {
        split: {"cer_crown": [0.0] * rows, "cer_poetry": [0.0] * rows,
                "exact_crown": [0.0] * rows, "exact_poetry": [0.0] * rows}
        for split, rows in n.items()
    }
    seen = {split: [False] * rows for split, rows in n.items()}
    with (OUT / "rows-metrics.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            split, i = r["split"], int(r["i"])
            if split not in data or not (0 <= i < n[split]):
                raise SystemExit(f"rows-metrics: bad split/index {split}/{i}")
            data[split]["cer_crown"][i] = float(r["cer_crown"])
            data[split]["cer_poetry"][i] = float(r["cer_poetry"])
            data[split]["exact_crown"][i] = float(r["exact_crown"])
            data[split]["exact_poetry"][i] = float(r["exact_poetry"])
            seen[split][i] = True
    for split, flags in seen.items():
        if not all(flags):
            raise SystemExit(f"rows-metrics: missing rows in {split}")
    return data


# ---------------------------------------------------------------------------
# Overlap-free subset reproduction (#612 audit normalization)
# ---------------------------------------------------------------------------


def overlap_subset(eval_rows: list[tuple[str, str]], train_files: list[Path],
                   train_rows_expected: int) -> dict:
    """Return exact/window hit row indices + overlap-free indices.

    Streams the train files once, testing each train src's normalized key
    and windows against the eval-side candidates (low memory).
    """
    key_to_rows: dict[str, list[int]] = {}
    window_to_rows: dict[str, list[int]] = {}
    for i, (src, _tgt) in enumerate(eval_rows):
        key, letter = normalize_row(src)
        if key:
            key_to_rows.setdefault(key, []).append(i)
        for win in windows_of(letter):
            window_to_rows.setdefault(win, []).append(i)

    exact_rows: set[int] = set()
    window_rows: set[int] = set()
    train_count = 0
    for path in train_files:
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                r = json.loads(line)
                s = r.get("src")
                if not isinstance(s, str):
                    continue
                train_count += 1
                key, letter = normalize_row(s)
                if not key:
                    continue
                hits = key_to_rows.get(key)
                if hits:
                    exact_rows.update(hits)
                for win in windows_of(letter):
                    wh = window_to_rows.get(win)
                    if wh:
                        window_rows.update(wh)
    if train_count != train_rows_expected:
        raise SystemExit(
            f"train rows {train_count} != expected {train_rows_expected} "
            f"({[p.name for p in train_files]})"
        )
    n = len(eval_rows)
    free = [i for i in range(n) if i not in exact_rows and i not in window_rows]
    return {
        "rows": n,
        "train_rows": train_count,
        "exact_hit_rows": len(exact_rows),
        "window_hit_rows": len(window_rows),
        "overlap_free_rows": len(free),
        "exact_hit_indices": sorted(exact_rows),
        "window_hit_indices": sorted(window_rows),
        "overlap_free_indices": free,
    }


# ---------------------------------------------------------------------------
# Router fit (deterministic linear model on surface features)
# ---------------------------------------------------------------------------


def sigmoid(z: float) -> float:
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    ez = math.exp(z)
    return ez / (1.0 + ez)


def fit_variant(names: list[str], docs_rows: list[list[float]],
                poetry_rows: list[list[float]]) -> dict:
    """Fit a standardized L2 logistic classifier (poetry=1, docs=0).

    The sampled rows are split deterministically: every 10th row is held
    out for a register-accuracy check. No eval rows are used.
    """
    X_docs = select_columns(docs_rows, names)
    X_poem = select_columns(poetry_rows, names)
    X = np.vstack([X_docs, X_poem])
    y = np.array([0.0] * len(docs_rows) + [1.0] * len(poetry_rows),
                 dtype=np.float64)
    hold = np.zeros(len(y), dtype=bool)
    hold[::10] = True
    tr = ~hold
    Xtr, ytr = X[tr], y[tr]

    d = len(names)
    mu = Xtr[:, 1:].mean(axis=0)
    sd = Xtr[:, 1:].std(axis=0)
    sd[sd == 0] = 1.0

    def design(A: np.ndarray) -> np.ndarray:
        return np.concatenate(
            [np.ones((A.shape[0], 1)), (A[:, 1:] - mu) / sd], axis=1
        )

    Ztr = design(Xtr)
    w = np.zeros(d, dtype=np.float64)
    lr, l2, iters = 0.5, 1e-4, 400
    for _ in range(iters):
        p = 1.0 / (1.0 + np.exp(-np.clip(Ztr @ w, -30, 30)))
        grad = Ztr.T @ (p - ytr) / len(ytr)
        grad[1:] += l2 * w[1:]
        w -= lr * grad

    def predict(A: np.ndarray) -> np.ndarray:
        Z = design(A)
        return 1.0 / (1.0 + np.exp(-np.clip(Z @ w, -30, 30)))

    p_tr = predict(Xtr)
    p_ho = predict(X[hold])
    acc_tr = float(np.mean((p_tr >= 0.5) == (ytr == 1)))
    acc_ho = float(np.mean((p_ho >= 0.5) == (y[hold] == 1)))
    log(f"[fit] {len(names)} feats train_acc={acc_tr:.4f} "
        f"heldout_acc={acc_ho:.4f}")
    return {
        "features": names,
        "standardization": {
            "mean": [round(float(v), 8) for v in mu],
            "scale": [round(float(v), 8) for v in sd],
        },
        "weights": [round(float(v), 8) for v in w],
        "threshold": 0.5,
        "fit": {
            "algorithm": "L2 logistic regression (gradient descent, 400 iters, "
                         "lr 0.5, l2 1e-4), standardized non-bias features",
            "label": "1=poetry train corpus, 0=docs train corpus (register only)",
            "train_rows": int(tr.sum()),
            "heldout_rows": int(hold.sum()),
            "train_acc": round(acc_tr, 6),
            "heldout_acc": round(acc_ho, 6),
            "heldout": "every 10th sampled row",
        },
    }


def router_scores(model: dict, srcs: list[str],
                  poetry_cues: frozenset[str],
                  docs_cues: frozenset[str],
                  logodds: dict[str, float] | None = None) -> list[float]:
    lex = logodds or {}
    names = model["features"]
    mu = model["standardization"]["mean"]
    sd = model["standardization"]["scale"]
    w = model["weights"]
    pos = {name: i for i, name in enumerate(ALL_FEATURES)}
    idx = [pos[name] for name in names]
    out: list[float] = []
    for s in srcs:
        full = extract_all(s, poetry_cues, docs_cues, lex)
        z = w[0]
        for j in range(1, len(names)):
            z += w[j] * (full[idx[j]] - mu[j - 1]) / sd[j - 1]
        out.append(sigmoid(z))
    return out


def router_predict(model: dict, srcs: list[str],
                   poetry_cues: frozenset[str],
                   docs_cues: frozenset[str],
                   threshold: float | None = None,
                   logodds: dict[str, float] | None = None) -> list[bool]:
    th = float(model["threshold"]) if threshold is None else threshold
    return [p >= th for p in router_scores(model, srcs, poetry_cues,
                                           docs_cues, logodds)]


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------


def evaluate_selection(metrics: dict[str, list[float]], indices: list[int],
                       chosen_poetry: list[bool]) -> dict:
    """Score crown-only / poetry-only / oracle / the given selection."""
    cc = [metrics["cer_crown"][i] for i in indices]
    cp = [metrics["cer_poetry"][i] for i in indices]
    ec = [metrics["exact_crown"][i] for i in indices]
    ep = [metrics["exact_poetry"][i] for i in indices]
    n = len(indices)
    crown_mean = sum(cc) / n
    poetry_mean = sum(cp) / n
    best_cer = [min(a, b) for a, b in zip(cc, cp)]
    oracle_mean = sum(best_cer) / n
    oracle_poetry = [b < a for a, b in zip(cc, cp)]
    chosen_cer = [b if ch else a for a, b, ch in zip(cc, cp, chosen_poetry)]
    chosen_exact = [eb if ch else ea for ea, eb, ch in zip(ec, ep, chosen_poetry)]
    router_mean = sum(chosen_cer) / n
    router_exact = sum(chosen_exact) / n
    best_ok = []
    for a, b, ch in zip(cc, cp, chosen_poetry):
        best_ok.append(b <= a if ch else a <= b)
    tp = sum(1 for a, b, ch in zip(cc, cp, chosen_poetry) if ch and b < a)
    fp = sum(1 for a, b, ch in zip(cc, cp, chosen_poetry) if ch and a < b)
    tn = sum(1 for a, b, ch in zip(cc, cp, chosen_poetry) if not ch and a < b)
    fn = sum(1 for a, b, ch in zip(cc, cp, chosen_poetry) if not ch and b < a)
    ties = sum(1 for a, b in zip(cc, cp) if a == b)
    gain_crown_to_oracle = crown_mean - oracle_mean
    gain_crown_to_router = crown_mean - router_mean
    capture = (gain_crown_to_router / gain_crown_to_oracle
               if gain_crown_to_oracle > 1e-12 else None)
    return {
        "rows": n,
        "crown_only": {"cer_row_mean": round(crown_mean, 6),
                       "word_acc": round(sum(ec) / n, 6)},
        "poetry_only": {"cer_row_mean": round(poetry_mean, 6),
                        "word_acc": round(sum(ep) / n, 6)},
        "oracle_row_best": {
            "cer_row_mean": round(oracle_mean, 6),
            "word_acc": round(sum(max(a, b) for a, b in zip(ec, ep)) / n, 6),
            "poetry_better_rows": sum(oracle_poetry),
            "crown_better_rows": sum(1 for a, b in zip(cc, cp) if a < b),
            "ties": ties,
        },
        "router": {
            "cer_row_mean": round(router_mean, 6),
            "word_acc": round(router_exact, 6),
            "routed_to_poetry_rows": sum(chosen_poetry),
            "routed_to_poetry_rate": round(sum(chosen_poetry) / n, 6),
            "best_model_match_rate": round(sum(best_ok) / n, 6),
            "gain_vs_crown_cer": round(gain_crown_to_router, 6),
            "oracle_gain_cer": round(gain_crown_to_oracle, 6),
            "oracle_gain_captured": (round(capture, 6) if capture is not None
                                     else None),
            "confusion_vs_oracle": {
                "poetry_chosen_poetry_better": tp,
                "poetry_chosen_crown_better": fp,
                "crown_chosen_crown_better": tn,
                "crown_chosen_poetry_better": fn,
                "tie_rows_excluded": ties,
            },
        },
    }


def main() -> None:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    poetry, docs_full, docs_clean = verify_pins_and_load()

    rows_n = {"poetry": len(poetry), "docs_full": len(docs_full),
              "docs_clean": len(docs_clean)}
    metrics = load_rows_metrics(rows_n)
    log(f"rows-metrics loaded: {rows_n}")

    inf_verdict = json.loads((OUT / "infer-verdict.json").read_text(encoding="utf-8"))
    run077_path = OUT / "run077-check.json"
    run077 = (json.loads(run077_path.read_text(encoding="utf-8"))
              if run077_path.exists() else None)
    log(f"inference verdict loaded (raw all_reproduced="
        f"{inf_verdict.get('all_reproduced')}); run077 check="
        f"{'present' if run077 else 'absent'}")

    # ---- 1. overlap-free subsets (reproduce audit #612 counts) ----
    crown_train_files = [CROWN_TRAIN_PATH]
    poetry_train_files = [ROOT / POETRY_TRAIN_GLOB.format(i) for i in range(7)]
    ov = {}
    ov["poetry_vs_crown_train"] = overlap_subset(
        poetry, crown_train_files, CROWN_TRAIN_ROWS)
    ov["poetry_vs_poetry_train"] = overlap_subset(
        poetry, poetry_train_files, POETRY_TRAIN_ROWS)
    ov["docs_clean_vs_crown_train"] = overlap_subset(
        docs_clean, crown_train_files, CROWN_TRAIN_ROWS)
    ov["docs_clean_vs_poetry_train"] = overlap_subset(
        docs_clean, poetry_train_files, POETRY_TRAIN_ROWS)
    for key, exp in EXPECTED_CLEAN.items():
        got = ov[key]
        for field in ("rows", "exact_hit_rows", "window_hit_rows",
                      "overlap_free_rows"):
            if got[field] != exp[field]:
                raise SystemExit(
                    f"OVERLAP MISMATCH {key}.{field}: got {got[field]} "
                    f"!= audit {exp[field]}"
                )
        log(f"[overlap] {key}: exact={got['exact_hit_rows']} "
            f"window={got['window_hit_rows']} free={got['overlap_free_rows']}")
    (OUT / "eval-overlap-indices.json").write_text(
        json.dumps({
            "issue": "585",
            "method": "portfolio_overlap_audit.py #612 normalization (fas strip "
                      "U+064B-0652 + U+0670; NFC; whitespace collapse; 40-char "
                      "stride-20 windows on the letter stream)",
            "expected_from_audit": EXPECTED_CLEAN,
            "subsets": ov,
        }, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )

    # ---- 2. fit the router variants on the two training corpora ----
    log("loading train corpora src sides ...")
    docs_train_srcs = load_srcs(CROWN_TRAIN_PATH)
    if len(docs_train_srcs) != CROWN_TRAIN_ROWS:
        raise SystemExit(f"crown train rows {len(docs_train_srcs)}")
    poetry_train_srcs: list[str] = []
    for i in range(7):
        poetry_train_srcs.extend(load_srcs(ROOT / POETRY_TRAIN_GLOB.format(i)))
    if len(poetry_train_srcs) != POETRY_TRAIN_ROWS:
        raise SystemExit(f"poetry train rows {len(poetry_train_srcs)}")
    log(f"train corpora loaded: docs={len(docs_train_srcs)} "
        f"poetry={len(poetry_train_srcs)}")

    logodds, poetry_cue_list, docs_cue_list = build_logodds_lexicon(
        docs_train_srcs, poetry_train_srcs)
    poetry_cues = frozenset(poetry_cue_list)
    docs_cues = frozenset(docs_cue_list)
    log(f"[lexicon] logodds_tokens={len(logodds)} "
        f"poetry_cues={len(poetry_cue_list)} "
        f"docs_cues={len(docs_cue_list)}")

    # deterministic stride subsample for the fit (<= 60k rows per corpus)
    def sample(srcs: list[str], max_n: int = 60000) -> list[str]:
        step = max(1, len(srcs) // max_n)
        return srcs[::step][:max_n]

    docs_sample = sample(docs_train_srcs)
    poetry_sample = sample(poetry_train_srcs)
    docs_rows = [extract_all(s, poetry_cues, docs_cues, logodds)
                 for s in docs_sample]
    poetry_rows = [extract_all(s, poetry_cues, docs_cues, logodds)
                   for s in poetry_sample]
    log(f"[sample] docs={len(docs_rows)} poetry={len(poetry_rows)}")

    router_models: dict[str, dict] = {}
    for variant, names in VARIANTS.items():
        model = fit_variant(names, docs_rows, poetry_rows)
        model["fit"]["sample"] = {"docs": len(docs_rows),
                                  "poetry": len(poetry_rows)}
        router_models[variant] = model

    # primary = highest train-heldout register accuracy (ties: simpler)
    order = ["struct", "struct_ortho", "struct_lexicon", "full", "nb",
             "nb_full"]
    PRIMARY = max(order, key=lambda v: (router_models[v]["fit"]["heldout_acc"],
                                        -order.index(v)))
    log(f"[primary] {PRIMARY} "
        f"(heldout_acc={router_models[PRIMARY]['fit']['heldout_acc']:.4f})")

    (OUT / "router-model.json").write_text(
        json.dumps({
            "issue": "585",
            "status": "PROTOTYPE — owner-gated; not a shipped routing policy",
            "training_corpora": {
                "docs_crown_train": {"path": "run-076-fas-diac-retrain/train.jsonl",
                                     "rows": CROWN_TRAIN_ROWS},
                "poetry_ganjoor_train": {"path_glob": POETRY_TRAIN_GLOB,
                                         "shards": 7,
                                         "rows": POETRY_TRAIN_ROWS},
            },
            "input_label": "register only (no gold targets, no model outputs, "
                           "no LLM teacher)",
            "lexicon": {
                "rule": f"smoothed train log-odds clipped to +-{LOGODDS_CLIP}, "
                        f"tokens with total count >= {LOGODDS_MIN_COUNT}; cue "
                        f"lists top {LEXICON_TOP_K} each side at count >= "
                        f"{LEXICON_MIN_COUNT}",
                "poetry_cues": poetry_cue_list,
                "docs_cues": docs_cue_list,
                "logodds_weights": logodds,
            },
            "variants": router_models,
            "primary_variant": PRIMARY,
        }, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )

    # ---- 3. evaluate all variants on the pinned splits ----
    poetry_srcs = [s for s, _ in poetry]
    docs_clean_srcs = [s for s, _ in docs_clean]
    docs_full_srcs = [s for s, _ in docs_full]

    routes: dict[str, dict[str, list[bool]]] = {}
    for variant in VARIANTS:
        routes[variant] = {
            "poetry": router_predict(router_models[variant], poetry_srcs,
                                     poetry_cues, docs_cues, None, logodds),
            "docs_clean": router_predict(router_models[variant],
                                         docs_clean_srcs, poetry_cues,
                                         docs_cues, None, logodds),
            "docs_full": router_predict(router_models[variant],
                                        docs_full_srcs, poetry_cues,
                                        docs_cues, None, logodds),
        }
        for split in ("poetry", "docs_clean", "docs_full"):
            r = routes[variant][split]
            log(f"[route] {variant}/{split}: poetry-rate "
                f"{sum(r) / len(r):.4f} ({sum(r)}/{len(r)})")

    POETRY_CLEAN_CROWN = ov["poetry_vs_crown_train"]["overlap_free_indices"]
    POETRY_CLEAN_POETRY = ov["poetry_vs_poetry_train"]["overlap_free_indices"]
    DOCS_CLEAN_OVERLAPFREE = ov[
        "docs_clean_vs_crown_train"]["overlap_free_indices"]

    datasets = {
        "poetry": ("poetry", list(range(len(poetry))), "poetry"),
        "docs_clean": ("docs_clean", list(range(len(docs_clean))), "docs_clean"),
        "docs_full": ("docs_full", list(range(len(docs_full))), "docs_full"),
        "poetry_clean_vs_crown_train": ("poetry", POETRY_CLEAN_CROWN, "poetry"),
        "poetry_clean_vs_poetry_train": ("poetry", POETRY_CLEAN_POETRY, "poetry"),
        "docs_clean_overlap_free_vs_crown_train": (
            "docs_clean", DOCS_CLEAN_OVERLAPFREE, "docs_clean"),
    }

    results_by_variant: dict[str, dict[str, dict]] = {}
    for variant in order:
        results_by_variant[variant] = {}
        for ds, (msplit, indices, rsplit) in datasets.items():
            if variant != PRIMARY and ds not in (
                    "poetry", "docs_clean", "docs_full"):
                continue
            chosen = [routes[variant][rsplit][i] for i in indices]
            entry = {"metric_split": msplit, "router_variant": variant,
                     "rows": len(indices)}
            entry.update(evaluate_selection(metrics[msplit], indices, chosen))
            results_by_variant[variant][ds] = entry
            log(f"[eval-{variant}] {ds}: "
                f"crown={entry['crown_only']['cer_row_mean']} "
                f"poetry={entry['poetry_only']['cer_row_mean']} "
                f"oracle={entry['oracle_row_best']['cer_row_mean']} "
                f"router={entry['router']['cer_row_mean']} "
                f"capture={entry['router']['oracle_gain_captured']}")

    # pooled poetry + docs_clean per variant
    pooled_by_variant: dict[str, dict] = {}
    cc = metrics["poetry"]["cer_crown"] + metrics["docs_clean"]["cer_crown"]
    cp = metrics["poetry"]["cer_poetry"] + metrics["docs_clean"]["cer_poetry"]
    ec = metrics["poetry"]["exact_crown"] + metrics["docs_clean"]["exact_crown"]
    ep = metrics["poetry"]["exact_poetry"] + metrics["docs_clean"]["exact_poetry"]
    n_pool = len(cc)
    perfect_switch = (cp[:len(poetry)] + cc[len(poetry):])
    oracle = [min(a, b) for a, b in zip(cc, cp)]
    for variant in order:
        chosen = routes[variant]["poetry"] + routes[variant]["docs_clean"]
        sel = [b if ch else a for a, b, ch in zip(cc, cp, chosen)]
        sel_exact = [eb if ch else ea for ea, eb, ch in zip(ec, ep, chosen)]
        oracle_gain = sum(cc) - sum(oracle)
        pooled_by_variant[variant] = {
            "rows": n_pool,
            "poetry_rows": len(poetry),
            "docs_clean_rows": len(docs_clean),
            "crown_only": {"cer_row_mean": round(sum(cc) / n_pool, 6),
                           "word_acc": round(sum(ec) / n_pool, 6)},
            "poetry_only": {"cer_row_mean": round(sum(cp) / n_pool, 6),
                            "word_acc": round(sum(ep) / n_pool, 6)},
            "oracle_row_best": {
                "cer_row_mean": round(sum(oracle) / n_pool, 6),
                "poetry_better_rows": sum(1 for a, b in zip(cc, cp) if b < a),
                "crown_better_rows": sum(1 for a, b in zip(cc, cp) if a < b),
                "ties": sum(1 for a, b in zip(cc, cp) if a == b),
            },
            "perfect_split_switch": {
                "cer_row_mean": round(sum(perfect_switch) / n_pool, 6),
                "note": "poetry split -> specialist, docs split -> crown "
                        "(split oracle)",
            },
            "router": {
                "cer_row_mean": round(sum(sel) / n_pool, 6),
                "word_acc": round(sum(sel_exact) / n_pool, 6),
                "gain_vs_crown_cer": round((sum(cc) - sum(sel)) / n_pool, 6),
                "oracle_gain_cer": round(oracle_gain / n_pool, 6),
                "oracle_gain_captured": round(
                    (sum(cc) - sum(sel)) / oracle_gain, 6
                ) if oracle_gain > 1e-12 else None,
            },
        }
        log(f"[eval-pooled-{variant}] "
            f"crown={pooled_by_variant[variant]['crown_only']['cer_row_mean']} "
            f"poetry={pooled_by_variant[variant]['poetry_only']['cer_row_mean']} "
            f"oracle={pooled_by_variant[variant]['oracle_row_best']['cer_row_mean']} "
            f"router={pooled_by_variant[variant]['router']['cer_row_mean']} "
            f"perfect_split="
            f"{pooled_by_variant[variant]['perfect_split_switch']['cer_row_mean']}")

    # threshold operating-point sweep on the primary variant (prototype
    # sensitivity; the frozen model threshold stays model["threshold"])
    primary_scores = {
        "poetry": router_scores(router_models[PRIMARY], poetry_srcs,
                                poetry_cues, docs_cues, logodds),
        "docs_clean": router_scores(router_models[PRIMARY], docs_clean_srcs,
                                    poetry_cues, docs_cues, logodds),
    }
    sweep: list[dict] = []
    og = sum(cc) - sum(oracle)
    for th in (0.5, 0.7, 0.8, 0.9, 0.95, 0.98, 0.99):
        ch_po = [p >= th for p in primary_scores["poetry"]]
        ch_dc = [p >= th for p in primary_scores["docs_clean"]]
        po_cer = [b if ch else a for a, b, ch in zip(
            metrics["poetry"]["cer_crown"],
            metrics["poetry"]["cer_poetry"], ch_po)]
        dc_cer = [b if ch else a for a, b, ch in zip(
            metrics["docs_clean"]["cer_crown"],
            metrics["docs_clean"]["cer_poetry"], ch_dc)]
        pool_cer = po_cer + dc_cer
        sweep.append({
            "threshold": th,
            "poetry": {
                "cer_row_mean": round(sum(po_cer) / len(po_cer), 6),
                "routed_to_poetry_rows": sum(ch_po),
                "routed_to_poetry_rate": round(sum(ch_po) / len(ch_po), 6),
            },
            "docs_clean": {
                "cer_row_mean": round(sum(dc_cer) / len(dc_cer), 6),
                "routed_to_poetry_rows": sum(ch_dc),
                "routed_to_poetry_rate": round(sum(ch_dc) / len(ch_dc), 6),
            },
            "pooled": {
                "cer_row_mean": round(sum(pool_cer) / len(pool_cer), 6),
                "oracle_gain_captured": round(
                    (sum(cc) - sum(pool_cer)) / og, 6) if og > 1e-12 else None,
            },
        })
        log(f"[sweep] t={th}: poetry={sweep[-1]['poetry']['cer_row_mean']} "
            f"docs={sweep[-1]['docs_clean']['cer_row_mean']} "
            f"pooled={sweep[-1]['pooled']['cer_row_mean']}")

    m = inf_verdict["metrics"]

    def rec_check(measured: float, recorded: float, tol: float,
                  note: str | None = None) -> dict:
        delta = abs(measured - recorded)
        out = {
            "recorded": recorded,
            "measured": round(measured, 6),
            "abs_delta": round(delta, 8),
            "tolerance": tol,
            "reproduced": bool(delta <= tol),
        }
        if note:
            out["note"] = note
        return out

    checks: dict[str, dict] = {
        "specialist_poetry_gate": rec_check(
            m["poetry"]["poetry"]["cer_row_mean_raw"], 0.148401, 1e-6,
            "WO99 verdict.json poetry_gate.cer_row_mean"),
        "specialist_docs_clean": rec_check(
            m["docs_clean"]["poetry"]["cer_row_mean_raw"], 0.199303, 1e-6,
            "WO99 verdict.json docs_clean_informational.cer_row_mean"),
        "crown_docs_clean": rec_check(
            m["docs_clean"]["crown"]["cer_row_mean_raw"], 0.006527, 1e-5,
            "WO94 clean-instrument verdict (l4x1) 0.6527% -> 0.006527; "
            "a100-large rerun +0.0001pp bf16 tie-band drift"),
        "crown_docs_full_rounds_to_run078_verdict": {
            "recorded_verdict": 0.0063,
            "measured": round(m["docs_full"]["crown"]["cer_row_mean_raw"], 6),
            "reproduced": round(
                m["docs_full"]["crown"]["cer_row_mean_raw"], 4) == 0.0063,
            "note": "run-078-fas-diac-base/verdict.json cer 0.0063 (0.63%); "
                    "the WO66/WO94 historical 0.603% row belongs to "
                    "fas-diac-base-1.0 as released from run-077 (byt5-small)",
        },
        "crown_poetry_vs_historical_baseline": {
            "recorded_historical": 0.3367,
            "crown_run078_measured": round(
                m["poetry"]["crown"]["cer_row_mean_raw"], 6),
            "note": "0.3367 (WO66/WO99 baseline) is the historical "
                    "fas-diac-base-1.0 = run-077/best (byt5-small; WO47 "
                    "release commit 86c1a7a), not the shipped crown "
                    "fas-vocalized-base-1.0 = run-078/best (byt5-base; WO94 "
                    "metadata); the shipped crown's poetry-gate row is "
                    "measured here for the first time",
        },
    }
    if run077 is not None:
        r77 = run077["metrics"]
        checks["run077_poetry_reproduces_historical_baseline"] = rec_check(
            r77["poetry"]["cer_row_mean_raw"], 0.3367, 5e-4,
            "WO66 baseline 33.67%; run-077-fas-diac-epochs/best "
            "(fas-diac-base-1.0 as released WO47)")
        checks["run077_docs_rounds_to_historical_0_603pct"] = rec_check(
            r77["docs_full"]["cer_row_mean_raw"], 0.00603, 1e-4,
            "WO66 docs historical 0.603%; run-077 docs-full row")
        checks["run077_result"] = {
            "verdict_file": "run077-check.json",
            "sha256": sha256_file(run077_path),
            "model_safetensors_sha256":
                run077["model"]["model_safetensors_sha256"],
            "metrics": r77,
        }

    verdict = {
        "issue": "585",
        "campaign": "WO585 Persian two-model per-input router prototype",
        "status": "PROTOTYPE — owner-gated routing policy; no release/version",
        "inference_verdict": {
            "path": "infer-verdict.json",
            "sha256": sha256_file(OUT / "infer-verdict.json"),
            "metrics": inf_verdict["metrics"],
            "raw_all_reproduced": inf_verdict["all_reproduced"],
            "raw_notes": "the raw inference verdict gated on the two "
                         "pre-registered checks below with a too-strict "
                         "tolerance (crown docs-clean +0.0001pp) and on the "
                         "inherited WO66 baseline 0.3367 (historical run-077, "
                         "not the shipped run-078 crown); see "
                         "provenance_checks",
        },
        "provenance_checks": checks,
        "router": {
            "primary_variant": PRIMARY,
            "primary_selection": "highest train-heldout register accuracy "
                                 "(eval rows never used to pick the variant)",
            "variants": {
                v: {
                    "features": router_models[v]["features"],
                    "weights": router_models[v]["weights"],
                    "standardization": router_models[v]["standardization"],
                    "threshold": router_models[v]["threshold"],
                    "fit": router_models[v]["fit"],
                }
                for v in order
            },
            "lexicon": {
                "rule": f"smoothed train log-odds clipped to +-{LOGODDS_CLIP}, "
                        f"tokens with total count >= {LOGODDS_MIN_COUNT}; cue "
                        f"lists top {LEXICON_TOP_K} each side at count >= "
                        f"{LEXICON_MIN_COUNT}",
                "logodds_tokens": len(logodds),
                "poetry_cues": poetry_cue_list,
                "docs_cues": docs_cue_list,
                "logodds_weights_sha256": hashlib.sha256(
                    json.dumps(logodds, sort_keys=True,
                               separators=(",", ":")).encode()
                ).hexdigest(),
            },
            "input": "raw input text only (no gold, no model outputs, no LLM)",
            "training_corpora": {
                "docs_crown_train_rows": CROWN_TRAIN_ROWS,
                "poetry_ganjoor_train_rows": POETRY_TRAIN_ROWS,
            },
        },
        "overlap_free_subsets": {
            k: {kk: ov[k][kk] for kk in
                ("rows", "exact_hit_rows", "window_hit_rows",
                 "overlap_free_rows")}
            for k in ov
        },
        "results": results_by_variant[PRIMARY],
        "results_by_variant": results_by_variant,
        "pooled_poetry_plus_docs_clean": pooled_by_variant[PRIMARY],
        "pooled_by_variant": pooled_by_variant,
        "threshold_sweep_primary": sweep,
        "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "elapsed_s": round(time.time() - t0, 1),
    }
    (OUT / "router-verdict.json").write_text(
        json.dumps(verdict, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )

    names = ["router-verdict.json", "router-model.json",
             "eval-overlap-indices.json"]
    sums = [f"{sha256_file(OUT / n)}  {n}" for n in names]
    prev = OUT / "SHA256SUMS.txt"
    if prev.exists():
        for line in prev.read_text(encoding="utf-8").splitlines():
            if line.strip() and not any(line.endswith("  " + n) for n in names):
                sums.append(line)
    prev.write_text("\n".join(sums) + "\n", encoding="utf-8")
    (OUT / "ANALYZE_DONE").write_text("ok\n", encoding="utf-8")
    log(f"[done] elapsed={time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
