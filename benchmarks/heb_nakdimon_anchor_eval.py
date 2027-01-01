"""WO70 B9 (#634): open external Hebrew diacritization anchors on the
Nakdimon protocol.

Runs a pinned open-weight external Hebrew diacritizer over the Nakdimon
test set (110 documents, 11 sources, 20,474 Hebrew tokens; Gershuni &
Pinter, Findings of NAACL 2022) and scores the predictions with the
validated DEC / CHA / WOR / VOC harness (`src/harness/nakdimon.py`).

Anchor: ``dictabert-menaked``
----------------------------
dicta-il/dictabert-large-char-menaked (CC BY 4.0), pinned to Hugging Face
revision ``4dfc20b94565d7868e1c8c00bf039d38c071a062``: char-level
BERT-large (24 layers, hidden 1024, 16 heads, 2048 positions) fine-tuned
for Hebrew nikud. Per letter it predicts one of 29 nikud classes (none,
dagesh, the niqqud marks, dagesh+mark, qamats qatan, dagesh+qamats
qatan, or ``<MAT_LECT>``) plus a shin/sin dot for ש. Inference runs
through the model repository's own ``BertForDiacritization.predict``
remote code (``transformers`` ``trust_remote_code``); the forward pass
and the per-character decoding loop are not reimplemented.

Pre/post-processing — the model's documented pipeline and its ambiguity
-----------------------------------------------------------------------
* **Input.** ``predict`` strips niqqud with the model repository's own
  regex ``[\\u05B0-\\u05BD\\u05C1\\u05C2\\u05C7]`` (``remove_nikkud``)
  before tokenizing. The protocol input is the undotted skeleton
  (``nakdimon.strip_marks``). On the pinned Nakdimon gold the two are
  identical (the gold carries no U+05BA/U+05BD/U+05BE/U+05BF/U+05C7);
  this is asserted per document. The tokenizer is char-level (1 token
  per character) and the model asserts ``len(sentence) + 2 <= 2048``
  (``model_max_length`` incl. [CLS]/[SEP]). Documents longer than the
  budget are cut at word boundaries into windows of at most
  ``WINDOW_CHARS`` skeleton characters and the per-window predictions
  are stitched back with the original separators.
* **Output — matres lectionis.** ``predict`` takes
  ``mark_matres_lectionis``. With the documented default (``None``)
  every letter predicted ``<MAT_LECT>`` (only א/ו/י) is *deleted* from
  the output ("removes all matres lectionis", model card); passing a
  marker string keeps the letter and appends the marker (card example:
  ``'*'``). Two variants are evaluated:

    - ``keep-matres`` (primary): ``mark_matres_lectionis=''`` — the
      documented keep-the-letter code path with the empty display
      marker, i.e. the card's ``'*'`` output with the visual marker
      stripped. Every base letter is preserved and matres lectionis
      stay unmarked, matching what the Nakdimon gold records; the
      positional DEC/CHA/WOR/VOC zip compares identical skeletons.
    - ``card-default`` (sensitivity): ``mark_matres_lectionis=None``,
      the card's default call. Matres letters are deleted, so the
      output is not skeleton-preserving; the as-emitted positional
      score is reported with the count of altered documents and the
      metrics on the aligned (skeleton-preserving) subset.
* **Output — qamats qatan (U+05C7).** The model's 29 ``nikud_classes``
  include qamats qatan (``\\u05c7`` and dagesh+qamats-qatan), so it can
  emit U+05C7. The pinned Nakdimon gold never contains U+05C7 (the v1
  inventory types qamats qatan as plain qamats U+05B8), and the
  Nakdimon reference parser consumes only U+05B0..U+05BB / U+05BC /
  U+05C1 / U+05C2 as marks, so a predicted U+05C7 becomes a standalone
  item and shifts the positional zip for the rest of the document.
  The reference repository's documented treatment for comparing v2
  output against v1-era gold is to fold qamats qatan onto qamats
  (``DESIGN.md`` §4; ``metrics.py`` ``NIQQUD_FOLD``). Both numbers are
  recorded: ``metrics`` is the literal as-emitted score; ``qq_folded``
  is the score after rewriting the prediction's U+05C7 to U+05B8 (a
  derived ``<stem>.qqfold.preds.jsonl`` is written when the model
  emitted any U+05C7). ``qq_folded`` is the fair protocol-matched row.

Usage:
  python benchmarks/heb_nakdimon_anchor_eval.py \\
      --anchor dictabert-menaked --variant keep-matres \\
      --model-dir /tmp/dictabert-large-char-menaked \\
      --gold-dir ~/.cache/heb-nakdimon-gold \\
      --out preds.jsonl --provenance prov.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

import harness.nakdimon as nakdimon  # noqa: E402

# --- pinned anchor -----------------------------------------------------------

DICTABERT_MODEL_ID = "dicta-il/dictabert-large-char-menaked"
DICTABERT_REVISION = "4dfc20b94565d7868e1c8c00bf039d38c071a062"
DICTABERT_LICENSE = "CC BY 4.0 (dicta-il)"
DICTABERT_MODEL_MAX_LENGTH = 2048
DICTABERT_WINDOW_CHARS = 2040  # <= 2048 minus [CLS]/[SEP]; 1 token per char
DICTABERT_FILES = {
    "BertForDiacritization.py": "ce6b896b37aca294291bda0931f9d2ee0cfd8e8dbbd27637224f3604d06a5bb6",
    "config.json": "296542de4279f3c252a9566bc78b5182162c5677bfdc26a50cfbb230c7d9f5f0",
    "model.safetensors": "c2927643c61f408c7d5ff1652b605b322ed896fa07ded344bd508a02b76bf50e",
    "special_tokens_map.json": "5d5b662e421ea9fac075174bb0688ee0d9431699900b90662acd44b2a350503a",
    "tokenizer.json": "8e62e3b46c924e14fc32c749ef8944c311411ce9c4dc01c5b606953a169140ba",
    "tokenizer_config.json": "d742c6b550860659466c889e0983fe808e29c49511f8442f915c4c511859ff92",
    "vocab.txt": "a0da54b6930c826ba75e41c256181cd53164ab4fd4bfeedca06f75d8d75f9209",
}
DICTABERT_MODEL_SIZE = 1222010788

ANCHORS = {"dictabert-menaked": DICTABERT_MODEL_ID}
VARIANTS = ("keep-matres", "card-default")
# mark_matres_lectionis values passed to BertForDiacritization.predict:
#   keep-matres   ""   -> keep the letter, empty display marker
#   card-default  None -> the model card's default: delete matres letters
VARIANT_MARKERS = {"keep-matres": "", "card-default": None}

# The model repository's own remove_nikkud regex (BertForDiacritization.py).
_MODEL_NIKKUD_RE = re.compile(r"[\u05B0-\u05BD\u05C1\u05C2\u05C7]")

QAMATS = "\u05b8"
QAMATS_QATAN = "\u05c7"


def qq_fold(text: str) -> str:
    """Fold qamats qatan (U+05C7) onto plain qamats (U+05B8).

    This is the Nakdimon reference repository's documented comparison
    transform for v2-inventory output against v1-era gold (DESIGN.md §4
    "Inventories and qamats qatan"; metrics.py ``NIQQUD_FOLD`` /
    ``Document(fold=True)``): the pinned gold types qamats qatan as plain
    qamats and contains no U+05C7, and the reference positional parser
    does not consume U+05C7 as a niqqud mark.
    """
    return text.replace(QAMATS_QATAN, QAMATS)


def qq_report(pairs: list[tuple[nakdimon.GoldDoc, str]]) -> dict:
    """Count predicted qamats qatan (U+05C7) marks across documents."""
    per_doc = [pred.count(QAMATS_QATAN) for _doc, pred in pairs]
    return {
        "docs": len(per_doc),
        "docs_with_qamats_qatan": sum(1 for c in per_doc if c),
        "qamats_qatan_marks": sum(per_doc),
    }


def qqfold_path(out: Path) -> Path:
    """Derived qq-folded predictions path: `<stem>.qqfold.preds.jsonl`."""
    if out.name.endswith(".preds.jsonl"):
        return out.with_name(out.name[: -len(".preds.jsonl")] + ".qqfold.preds.jsonl")
    return out.with_name(out.stem + ".qqfold" + out.suffix)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_model_dir(model_dir: Path) -> dict[str, str]:
    """Check every pinned file in `model_dir` against its sha256."""
    got: dict[str, str] = {}
    for name, expected in DICTABERT_FILES.items():
        path = model_dir / name
        if not path.is_file():
            raise SystemExit(f"missing pinned model file: {path}")
        digest = sha256_file(path)
        if digest != expected:
            raise SystemExit(f"model file sha256 mismatch: {name}: {digest} != {expected}")
        got[name] = digest
    if (model_dir / "model.safetensors").stat().st_size != DICTABERT_MODEL_SIZE:
        raise SystemExit("model.safetensors size mismatch")
    return got


# --- pure pipeline helpers (no torch / transformers) -------------------------


def remove_nikkud(text: str) -> str:
    """Port of the model repository's `remove_nikkud` (input preprocessing)."""
    return _MODEL_NIKKUD_RE.sub("", text)


