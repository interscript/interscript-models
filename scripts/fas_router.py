#!/usr/bin/env python3
"""Persian two-model register router — PROTOTYPE (issue #585).

Deterministic input-only router between the crown
`fas-vocalized-base-1.0` and the poetry specialist
`fas-vocalized-poetry-1.0`.

STATUS: PROTOTYPE — the routing policy is owner-approved (2027-01-01:
default-crown asymmetric threshold, t=0.98; alternative pooled-optimal
t=0.5 recorded) but this module ships no release, no version, and no
runtime or API integration. It freezes the primary router variant
measured in docs/RESULTS.md
(`#wo585-persian-two-model-per-input-router-prototype-20270101-issue-585`)
and TODO.sota/66 so the prototype result and the owner-approved policy
are reproducible.

Variant: `nb_full` (34 features; train-heldout register
accuracy 0.9779; fitted on the register labels of the
two training corpora only — crown docs train 445,869 rows vs Ganjoor
poetry train 215,067 rows — no gold targets, no model outputs, no LLM
teacher).
The router uses a frozen token log-odds lexicon derived from the two training
corpora only (register label; Ganjoor poetry train is CC BY-SA 3.0, crown docs
train CC0; weights + cue lists in `scripts/fas_router_lexicon.json`).

`score(text)` is the poetry probability. `route(text, policy=...)` returns
"poetry" when score >= the policy threshold else "crown"; the default
policy is the owner-approved `default-crown` (t=0.98); the recorded
alternative is `pooled-optimal` (t=0.5). Named policy records (threshold,
rationale, measured operating points) live in
`scripts/fas_router_policy.json`.

Command path (prototype; prints one JSON object per input text):

    python scripts/fas_router.py --policy default-crown "دل من در هوای توست"
    python scripts/fas_router.py --list-policies
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path

VARIANT = 'nb_full'
FEATURE_NAMES = [
    'bias', 'ends_dot', 'has_dot', 'ends_terminal',
    'has_comma', 'has_question', 'has_exclaim', 'has_quote',
    'has_newline', 'len_le_25', 'len_le_35', 'len_le_45',
    'len_le_60', 'len_le_90', 'words_le_5', 'words_le_8',
    'words_le_12', 'has_zwnj', 'has_teh_marbuta', 'has_alef_hamza',
    'has_yeh_arabic', 'has_keheh_arabic', 'has_heh', 'has_heh_doachashmee',
    'cue_poetry_frac', 'cue_docs_frac', 'cue_diff', 'nb_sum_norm',
    'nb_mean', 'nb_pos_frac', 'nb_neg_frac', 'nb_min',
    'nb_max', 'nb_strong_diff',
]
MEAN = [
    0.36414815, 0.37684259, 0.39853704, 0.17932407,
    0.02976852, 0.00794444, 0.01975926, 0.00033333,
    0.21967593, 0.58140741, 0.73851852, 0.87673148,
    0.94688889, 0.19321296, 0.67046296, 0.89403704,
    0.32202778, 0.02221296, 0.22807407, 0.00184259,
    0.00101852, 0.84107407, 1.852e-05, 0.00585658,
    0.0058143, 4.228e-05, -0.40507865, -0.14032976,
    0.33126919, 0.40361076, -2.20134769, 2.08049269,
    -0.04009874,
]
SCALE = [
    0.48119048, 0.48459494, 0.48959705, 0.38362345,
    0.16994809, 0.08877686, 0.13917195, 0.01825438,
    0.41402707, 0.49332832, 0.4394416, 0.32874518,
    0.22425504, 0.39481858, 0.47004508, 0.30779021,
    0.46725356, 0.14737553, 0.41959062, 0.04288587,
    0.03189798, 0.365607, 0.00430327, 0.02846067,
    0.02841935, 0.04105039, 4.75697259, 1.60200751,
    0.28331197, 0.32926749, 1.6798218, 1.7627611,
    0.40042501,
]
WEIGHTS = [
    -0.54789145, -0.18912822, -0.36039448, -0.32615275,
    -0.00091588, -0.08554061, -0.07709347, 0.19294802,
    0.07591025, -0.16730306, 0.60015674, 0.30447236,
    -0.12187885, -0.35811018, -0.28766818, 0.1859612,
    -0.06947048, 0.37635011, 0.31084575, 0.12463837,
    -0.10462321, -0.13150286, 0.23086999, 0.00565405,
    0.25241761, -0.05111546, 0.21039129, 1.10134876,
    0.94797164, 0.32932541, -0.69443133, 1.02570511,
    1.30795131, 0.92303951,
]

NB_FEATURE_NAMES = [
    'nb_sum_norm', 'nb_mean', 'nb_pos_frac', 'nb_neg_frac',
    'nb_min', 'nb_max', 'nb_strong_diff',
]

_LEXICON_PATH = Path(__file__).with_name("fas_router_lexicon.json")
with _LEXICON_PATH.open(encoding="utf-8") as _fh:
    _LEXICON = json.load(_fh)
LEXICON_WEIGHTS: dict[str, float] = _LEXICON["weights"]
POETRY_CUES = frozenset(_LEXICON["poetry_cues"])
DOCS_CUES = frozenset(_LEXICON["docs_cues"])


@dataclass(frozen=True)
class RouterPolicy:
    """One named per-input routing policy (route to poetry iff score >= threshold)."""

    name: str
    threshold: float
    kind: str
    summary: str
    why: str
    evidence: dict


_POLICY_PATH = Path(__file__).with_name("fas_router_policy.json")
with _POLICY_PATH.open(encoding="utf-8") as _fh:
    POLICY_RECORD = json.load(_fh)

POLICIES: dict[str, RouterPolicy] = {
    name: RouterPolicy(
        name=name,
        threshold=float(spec["threshold"]),
        kind=spec["kind"],
        summary=spec["summary"],
        why=spec["why"],
        evidence=spec["evidence"],
    )
    for name, spec in POLICY_RECORD["policies"].items()
}
DEFAULT_POLICY: str = POLICY_RECORD["default_policy"]
# Original frozen prototype threshold (the pooled-optimal operating point).
# `route()` defaults to the owner-approved `default-crown` policy; this
# constant stays as the t=0.5 pooled-optimal boundary of record.
THRESHOLD = POLICIES["pooled-optimal"].threshold

TERMINAL_CHARS = ".!؟?:؛"
QUOTE_CHARS = "«»\""
ALEF_HAMZA = "أإآ"


def extract_features(text: str) -> list[float]:
    """Return the frozen feature vector for one input text (bias first)."""
    s = text.strip()
    n = len(s)
    tokens = s.split()
    w = len(tokens)
    values = {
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
        "cue_poetry_frac": (sum(1 for t in tokens if t in POETRY_CUES) / w) if w else 0.0,
        "cue_docs_frac": (sum(1 for t in tokens if t in DOCS_CUES) / w) if w else 0.0,
        "cue_diff": ((sum(1 for t in tokens if t in POETRY_CUES) / w) if w else 0.0)
        - ((sum(1 for t in tokens if t in DOCS_CUES) / w) if w else 0.0),
    }
    nb = _nb_feature_values(tokens, LEXICON_WEIGHTS)
    values.update(dict(zip(NB_FEATURE_NAMES, nb, strict=True)))
    return [values[name] for name in FEATURE_NAMES]


def _nb_feature_values(tokens: list[str], logodds: dict[str, float]) -> list[float]:
    """Token-log-odds score features (the 7 NB features of the fit)."""
    n = len(tokens)
    if not n:
        return [0.0] * len(NB_FEATURE_NAMES)
    ws = [logodds.get(t, 0.0) for t in tokens]
    total = sum(ws)
    pos05 = neg05 = pos20 = neg20 = 0
    for v in ws:
        if v > 0.5:
            pos05 += 1
        elif v < -0.5:
            neg05 += 1
        if v > 2.0:
            pos20 += 1
        elif v < -2.0:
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


def _sigmoid(z: float) -> float:
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    ez = math.exp(z)
    return ez / (1.0 + ez)


def score(text: str) -> float:
    """Poetry-specialist probability for one input text."""
    x = extract_features(text)
    z = WEIGHTS[0]
    for j in range(1, len(FEATURE_NAMES)):
        z += WEIGHTS[j] * (x[j] - MEAN[j - 1]) / SCALE[j - 1]
    return _sigmoid(z)


def route(text: str, policy: str | RouterPolicy | None = None) -> str:
    """Return "poetry" or "crown" for one input text.

    `policy=None` applies the owner-approved `default-crown` policy
    (`DEFAULT_POLICY`, t=0.98); `"pooled-optimal"` is the recorded
    alternative (t=0.5); a `RouterPolicy` applies a custom threshold.
    """
    p = get_policy(policy)
    return "poetry" if score(text) >= p.threshold else "crown"


def get_policy(policy: str | RouterPolicy | None = None) -> RouterPolicy:
    """Resolve a policy name (or pass a RouterPolicy through)."""
    if policy is None:
        policy = DEFAULT_POLICY
    if isinstance(policy, RouterPolicy):
        return policy
    if isinstance(policy, str) and policy in POLICIES:
        return POLICIES[policy]
    raise KeyError(
        f"unknown routing policy {policy!r}; known policies: {sorted(POLICIES)}"
    )


def route_batch(texts: list[str],
                policy: str | RouterPolicy | None = None) -> list[str]:
    """Route a batch of input texts under one named policy."""
    p = get_policy(policy)
    return ["poetry" if score(t) >= p.threshold else "crown" for t in texts]


def evaluate_decision(text: str,
                      policy: str | RouterPolicy | None = None) -> dict:
    """Return the score, resolved policy, threshold, and routing decision."""
    p = get_policy(policy)
    s = score(text)
    return {
        "policy": p.name,
        "threshold": p.threshold,
        "score": round(s, 6),
        "route": "poetry" if s >= p.threshold else "crown",
    }


def main(argv: list[str] | None = None) -> int:
    """Prototype command path: print one JSON decision per input text."""
    parser = argparse.ArgumentParser(
        description="Persian two-model register router (PROTOTYPE, issue #585)"
    )
    parser.add_argument("text", nargs="*", help="input text(s) to route")
    parser.add_argument("--policy", default=DEFAULT_POLICY,
                        help=f"routing policy name (default: {DEFAULT_POLICY})")
    parser.add_argument("--list-policies", action="store_true",
                        help="print the named policies and exit")
    args = parser.parse_args(argv)
    if args.list_policies:
        print(json.dumps([
            {"name": p.name, "threshold": p.threshold, "kind": p.kind,
             "summary": p.summary, "evidence": p.evidence}
            for p in POLICIES.values()
        ], ensure_ascii=False, indent=1))
        return 0
    if not args.text:
        parser.error("provide at least one input text (or --list-policies)")
    for text in args.text:
        print(json.dumps(evaluate_decision(text, args.policy),
                         ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

