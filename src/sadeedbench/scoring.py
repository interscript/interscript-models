"""Score predictions against SadeedDiac-25 gold under the campaign's
windowed DER-CE convention.

The convention (docs/paper-a.adoc section 3): every paragraph counts
(zero-skip), haraqat are projected before scoring, and the aggregate is
the Misraj evaluator's Total DER with case endings, reported in
percent. Predictions are whatever a model emitted for the full test
set — same order as the benchmark rows.

`per_item_counts` exposes the evaluator's per-paragraph raw counts
(numbers only), so any row subset of a scored prediction list can be
aggregated without re-running the evaluator or carrying corpus text.
"""

from __future__ import annotations

import warnings
from collections.abc import Iterable, Sequence
from typing import TypeVar

T = TypeVar("T")

COUNT_FIELDS = (
    "words",
    "letters",
    "nvw",
    "wer_total",
    "wer_morph",
    "der_total",
    "der_morph",
)


def score_predictions(preds: list[str], gts: list[str]) -> dict:
    """Aggregate DER-CE over aligned (pred, gt) paragraph pairs."""
    from sadeedbench.vendored_sadeed_evaluator import (
        ArabicDiacritizationEvaluator,
    )

    if len(preds) != len(gts):
        raise ValueError(f"preds/gts length mismatch: {len(preds)} vs {len(gts)}")
    _, _, total_der, _, _ = ArabicDiacritizationEvaluator.caculate_errors_on_sentences(
        preds, gts, gt_missing_diacritic_is_error=False
    )
    return {"der_ce": round(float(total_der), 4), "n": len(preds)}


def per_item_der(preds: list[str], gts: list[str]) -> list[float | None]:
    """Per-paragraph DER for paired bootstrap; None where the paragraph
    carries no scorable positions (ZeroDivisionError in the evaluator's
    single-item mode — the aggregate call skips those paragraphs)."""
    from sadeedbench.vendored_sadeed_evaluator import (
        ArabicDiacritizationEvaluator,
    )

    ders: list[float | None] = []
    for pred, gt in zip(preds, gts, strict=True):
        try:
            _, _, d, _, _ = (
                ArabicDiacritizationEvaluator.caculate_errors_on_sentences(
                    [pred], [gt], gt_missing_diacritic_is_error=False
                )
            )
            ders.append(float(d))
        except ZeroDivisionError:
            ders.append(None)
    return ders


def per_item_counts(preds: list[str], gts: list[str]) -> list[dict | None]:
    """Per-paragraph raw Misraj-evaluator counts for aligned (pred, gt).

    Each element is ``None`` where the evaluator skips the paragraph:
    a RuntimeError in its single-item path (word-count or word-letter
    mismatch between prediction and gold — the same error the aggregate
    call catches and counts as skipped) or a paragraph with no scorable
    positions (zero words or zero letters). The evaluator's warnings
    embed corpus text, so they are suppressed here: counts only ever
    leave this function.
    """
    from sadeedbench.vendored_sadeed_evaluator import (
        ArabicDiacritizationEvaluator,
    )

    counts: list[dict | None] = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for pred, gt in zip(preds, gts, strict=True):
            try:
                wc, lc, nvw, wtw, wmw, wtd, wmd = (
                    ArabicDiacritizationEvaluator.caculate_error_on_single_sentence(
                        pred.strip(), gt.strip(), gt_missing_diacritic_is_error=False
                    )
                )
            except RuntimeError:
                counts.append(None)
                continue
            if wc == 0 or lc == 0:
                counts.append(None)
                continue
            counts.append(
                {
                    "words": int(wc),
                    "letters": int(lc),
                    "nvw": int(nvw),
                    "wer_total": int(wtw),
                    "wer_morph": int(wmw),
                    "der_total": int(wtd),
                    "der_morph": int(wmd),
                }
            )
    return counts


def summarize_counts(counts: Iterable[dict | None]) -> dict:
    """Aggregate per-paragraph evaluator counts exactly as the Misraj
    aggregate call does (micro totals over scored paragraphs), with the
    skipped-paragraph count exposed."""
    items = list(counts)
    scored = [c for c in items if c is not None]
    words = sum(c["words"] for c in scored)
    letters = sum(c["letters"] for c in scored)
    totals = {field: sum(c[field] for c in scored) for field in COUNT_FIELDS}
    return {
        "n": len(items),
        "n_scored": len(scored),
        "n_skipped": len(items) - len(scored),
        "words": words,
        "letters": letters,
        "der_ce": round(totals["der_total"] / letters * 100, 4) if letters else 0.0,
        "der_morph": round(totals["der_morph"] / letters * 100, 4) if letters else 0.0,
        "wer_total": round(totals["wer_total"] / words * 100, 4) if words else 0.0,
        "wer_morph": round(totals["wer_morph"] / words * 100, 4) if words else 0.0,
        "nvwr": round(totals["nvw"] / words * 100, 4) if words else 0.0,
    }


def restrict(items: Sequence[T], indices: Sequence[int]) -> list[T]:
    """Select the elements at `indices` (order preserved)."""
    out: list[T] = []
    for index in indices:
        if not 0 <= index < len(items):
            raise ValueError(f"subset index {index} out of range for {len(items)} rows")
        out.append(items[index])
    return out


def score_detailed(preds: list[str], gts: list[str]) -> dict:
    """Full Misraj summary (Total/Morph DER and WER, NVW) over aligned pairs."""
    return summarize_counts(per_item_counts(preds, gts))


def score_subset(preds: list[str], gts: list[str], indices: Sequence[int]) -> dict:
    """Row-subset verdict reusing the full-set protocol functions.

    Row selection only: `per_item_counts` + `summarize_counts` are the
    same functions `score_detailed` applies to the full prediction list.
    """
    return summarize_counts(restrict(per_item_counts(preds, gts), indices))