def plan_document(doc: nakdimon.GoldDoc, budget: int = DICTABERT_WINDOW_CHARS) -> tuple[str, list[tuple[int, int]]]:
    """Return (input skeleton, word-boundary window spans) for one gold doc."""
    text = doc.text.strip()
    skeleton = nakdimon.strip_marks(text)
    if remove_nikkud(text) != skeleton:
        raise SystemExit("gold carries marks outside the model's remove_nikkud set")
    return skeleton, window_spans(skeleton, budget)


def window_spans(skeleton: str, budget: int = DICTABERT_WINDOW_CHARS) -> list[tuple[int, int]]:
    """Greedy whitespace-boundary windows of <= `budget` characters.

    Spans are half-open `[start, end)` over `skeleton`; each starts and
    ends on a non-whitespace character, so the text between two spans is
    exactly the original separator. A single word longer than `budget`
    raises (never split a word).
    """
    if budget <= 0:
        raise ValueError("budget must be positive")
    spans: list[tuple[int, int]] = []
    start: int | None = None
    end = 0
    for match in re.finditer(r"\S+", skeleton):
        s, e = match.start(), match.end()
        if e - s > budget:
            raise ValueError(f"word of {e - s} chars exceeds the {budget}-char budget")
        if start is None:
            start, end = s, e
        elif e - start <= budget:
            end = e
        else:
            spans.append((start, end))
            start, end = s, e
    if start is not None:
        spans.append((start, end))
    return spans


