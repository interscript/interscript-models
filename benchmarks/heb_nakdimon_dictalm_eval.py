"""WO70 B9 (#634): Dicta-LM 3.0 1.7B-Instruct anchor on the Nakdimon protocol.

Dicta-LM 3.0 (Shmidman, Shmidman, Cohen & Koppel, arXiv:2602.02104,
Feb 2026) is an open-weight Hebrew LLM family: 1.7B (Qwen3-based),
Nemotron-12B and 24B (Mistral-based) base/chat variants, released on
Hugging Face in the `dicta-il/dictalm-30-collection` under Apache-2.0
(the Nemotron-12B under the NVIDIA Open Model License), ungated.

It is **not** a dedicated diacritizer: "Nikud (Diacritization)" is one of
the tasks in the authors' Hebrew chat benchmark suite (0-shot prompt,
in-house expert-diacritized test corpus, word accuracy; also a GRPO
reward task for the Thinking variants). No nikud prompt is published and
no Nakdimon-protocol numbers are reported; the paper's Table 8 gives
1.7B-Instruct the strongest 1.7B nikud score (52.76 word accuracy).

Because the model has no documented nikud input/output contract, this
anchor is an **explicit provisional prompted-LLM baseline** on the same
pinned Nakdimon test set and the same DEC / CHA / WOR / VOC harness
(`src/harness/nakdimon.py`):

* **Model.** ``dicta-il/DictaLM-3.0-1.7B-Instruct`` pinned to HF revision
  ``5add44d6941d6ffb9eb6cc6b516f9fb4fd472494`` (Apache-2.0; every file
  sha256-verified).
* **Input.** The same undotted gold skeleton used for every anchor,
  cut at sentence boundaries into chunks of at most ``CHUNK_CHARS``
  (600) characters (greedy sentence packing; a sentence longer than the
  budget falls back to word boundaries; words are never split) and
  stitched back with the original separators.
* **Prompt** (Hebrew, verbatim; rendered through the model's own chat
  template with its default system message; greedy decoding,
  ``do_sample=False``, ``max_new_tokens = min(2048, 3*chunk_chars + 64)``)::

      הוסף ניקוד מלא לטקסט הבא. החזר רק את הטקסט המנוקד, ללא הסברים וללא
      שינויים באותיות, במילים או בסימני הפיסוק.

      <undotted chunk>

* **Output.** The assistant reply, whitespace-stripped; one wrapping
  triple-backtick fence is removed if present; nothing else. Scored as
  emitted (positional zip). Because an instruction-following model can
  change the letter stream, skeleton-preservation counts and the aligned
  (skeleton-preserving) subset row are reported alongside, as is the
  Nakdimon reference's qamats-qatan fold (U+05C7 -> U+05B8;
  ``DESIGN.md`` §4 / ``metrics.py`` ``NIQQUD_FOLD``) when U+05C7 is
  emitted.

Usage:
  python benchmarks/heb_nakdimon_dictalm_eval.py \\
      --model-dir /tmp/dictalm-3.0-1.7b-instruct \\
      --gold-dir ~/.cache/heb-nakdimon-gold \\
      --out preds.jsonl --provenance prov.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
for extra in (REPO / "src", REPO / "benchmarks"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import harness.nakdimon as nakdimon  # noqa: E402
import heb_nakdimon_anchor_eval as anchor_eval  # noqa: E402

# --- pinned anchor -----------------------------------------------------------

DICTALM_MODEL_ID = "dicta-il/DictaLM-3.0-1.7B-Instruct"
DICTALM_REVISION = "5add44d6941d6ffb9eb6cc6b516f9fb4fd472494"
DICTALM_LICENSE = "Apache-2.0"
DICTALM_MODEL_SIZE = 3441185576
DICTALM_FILES = {
    "added_tokens.json": "c0284b582e14987fbd3d5a2cb2bd139084371ed9acbae488829a1c900833c680",
    "chat_template.jinja": "00d3026f698ff7f844f9b489b1491b5423ed872b2e5bd7e68b0596c53f7ed784",
    "config.json": "64e2e3f6508be6ee471c78648cec6b31635aea574c6daa7547066bbc243e865e",
    "generation_config.json": "976b81a522907a4ee2055be7719e194e65eb290de8a9874aa34fcee1cb99f380",
    "merges.txt": "8831e4f1a044471340f7c0a83d7bd71306a5b867e95fd870f74d0c5308a904d5",
    "model.safetensors": "e5caa19697d69a45380861dd4af6efa043c17da4466f1d92045d7557aa998e21",
    "special_tokens_map.json": "6824ef60e3c252e39be981f5a7069c10150ef70b0f71b9d6007bb8def7b560aa",
    "tokenizer.json": "3c3dfe474a8bbe89b0e83627fd9ff784ad71027f12fd8c618708c818e808789d",
    "tokenizer_config.json": "346ab2abd7a2a46a3f2b556f8345d5834494816e10a84ad993ed532216120ff1",
    "vocab.json": "ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910",
}

DICTALM_CHUNK_CHARS = 600
DICTALM_BATCH_SIZE = 8
DICTALM_MAX_NEW_TOKENS_CAP = 2048
PROMPT_INSTRUCTION = (
    "הוסף ניקוד מלא לטקסט הבא. החזר רק את הטקסט המנוקד, "
    "ללא הסברים וללא שינויים באותיות, במילים או בסימני הפיסוק."
)
_SENTENCE_END = ".!?"


def verify_model_dir(model_dir: Path) -> dict[str, str]:
    """Check every pinned file in `model_dir` against its sha256."""
    got: dict[str, str] = {}
    for name, expected in DICTALM_FILES.items():
        path = model_dir / name
        if not path.is_file():
            raise SystemExit(f"missing pinned model file: {path}")
        digest = anchor_eval.sha256_file(path)
        if digest != expected:
            raise SystemExit(f"model file sha256 mismatch: {name}: {digest} != {expected}")
        got[name] = digest
    if (model_dir / "model.safetensors").stat().st_size != DICTALM_MODEL_SIZE:
        raise SystemExit("model.safetensors size mismatch")
    return got


# --- pure pipeline helpers (no torch / transformers) -------------------------


def max_new_tokens_for(chunk_chars: int) -> int:
    return max(64, min(DICTALM_MAX_NEW_TOKENS_CAP, 3 * chunk_chars + 64))


def prompt_text(chunk: str) -> str:
    return PROMPT_INSTRUCTION + "\n\n" + chunk


def clean_response(raw: str) -> str:
    """Minimal deterministic extraction from the assistant reply: strip
    surrounding whitespace and remove one wrapping triple-backtick fence."""
    text = raw.strip()
    if text.startswith("```") and text.endswith("```") and len(text) >= 6:
        lines = text.splitlines()
        if len(lines) >= 2 and lines[-1].strip() == "```":
            text = "\n".join(lines[1:-1]).strip()
    return text


def chunk_spans(text: str, budget: int = DICTALM_CHUNK_CHARS) -> list[tuple[int, int]]:
    """Sentence-aware chunk spans over an undotted skeleton.

    Words are packed greedily up to `budget` characters; each chunk ends
    at the last sentence boundary (`.`/`!`/`?` after a word, or a line
    break before the next word) inside the budget, else at the last word
    boundary. Spans are half-open `[start, end)` starting/ending on
    non-whitespace, so the text between spans is exactly the original
    separator. A single word longer than `budget` raises.
    """
    if budget <= 0:
        raise ValueError("budget must be positive")
    words = [(m.start(), m.end()) for m in re.finditer(r"\S+", text)]
    if not words:
        return []
    ends: list[int] = []
    for i, (start, end) in enumerate(words):
        if text[end - 1] in _SENTENCE_END:
            ends.append(i)
        elif i + 1 < len(words) and "\n" in text[end : words[i + 1][0]]:
            ends.append(i)
    if not ends or ends[-1] != len(words) - 1:
        ends.append(len(words) - 1)
    spans: list[tuple[int, int]] = []
    i = 0
    while i < len(words):
        start = words[i][0]
        j = i
        while j + 1 < len(words) and words[j + 1][1] - start <= budget:
            j += 1
        if words[j][1] - start > budget:
            raise ValueError(
                f"word of {words[j][1] - start} chars exceeds the {budget}-char budget"
            )
        candidates = [k for k in ends if i <= k <= j]
        k = candidates[-1] if candidates else j
        spans.append((start, words[k][1]))
        i = k + 1
    return spans


def plan_document(
    doc: nakdimon.GoldDoc, budget: int = DICTALM_CHUNK_CHARS
) -> tuple[str, list[tuple[int, int]]]:
    text = doc.text.strip()
    skeleton = nakdimon.strip_marks(text)
    if anchor_eval.remove_nikkud(text) != skeleton:
        raise SystemExit("gold carries marks outside the model's remove_nikkud set")
    return skeleton, chunk_spans(skeleton, budget)


# --- model loading / generation (needs torch + transformers) -----------------


def load_dictalm(model_dir: Path):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(model_dir), padding_side="left")
    model = AutoModelForCausalLM.from_pretrained(str(model_dir), torch_dtype="auto")
    model.eval()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device)
    return tokenizer, model, device


def generate_chunks(
    model,
    tokenizer,
    device,
    chunks: list[str],
    *,
    batch_size: int = DICTALM_BATCH_SIZE,
    log=None,
) -> tuple[list[str], int]:
    """Greedy-generate one reply per chunk; returns (raw replies, tokens)."""
    import torch

    if not chunks:
        return [], 0
    prompts = []
    for chunk in chunks:
        messages = [{"role": "user", "content": prompt_text(chunk)}]
        prompts.append(
            tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        )
    tokenizer.padding_side = "left"
    replies: list[str] = [""] * len(chunks)
    generated_tokens = 0
    order = sorted(range(len(chunks)), key=lambda i: (len(chunks[i]), i))
    n_batches = (len(order) + batch_size - 1) // batch_size
    for b in range(n_batches):
        idxs = order[b * batch_size : (b + 1) * batch_size]
        batch_prompts = [prompts[i] for i in idxs]
        enc = tokenizer(batch_prompts, return_tensors="pt", padding=True)
        input_len = enc["input_ids"].shape[1]
        enc = {k: v.to(device) for k, v in enc.items()}
        batch_max_new = max(max_new_tokens_for(len(chunks[i])) for i in idxs)
        with torch.no_grad():
            out = model.generate(
                **enc,
                do_sample=False,
                max_new_tokens=batch_max_new,
                pad_token_id=tokenizer.pad_token_id,
            )
        for row, i in enumerate(idxs):
            gen_ids = out[row][input_len:]
            special = tokenizer.all_special_ids
            generated_tokens += sum(1 for t in gen_ids.tolist() if t not in special)
            replies[i] = tokenizer.decode(gen_ids, skip_special_tokens=True)
        if log is not None:
            log(f"batch {b + 1}/{n_batches}: {len(idxs)} chunk(s)")
    return replies, generated_tokens


def predict_documents(
    model,
    tokenizer,
    device,
    docs: list[nakdimon.GoldDoc],
    *,
    chunk_chars: int = DICTALM_CHUNK_CHARS,
    batch_size: int = DICTALM_BATCH_SIZE,
    log=None,
) -> tuple[list[tuple[nakdimon.GoldDoc, str]], dict]:
    plans = []
    all_chunks: list[str] = []
    for doc in docs:
        skeleton, spans = plan_document(doc, chunk_chars)
        plans.append((doc, skeleton, spans))
        for start, end in spans:
            all_chunks.append(skeleton[start:end])

    t0 = time.time()
    raw_replies, generated_tokens = generate_chunks(
        model, tokenizer, device, all_chunks, batch_size=batch_size, log=log
    )
    gen_s = time.time() - t0

    pairs: list[tuple[nakdimon.GoldDoc, str]] = []
    k = 0
    cleaned = []
    for doc, skeleton, spans in plans:
        preds = []
        for _span in spans:
            raw = raw_replies[k]
            k += 1
            clean = clean_response(raw)
            cleaned.append((raw, clean))
            preds.append(clean)
        pairs.append((doc, anchor_eval.stitch(skeleton, spans, preds)))

    stats = {
        "chunks": len(all_chunks),
        "chunk_chars_total": sum(len(c) for c in all_chunks),
        "generated_tokens": generated_tokens,
        "empty_responses": sum(1 for _raw, clean in cleaned if not clean),
        "responses_with_leading_trailing_ws": sum(1 for raw, clean in cleaned if raw != raw.strip()),
        "responses_fence_stripped": sum(
            1 for raw, clean in cleaned if clean != raw.strip()
        ),
        "generate_s": round(gen_s, 1),
    }
    return pairs, stats


# --- CLI ---------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--gold-dir", type=Path, default=None)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--provenance", type=Path, default=None)
    parser.add_argument("--chunk-chars", type=int, default=DICTALM_CHUNK_CHARS)
    parser.add_argument("--batch-size", type=int, default=DICTALM_BATCH_SIZE)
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
        "anchor": "dictalm-3.0-1.7b-instruct",
        "model_id": DICTALM_MODEL_ID,
        "model_revision": DICTALM_REVISION,
        "model_license": DICTALM_LICENSE,
        "model_files_sha256": files,
        "model_size": DICTALM_MODEL_SIZE,
        "input": "undotted gold skeleton (harness.nakdimon.strip_marks of doc.text.strip())",
        "chunk_chars": args.chunk_chars,
        "prompt": {
            "system": "model chat template default",
            "instruction": PROMPT_INSTRUCTION,
            "template": PROMPT_INSTRUCTION + "\\n\\n<chunk>",
            "tokenization": "tokenizer.apply_chat_template(add_generation_prompt=True)",
        },
        "decoding": {
            "do_sample": False,
            "max_new_tokens": "max(64, min(2048, 3*chunk_chars + 64))",
            "batch_size": args.batch_size,
        },
        "output_extraction": (
            "assistant reply, whitespace-stripped; one wrapping triple-backtick fence removed "
            "if present; nothing else"
        ),
    }

    t0 = time.time()
    tokenizer, model, device = load_dictalm(args.model_dir)
    provenance["device"] = device
    provenance["model_load_s"] = round(time.time() - t0, 1)
    print(
        f"[model] {DICTALM_MODEL_ID}@{DICTALM_REVISION[:12]} device={device} "
        f"load={provenance['model_load_s']}s",
        flush=True,
    )

    pairs, stats = predict_documents(
        model,
        tokenizer,
        device,
        docs,
        chunk_chars=args.chunk_chars,
        batch_size=args.batch_size,
        log=lambda line: print(f"[gen] {line}", flush=True),
    )
    provenance.update(stats)

    report = anchor_eval.skeleton_report(pairs)
    provenance["skeleton"] = report
    anchor_eval.write_predictions(args.out, pairs)
    provenance["predictions_file"] = args.out.name
    provenance["predictions_sha256"] = anchor_eval.sha256_file(args.out)
    print(
        f"[gen] {len(docs)} docs / {stats['chunks']} chunks / {stats['generated_tokens']} tokens "
        f"in {stats['generate_s']}s skeleton_preserved={report['docs_preserved']}/{report['docs']}",
        flush=True,
    )

    t0 = time.time()
    metrics = anchor_eval.score_pairs(pairs)
    provenance["score_s"] = round(time.time() - t0, 1)
    provenance["metrics"] = {k: round(v * 100, 4) for k, v in metrics.items()}
    provenance["per_source_metrics"] = anchor_eval.per_source_metrics(pairs)

    qq = anchor_eval.qq_report(pairs)
    provenance["qamats_qatan"] = qq
    if qq["qamats_qatan_marks"]:
        folded = [(doc, anchor_eval.qq_fold(pred)) for doc, pred in pairs]
        folded_out = anchor_eval.qqfold_path(args.out)
        anchor_eval.write_predictions(folded_out, folded)
        provenance["qq_folded"] = {
            "note": (
                "prediction U+05C7 (qamats qatan) folded to U+05B8 (qamats) before "
                "scoring — the Nakdimon reference's documented v2-output vs v1-gold "
                "comparison (DESIGN.md §4; metrics.py NIQQUD_FOLD)"
            ),
            "metrics": {k: round(v * 100, 4) for k, v in anchor_eval.score_pairs(folded).items()},
            "per_source_metrics": anchor_eval.per_source_metrics(folded),
            "predictions_file": folded_out.name,
            "predictions_sha256": anchor_eval.sha256_file(folded_out),
        }

    if report["docs_altered"]:
        provenance["aligned_subset"] = anchor_eval.aligned_subset_report(pairs)

    prov_path = args.provenance
    if prov_path is not None:
        prov_path.parent.mkdir(parents=True, exist_ok=True)
        prov_path.write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(provenance["metrics"], ensure_ascii=False), flush=True)
    return 0



if __name__ == "__main__":
    raise SystemExit(main())