def stitch(skeleton: str, spans: list[tuple[int, int]], preds: list[str]) -> str:
    """Rejoin per-window predictions with the skeleton's original separators."""
    if len(spans) != len(preds):
        raise ValueError("span/prediction count mismatch")
    out: list[str] = []
    cursor = 0
    for (start, end), pred in zip(spans, preds, strict=True):
        out.append(skeleton[cursor:start])
        out.append(pred)
        cursor = end
    out.append(skeleton[cursor:])
    return "".join(out)


def skeleton_stats(pred: str, skeleton: str) -> dict:
    """Does the prediction keep the base-letter stream? Counts only."""
    pred_skeleton = remove_nikkud(pred)
    delta = len(pred_skeleton) - len(skeleton)
    return {
        "preserved": pred_skeleton == skeleton,
        "length_delta": delta,
        "deleted_chars": max(0, -delta) if pred_skeleton != skeleton else 0,
        "inserted_chars": max(0, delta) if pred_skeleton != skeleton else 0,
    }


# --- model loading / prediction (needs torch + transformers) -----------------


def load_dictabert(model_dir: Path):
    import torch
    from transformers import AutoModel, AutoTokenizer

    try:
        torch.set_num_threads(int(os.environ.get("TORCH_THREADS", os.cpu_count() or 1)))
    except Exception:  # pragma: no cover - best effort
        pass
    tokenizer = AutoTokenizer.from_pretrained(str(model_dir))
    model = AutoModel.from_pretrained(str(model_dir), trust_remote_code=True)
    model.eval()
    if torch.cuda.is_available():
        model.to("cuda")
    return tokenizer, model


def predict_variant(
    model,
    tokenizer,
    docs: list[nakdimon.GoldDoc],
    *,
    variant: str,
    budget: int = DICTABERT_WINDOW_CHARS,
    log=None,
) -> tuple[list[tuple[nakdimon.GoldDoc, str]], int]:
    """Decode every document under one `variant`; returns (pairs, n_windows)."""
    if variant not in VARIANT_MARKERS:
        raise ValueError(f"unknown variant: {variant}")
    import torch

    marker = VARIANT_MARKERS[variant]
    max_len = DICTABERT_MODEL_MAX_LENGTH
    pairs: list[tuple[nakdimon.GoldDoc, str]] = []
    n_windows = 0
    for doc in docs:
        skeleton, spans = plan_document(doc, budget)
        preds: list[str] = []
        for start, end in spans:
            window = skeleton[start:end]
            if len(window) + 2 > max_len:
                raise ValueError(f"window of {len(window)} chars exceeds {max_len} - 2")
            # `predict` does not wrap its forward in no_grad; do it here so
            # activation graphs are not retained on the CPU run.
            with torch.no_grad():
                out = model.predict([window], tokenizer, mark_matres_lectionis=marker)
            if len(out) != 1:
                raise RuntimeError("predict returned an unexpected batch size")
            preds.append(out[0])
            n_windows += 1
        pairs.append((doc, stitch(skeleton, spans, preds)))
        if log is not None:
            log(f"doc {doc.source}/{doc.name}: {len(spans)} window(s)")
    return pairs, n_windows


# --- scoring -----------------------------------------------------------------


def score_pairs(pairs: list[tuple[nakdimon.GoldDoc, str]]) -> dict[str, float]:
    scored = [(doc.source, nakdimon.score_texts(pred, doc.text)) for doc, pred in pairs]
    return nakdimon.macro_average(scored)


def per_source_metrics(pairs: list[tuple[nakdimon.GoldDoc, str]]) -> dict[str, dict[str, float]]:
    by_source: dict[str, list[dict[str, float]]] = defaultdict(list)
    for doc, pred in pairs:
        by_source[doc.source].append(nakdimon.score_texts(pred, doc.text))
    return {
        source: {
            k: round(sum(d[k] for d in rows) / len(rows) * 100, 4)
            for k in ("dec", "cha", "wor", "voc")
        }
        for source, rows in sorted(by_source.items())
    }


def skeleton_report(pairs: list[tuple[nakdimon.GoldDoc, str]]) -> dict:
    """Aggregate skeleton-preservation counts across scored documents."""
    stats = []
    for doc, pred in pairs:
        stats.append(skeleton_stats(pred, nakdimon.strip_marks(doc.text.strip())))
    return {
        "docs": len(stats),
        "docs_preserved": sum(1 for s in stats if s["preserved"]),
        "docs_altered": sum(1 for s in stats if not s["preserved"]),
        "deleted_chars": sum(s["deleted_chars"] for s in stats),
        "inserted_chars": sum(s["inserted_chars"] for s in stats),
    }


def aligned_subset_report(pairs: list[tuple[nakdimon.GoldDoc, str]]) -> dict:
    """Metrics on the skeleton-preserving documents only (macro over sources)."""
    aligned = [
        (doc, pred)
        for doc, pred in pairs
        if skeleton_stats(pred, nakdimon.strip_marks(doc.text.strip()))["preserved"]
    ]
    if not aligned:
        return {"docs": 0, "sources": 0, "metrics": None}
    return {
        "docs": len(aligned),
        "sources": len({doc.source for doc, _ in aligned}),
        "metrics": {k: round(v * 100, 4) for k, v in score_pairs(aligned).items()},
    }


def write_predictions(path: Path, pairs: list[tuple[nakdimon.GoldDoc, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for doc, pred in pairs:
            fh.write(
                json.dumps(
                    {"source": doc.source, "name": doc.name, "text": pred},
                    ensure_ascii=False,
                )
                + "\n"
            )


# --- CLI ---------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--anchor", choices=tuple(ANCHORS), required=True)
    parser.add_argument("--variant", choices=VARIANTS, default="keep-matres")
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--gold-dir", type=Path, default=None)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--provenance", type=Path, default=None)
    parser.add_argument("--window-chars", type=int, default=DICTABERT_WINDOW_CHARS)
    parser.add_argument("--limit", type=int, default=0, help="score only the first N docs (smoke)")
    args = parser.parse_args(argv)

    gold_dir = (
        args.gold_dir if args.gold_dir is not None else Path.home() / ".cache" / "heb-nakdimon-gold"
    )
    if not (gold_dir / ".gold-verified").exists():
        t0 = time.time()
        nakdimon.fetch_gold(gold_dir)
        print(f"[gold] fetched+verified in {time.time() - t0:.1f}s", flush=True)
    nakdimon.verify_gold_manifest(gold_dir)
    docs = nakdimon.load_gold(gold_dir)
    if args.limit:
        docs = docs[: args.limit]

    files = verify_model_dir(args.model_dir)

    provenance = {
        "protocol": "nakdimon-dec-cha-wor-voc",
        "protocol_source": nakdimon.NAKDIMON_REPO,
        "protocol_commit": nakdimon.NAKDIMON_COMMIT,
        "protocol_license": nakdimon.NAKDIMON_LICENSE,
        "gold_manifest_sha256": nakdimon.GOLD_MANIFEST_SHA256,
        "gold_docs": len(docs),
        "anchor": args.anchor,
        "model_id": ANCHORS[args.anchor],
        "model_revision": DICTABERT_REVISION,
        "model_license": DICTABERT_LICENSE,
        "model_files_sha256": files,
        "model_size": DICTABERT_MODEL_SIZE,
        "variant": args.variant,
        "mark_matres_lectionis": VARIANT_MARKERS[args.variant],
        "input": "undotted gold skeleton (harness.nakdimon.strip_marks of doc.text.strip())",
        "window_chars": args.window_chars,
        "model_max_length": DICTABERT_MODEL_MAX_LENGTH,
    }

    t0 = time.time()
    tokenizer, model = load_dictabert(args.model_dir)
    provenance["model_load_s"] = round(time.time() - t0, 1)
    print(
        f"[model] {DICTABERT_MODEL_ID}@{DICTABERT_REVISION[:12]} variant={args.variant} "
        f"load={provenance['model_load_s']}s",
        flush=True,
    )

    t0 = time.time()
    pairs, n_windows = predict_variant(
        model,
        tokenizer,
        docs,
        variant=args.variant,
        budget=args.window_chars,
        log=lambda line: print(f"[doc] {line}", flush=True),
    )
    provenance["n_windows"] = n_windows
    provenance["generate_s"] = round(time.time() - t0, 1)

    report = skeleton_report(pairs)
    provenance["skeleton"] = report
    if args.variant == "keep-matres" and report["docs_altered"]:
        raise SystemExit(
            f"keep-matres variant altered the skeleton on {report['docs_altered']} docs: {report}"
        )

    write_predictions(args.out, pairs)
    provenance["predictions_file"] = args.out.name
    provenance["predictions_sha256"] = sha256_file(args.out)
    print(
        f"[gen] {len(docs)} docs / {n_windows} windows in {provenance['generate_s']}s "
        f"skeleton_preserved={report['docs_preserved']}/{report['docs']}",
        flush=True,
    )

    t0 = time.time()
    metrics = score_pairs(pairs)
    provenance["score_s"] = round(time.time() - t0, 1)
    provenance["metrics"] = {k: round(v * 100, 4) for k, v in metrics.items()}
    provenance["per_source_metrics"] = per_source_metrics(pairs)

    qq = qq_report(pairs)
    provenance["qamats_qatan"] = qq
    if qq["qamats_qatan_marks"]:
        folded = [(doc, qq_fold(pred)) for doc, pred in pairs]
        folded_out = qqfold_path(args.out)
        write_predictions(folded_out, folded)
        folded_metrics = score_pairs(folded)
        provenance["qq_folded"] = {
            "note": (
                "prediction U+05C7 (qamats qatan) folded to U+05B8 (qamats) before "
                "scoring — the Nakdimon reference's documented v2-output vs v1-gold "
                "comparison (DESIGN.md §4; metrics.py NIQQUD_FOLD)"
            ),
            "metrics": {k: round(v * 100, 4) for k, v in folded_metrics.items()},
            "per_source_metrics": per_source_metrics(folded),
            "predictions_file": folded_out.name,
            "predictions_sha256": sha256_file(folded_out),
        }

    if report["docs_altered"]:
        provenance["aligned_subset"] = aligned_subset_report(pairs)

    prov_path = args.provenance
    if prov_path is not None:
        prov_path.parent.mkdir(parents=True, exist_ok=True)
        prov_path.write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(provenance["metrics"], ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
