#!/usr/bin/env python3
"""Grapheme-disjoint re-evaluation of `fas-phonemic-1.0` on HomoRich (issue #621).

Re-scores the shipped Persian G2P artifact on the split produced by
``build_persian_disjoint_split.py`` with the unchanged in-house `cer` 1.6%
protocol (WO37 run-056 portfolio_eval.py): single-row greedy decode
(num_beams=1, max_len=256) via the frozen byte-level IMF runtime, then
per-row char CER = editdistance(pred, gold) / max(1, len(gold)), mean over
rows, and word accuracy = (pred == gold). The shipped artifact's original
own-split row is full-test CER 0.0148 / word_acc 0.6332 (run-057) on the
10,576-row HomoRich seed-42 test split.

The decode mirrors `interscript.ml.model.Model.translate` and the repo's
frozen reference runtime (`interscript_ml.Model`): the pinned byte
tokenizer + IMF verification, a CPU ONNX session with ORT_ENABLE_ALL,
the greedy KV loop, and the `first_alternates` output contract. The
full 10,576-row re-score is an alignment check: reproducing 0.0148 /
0.6332 confirms split identity and decode equivalence with the run-057
row.

Modes (HF Job, bucket mounted at /ckpt):

  decode   one shard of the full test split (resumable: existing shard
           predictions are kept, only missing rows are decoded):
    python /ckpt/fas-homorich-evaldisjoint/eval_persian_disjoint.py \\
        --mode decode --shard-index 0 --shard-count 2

  finalize  merge shard predictions, score full + disjoint subsets, write
            preds.jsonl, verdict.json, SHA256SUMS.txt:
    python /ckpt/fas-homorich-evaldisjoint/eval_persian_disjoint.py \\
        --mode finalize --shard-count 2

Predictions carry corpus-derived text (HomoRich is CC0): they stay on the
private bucket, never in git. Logs, verdict and manifest carry counts,
metrics and sha256 only — no corpus text.

Environment:
  P_ROOT       mount root (default /ckpt)
  P_DATA       run dir under root (default fas-homorich-evaldisjoint)
  P_MODEL      model zip path (default <root>/run-056-portfolio-eval/fas-g2p-1.0-fp32.zip)
  P_OUT        output dir (default <root>/<P_DATA>)
  P_WORK       scratch dir (default /tmp/fas-homorich-work)
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import platform
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

DEFAULT_ROOT = Path("/ckpt")
DEFAULT_DIRNAME = "fas-homorich-evaldisjoint"
DEFAULT_WORK = Path("/tmp/fas-homorich-work")

MODEL_ID = "fas-phonemic-1.0"
MODEL_FILENAME = "fas-g2p-1.0-fp32.zip"
MODEL_SHA256 = "b53fd69196127efcc596935d24e135b3c897006872c1646c674e70f3c0d9a0e3"
MODEL_SIZE = 2780254270
BUCKET_MODEL_REL = "run-056-portfolio-eval/fas-g2p-1.0-fp32.zip"

TEST_FILE = "homorich-test.jsonl"
TEST_SHA256 = "baa211713f3723005a0d003c91b9d5416f47b8bf147512942dfda5e56f621043"
TEST_ROWS = 10576
DISJOINT_FILE = "homorich-test-disjoint.jsonl"
OVERLAPFREE_FILE = "homorich-test-overlapfree.jsonl"
EXPECTED_SUBSET_ROWS = {
    "grapheme_disjoint": 8324,
    "overlap_free": 8261,
    "train_overlap": 2252,
    "window_only": 63,
}

MAX_LEN = 256
DECODE_PROTOCOL = (
    "single-row greedy (num_beams=1), byte-level ByT5 input (byte+3, trailing EOS), "
    "max_len=256, CPUExecutionProvider, ORT_ENABLE_ALL, frozen reference runtime "
    "SessionOptions (ORT default threads), first_alternates output contract; "
    "per-row char CER = editdistance(pred, gold) / max(1, len(gold)), mean over "
    "rows; word accuracy = pred == gold (WO37 run-056 portfolio_eval.py)"
)
FULL_ALIGNMENT = {"rows": TEST_ROWS, "cer": 0.0148, "word_acc": 0.6332}

SUBSET_NAMES = ("full", "grapheme_disjoint", "overlap_free", "train_overlap",
                "window_only")


def log(*args) -> None:
    print("[persian-disjoint]", *args, flush=True)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve(root: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def lev(a: str, b: str) -> int:
    """Character edit distance (same as run-056 portfolio_eval.py `lev`)."""
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def first_alternates(text: str) -> str:
    """Seq2seq output contract: primary choice of '/'-separated alternates."""
    return " ".join(part.split("/", 1)[0] for part in text.split())


def read_jsonl(path: Path) -> list[dict]:
    rows: list[dict] = []
    with path.open(encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise SystemExit(f"{path.name} line {lineno}: invalid JSON") from exc
    return rows


def load_test_rows(path: Path, expected_sha256: str = TEST_SHA256,
                   expected_rows: int = TEST_ROWS) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"test file not found: {path}")
    got = sha256_file(path)
    if got != expected_sha256:
        raise SystemExit(f"{path.name} sha256 {got} != {expected_sha256}")
    rows = read_jsonl(path)
    if len(rows) != expected_rows:
        raise SystemExit(f"{path.name} rows {len(rows)} != {expected_rows}")
    for idx, row in enumerate(rows):
        if "src" not in row or "tgt" not in row:
            raise SystemExit(f"{path.name} row {idx}: missing src/tgt")
    return rows


def runtime_root() -> Path:
    """Pinned runtime sources beside the script, else the repo checkout."""
    for candidate in (HERE / "runtime_src", REPO / "runtime" / "src"):
        if (candidate / "interscript_ml").is_dir():
            return candidate
    raise SystemExit("interscript_ml runtime not found (runtime_src/ or runtime/src/)")


def load_model(model_path: Path, *, expected_sha256: str = MODEL_SHA256,
               expected_size: int = MODEL_SIZE, threads: int = 0):
    """Load the IMF zip and return a run-056-equivalent greedy decoder."""
    if not model_path.exists():
        raise SystemExit(f"model zip not found: {model_path}")
    if model_path.stat().st_size != expected_size:
        raise SystemExit(
            f"model size {model_path.stat().st_size} != {expected_size}"
        )
    got = sha256_file(model_path)
    if got != expected_sha256:
        raise SystemExit(f"model sha256 {got} != {expected_sha256}")
    root = runtime_root()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    return ImfGreedyModel(model_path, threads=threads)


class ImfGreedyModel:
    """Single-row greedy IMF v1 decoder matching interscript.ml.model.Model.

    Uses the pinned ``interscript_ml`` byte tokenizer and IMF loader. By
    default the ONNX session keeps the frozen reference runtime's own
    SessionOptions (ORT default threads); `threads > 0` pins intra/inter-op
    threads (threads=1 is the WO79 single-thread conformance setting).
    """

    def __init__(self, zip_path: Path, *, threads: int = 0):
        import numpy as np
        import onnxruntime as ort
        from interscript_ml.loader import load_manifest, verify_and_read
        from interscript_ml.tokens import EOS_ID, PAD_ID, decode, encode

        self._np = np
        self._eos = EOS_ID
        self._pad = PAD_ID
        self._decode = decode
        self._encode = encode
        self.manifest = load_manifest(zip_path)
        options = ort.SessionOptions()
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        if threads > 0:
            options.intra_op_num_threads = threads
            options.inter_op_num_threads = threads
        graphs = verify_and_read(zip_path)
        available = ort.get_available_providers()
        providers = (
            ["CPUExecutionProvider"] if "CPUExecutionProvider" in available
            else available
        )
        self._encoder = ort.InferenceSession(
            graphs["encoder.onnx"], options, providers=providers
        )
        decoder_name = (
            "decoder-kv.onnx"
            if self.manifest.decoder == "kv" and "decoder-kv.onnx" in graphs
            else "decoder.onnx"
        )
        self._kv_session = decoder_name == "decoder-kv.onnx"
        self._decoder = ort.InferenceSession(
            graphs[decoder_name], options, providers=providers
        )
        self._pasts = {
            meta.name: self._zero_past(meta)
            for meta in self._decoder.get_inputs()
            if meta.name.startswith("past_")
        }
        self._output_names = [o.name for o in self._decoder.get_outputs()]

    def _zero_past(self, meta) -> object:
        np = self._np
        shape = meta.shape
        heads = shape[1] if isinstance(shape[1], int) else 4
        d_kv = shape[3] if isinstance(shape[3], int) else 8
        dtype = np.float16 if meta.type == "tensor(float16)" else np.float32
        return np.zeros((1, heads, 0, d_kv), dtype=dtype)

    def translate(self, text: str, max_len: int = MAX_LEN) -> str:
        np = self._np
        ids = np.array([self._encode(text)], dtype=np.int64)
        if ids.shape[1] == 1:  # only the trailing EOS: empty input
            return ""
        hidden = self._encoder.run(None, {"input_ids": ids})[0]
        if self._kv_session:
            tokens = self._greedy_kv(hidden, max_len)
        else:
            tokens = self._greedy_plain(hidden, max_len)
        return first_alternates(self._decode(tokens))

    def _greedy_kv(self, hidden, max_len: int) -> list[int]:
        np = self._np
        pasts = dict(self._pasts)
        current = np.array([[self._pad]], dtype=np.int64)
        generated: list[int] = []
        for _ in range(max_len):
            outputs = self._decoder.run(
                None,
                {"input_ids": current, "encoder_hidden_states": hidden, **pasts},
            )
            results = dict(zip(self._output_names, outputs, strict=True))
            token = int(np.argmax(results["logits"][0, -1]))
            if token == self._eos:
                break
            generated.append(token)
            pasts = {
                name: results[name.replace("past_", "present_", 1)]
                for name in pasts
            }
            current = np.array([[token]], dtype=np.int64)
        return generated

    def _greedy_plain(self, hidden, max_len: int) -> list[int]:
        np = self._np
        decoder_ids = np.array([[self._pad]], dtype=np.int64)
        generated: list[int] = []
        for _ in range(max_len):
            logits = self._decoder.run(
                None,
                {"input_ids": decoder_ids, "encoder_hidden_states": hidden},
            )[0]
            token = int(np.argmax(logits[0, -1]))
            if token == self._eos:
                break
            generated.append(token)
            decoder_ids = np.concatenate(
                [decoder_ids, np.array([[token]], dtype=np.int64)], axis=1
            )
        return generated


def partition_shard(rows: int, shard_index: int, shard_count: int) -> tuple[int, int]:
    """Contiguous [start, end) shard range covering 0..rows exactly."""
    if shard_count < 1 or not 0 <= shard_index < shard_count:
        raise SystemExit(f"bad shard {shard_index}/{shard_count}")
    start = (rows * shard_index) // shard_count
    end = (rows * (shard_index + 1)) // shard_count
    return start, end


def preds_filename(shard_index: int, shard_count: int) -> str:
    return f"preds-shard-{shard_index:02d}-of-{shard_count:02d}.jsonl"


def read_shard_preds(path: Path, start: int, end: int) -> dict[int, str]:
    """Existing shard predictions (resume); validates index/JSON shape.

    A torn final line (job killed mid-write) is ignored; the caller
    rewrites the shard file canonically before appending.
    """
    preds: dict[int, str] = {}
    if not path.exists():
        return preds
    lines = path.read_text(encoding="utf-8").splitlines()
    for lineno, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError as exc:
            if lineno == len(lines):
                break
            raise SystemExit(f"{path.name} line {lineno}: invalid JSON") from exc
        idx = rec.get("i")
        pred = rec.get("prediction")
        if not isinstance(idx, int) or not isinstance(pred, str):
            raise SystemExit(f"{path.name} line {lineno}: bad record shape")
        if not start <= idx < end:
            raise SystemExit(f"{path.name} line {lineno}: index {idx} outside shard")
        if idx in preds:
            raise SystemExit(f"{path.name} line {lineno}: duplicate index {idx}")
        preds[idx] = pred
    return preds


def write_preds_file(path: Path, preds: dict[int, str]) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        for i in sorted(preds):
            fh.write(json.dumps({"i": i, "prediction": preds[i]},
                                ensure_ascii=False) + "\n")
        _flush(fh)
    tmp.replace(path)


def _flush(fh) -> None:
    fh.flush()
    with contextlib.suppress(OSError):
        os.fsync(fh.fileno())


def decode_shard(*, root: Path, data_dir: str, out_dir: Path, model_path: Path,
                 shard_index: int, shard_count: int, max_len: int = MAX_LEN,
                 model_sha256: str = MODEL_SHA256,
                 model_size: int = MODEL_SIZE, threads: int = 0,
                 restart: bool = False) -> dict:
    t0 = time.time()
    test_path = root / data_dir / TEST_FILE
    rows = load_test_rows(test_path)
    start, end = partition_shard(len(rows), shard_index, shard_count)
    out_dir.mkdir(parents=True, exist_ok=True)
    preds_path = out_dir / preds_filename(shard_index, shard_count)
    done = {} if restart else read_shard_preds(preds_path, start, end)
    pending = [i for i in range(start, end) if i not in done]
    if done or restart:
        write_preds_file(preds_path, done)
    log(f"shard {shard_index}/{shard_count}: rows {start}..{end - 1}, "
        f"resumed {len(done)}, pending {len(pending)}")
    if pending:
        model = load_model(model_path, expected_sha256=model_sha256,
                           expected_size=model_size, threads=threads)
        log(f"model loaded: {MODEL_ID} sha256={model_sha256[:12]} "
            f"id={model.manifest.id}")
        with preds_path.open("a", encoding="utf-8") as fh:
            for n, i in enumerate(pending, 1):
                src = (rows[i].get("src") or "").strip()
                pred = model.translate(src, max_len=max_len)
                fh.write(json.dumps({"i": i, "prediction": pred},
                                    ensure_ascii=False) + "\n")
                done[i] = pred
                if n % 25 == 0 or n == len(pending):
                    _flush(fh)
                if n % 250 == 0 or n == len(pending):
                    elapsed = time.time() - t0
                    rate = n / max(1e-9, elapsed)
                    log(f"decoded {n}/{len(pending)} (row {i}; "
                        f"{rate:.3f} rows/s; {elapsed:.0f}s)")
    if len(done) != end - start:
        raise SystemExit(
            f"shard {shard_index}: {len(done)} predictions != {end - start}"
        )
    summary = {
        "mode": "decode",
        "model": MODEL_ID,
        "model_sha256": model_sha256,
        "shard_index": shard_index,
        "shard_count": shard_count,
        "start": start,
        "end": end,
        "rows": end - start,
        "resumed_rows": len(done) - len(pending),
        "decoded_rows": len(pending),
        "preds_file": preds_path.name,
        "preds_sha256": sha256_file(preds_path),
        "preds_bytes": preds_path.stat().st_size,
        "decode": DECODE_PROTOCOL,
        "max_len": max_len,
        "threads": threads,
        "versions": library_versions(),
        "wall_s": round(time.time() - t0, 1),
    }
    log("shard done: " + json.dumps(
        {k: summary[k] for k in ("shard_index", "rows", "decoded_rows",
                                 "resumed_rows", "preds_sha256", "wall_s")}))
    return summary


def library_versions() -> dict:
    from importlib import metadata

    out: dict[str, str] = {"python": platform.python_version()}
    for pkg in ("numpy", "onnxruntime", "pyarrow"):
        try:
            out[pkg] = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            continue
    return out


def score_rows(test_rows: list[dict], predictions: dict[int, str],
               indices) -> dict:
    """Per-row char CER (gold-length denominator) + word accuracy."""
    cers: list[float] = []
    correct = 0
    skipped = 0
    edits_total = 0
    gold_chars_total = 0
    n = 0
    for i in indices:
        src = (test_rows[i].get("src") or "").strip()
        gold = (test_rows[i].get("tgt") or "").strip()
        if not src or not gold:
            skipped += 1
            continue
        pred = predictions[i]
        edits = lev(pred, gold)
        cers.append(edits / max(1, len(gold)))
        if pred == gold:
            correct += 1
        edits_total += edits
        gold_chars_total += len(gold)
        n += 1
    mean_cer = sum(cers) / len(cers) if cers else 0.0
    return {
        "rows": n,
        "skipped_empty": skipped,
        "cer": round(mean_cer, 4),
        "cer_pct": round(mean_cer * 100, 2),
        "word_acc": round(correct / max(1, n), 4),
        "exact_match_rows": correct,
        "char_edits_total": edits_total,
        "gold_chars_total": gold_chars_total,
        "corpus_cer": round(edits_total / max(1, gold_chars_total), 4),
    }


def read_subset(path: Path, test_rows: list[dict], expected_sec: dict) -> set[int]:
    """Verify a pinned subset file against the test rows; return its index set."""
    if not path.exists():
        raise SystemExit(f"subset file not found: {path}")
    got = sha256_file(path)
    if expected_sec.get("sha256") and got != expected_sec["sha256"]:
        raise SystemExit(f"{path.name} sha256 {got} != {expected_sec['sha256']}")
    rows = read_jsonl(path)
    if expected_sec.get("rows") is not None and len(rows) != expected_sec["rows"]:
        raise SystemExit(f"{path.name} rows {len(rows)} != {expected_sec['rows']}")
    indices: set[int] = set()
    last = -1
    for idx, row in enumerate(rows):
        i = row.get("i")
        if not isinstance(i, int) or not 0 <= i < len(test_rows):
            raise SystemExit(f"{path.name} row {idx}: bad index")
        if i in indices:
            raise SystemExit(f"{path.name} row {idx}: duplicate index {i}")
        if i <= last:
            raise SystemExit(f"{path.name} row {idx}: not in test order")
        last = i
        if (row.get("src") != test_rows[i]["src"]
                or row.get("tgt") != test_rows[i]["tgt"]):
            raise SystemExit(f"{path.name} row {idx}: does not match test row {i}")
        indices.add(i)
    return indices


def merge_shard_preds(out_dir: Path, shard_count: int, rows: int) -> tuple[Path, str]:
    merged: dict[int, str] = {}
    for k in range(shard_count):
        start, end = partition_shard(rows, k, shard_count)
        path = out_dir / preds_filename(k, shard_count)
        if not path.exists():
            raise SystemExit(f"missing shard predictions: {path.name}")
        shard = read_shard_preds(path, start, end)
        if len(shard) != end - start:
            raise SystemExit(
                f"{path.name}: {len(shard)} predictions != {end - start}"
            )
        overlap = set(shard) & set(merged)
        if overlap:
            raise SystemExit(f"{path.name}: overlapping indices")
        merged.update(shard)
    if len(merged) != rows:
        raise SystemExit(f"merged predictions {len(merged)} != {rows}")
    dest = out_dir / "preds.jsonl"
    with dest.open("w", encoding="utf-8") as fh:
        for i in range(rows):
            fh.write(json.dumps({"i": i, "prediction": merged[i]},
                                ensure_ascii=False) + "\n")
    return dest, sha256_file(dest)


def finalize(*, root: Path, data_dir: str, out_dir: Path, shard_count: int,
             job_ids: dict | None = None,
             expected_sha256: str = TEST_SHA256,
             expected_rows: int = TEST_ROWS,
             expected_subsets: dict | None = None,
             full_alignment: dict | None = None) -> dict:
    t0 = time.time()
    expected_subsets = dict(
        EXPECTED_SUBSET_ROWS if expected_subsets is None else expected_subsets
    )
    full_alignment = dict(FULL_ALIGNMENT if full_alignment is None else full_alignment)
    data_path = root / data_dir
    manifest_path = data_path / "manifest.json"
    if not manifest_path.exists():
        raise SystemExit(f"manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    test_rows = load_test_rows(data_path / TEST_FILE, expected_sha256,
                               expected_rows)
    subsets_meta = manifest["files"]["subsets"]
    disjoint = read_subset(data_path / DISJOINT_FILE, test_rows,
                           subsets_meta["grapheme_disjoint"])
    overlap_free = read_subset(data_path / OVERLAPFREE_FILE, test_rows,
                               subsets_meta["overlap_free"])
    if not overlap_free <= disjoint:
        raise SystemExit("overlap_free is not a subset of grapheme_disjoint")
    all_idx = set(range(len(test_rows)))
    train_overlap = all_idx - disjoint
    window_only = disjoint - overlap_free
    derived = {
        "grapheme_disjoint": len(disjoint),
        "overlap_free": len(overlap_free),
        "train_overlap": len(train_overlap),
        "window_only": len(window_only),
    }
    if derived != expected_subsets:
        raise SystemExit(f"subset counts {derived} != {expected_subsets}")
    counts = manifest["counts"]
    for key in ("exact_hit_rows", "grapheme_disjoint_rows", "window_only_rows",
                "overlap_free_rows", "test_rows"):
        expected_key = {
            "exact_hit_rows": "train_overlap",
            "grapheme_disjoint_rows": "grapheme_disjoint",
            "window_only_rows": "window_only",
            "overlap_free_rows": "overlap_free",
            "test_rows": "full",
        }[key]
        want = len(all_idx) if expected_key == "full" else derived[expected_key]
        if counts.get(key) != want:
            raise SystemExit(f"manifest counts[{key}] {counts.get(key)} != {want}")

    out_dir.mkdir(parents=True, exist_ok=True)
    preds_path, preds_sha = merge_shard_preds(out_dir, shard_count,
                                              len(test_rows))
    preds_rows = read_jsonl(preds_path)
    predictions = {rec["i"]: rec["prediction"] for rec in preds_rows}

    index_sets = {
        "full": sorted(all_idx),
        "grapheme_disjoint": sorted(disjoint),
        "overlap_free": sorted(overlap_free),
        "train_overlap": sorted(train_overlap),
        "window_only": sorted(window_only),
    }
    splits = {
        name: score_rows(test_rows, predictions, indices)
        for name, indices in index_sets.items()
    }
    full = splits["full"]
    alignment = {
        "reference": "WO37 run-057 full-split fas-g2p-1.0 row (run-056 protocol)",
        "expected": full_alignment,
        "got": {"rows": full["rows"], "cer": full["cer"],
                "word_acc": full["word_acc"]},
        "match": (
            full["rows"] == full_alignment["rows"]
            and full["cer"] == full_alignment["cer"]
            and full["word_acc"] == full_alignment["word_acc"]
        ),
    }

    def pp(a: dict | None, b: dict | None) -> float | None:
        if not a or not b:
            return None
        return round((a["cer"] - b["cer"]) * 100, 2)

    verdict = {
        "run": "fas-homorich-evaldisjoint",
        "issue": "interscript/interscript-models#621",
        "audit_issue": "interscript/interscript-models#612",
        "corpus_text_logged": False,
        "model": {
            "id": MODEL_ID,
            "filename": MODEL_FILENAME,
            "sha256": MODEL_SHA256,
            "size": MODEL_SIZE,
            "artifact_source": BUCKET_MODEL_REL,
        },
        "decode": DECODE_PROTOCOL,
        "split": {
            "split_id": manifest.get("split_id"),
            "test_file": TEST_FILE,
            "test_sha256": expected_sha256,
            "test_rows": len(test_rows),
            "grapheme_disjoint_file": DISJOINT_FILE,
            "grapheme_disjoint_sha256": subsets_meta["grapheme_disjoint"]["sha256"],
            "overlap_free_file": OVERLAPFREE_FILE,
            "overlap_free_sha256": subsets_meta["overlap_free"]["sha256"],
            "manifest_sha256": sha256_file(manifest_path),
        },
        "preds": {
            "file": preds_path.name,
            "sha256": preds_sha,
            "rows": len(preds_rows),
            "shards": shard_count,
        },
        "alignment_check": alignment,
        "definitions": manifest["definition"],
        "splits": splits,
        "deltas_cer_pp": {
            "train_overlap_minus_grapheme_disjoint": pp(
                splits["train_overlap"], splits["grapheme_disjoint"]),
            "grapheme_disjoint_minus_full": pp(
                splits["grapheme_disjoint"], splits["full"]),
            "overlap_free_minus_full": pp(
                splits["overlap_free"], splits["full"]),
            "window_only_minus_overlap_free": pp(
                splits["window_only"], splits["overlap_free"]),
        },
    }
    verdict_path = out_dir / "verdict.json"
    verdict_path.write_text(
        json.dumps(verdict, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    verdict_sha = sha256_file(verdict_path)

    sums_files = [
        "manifest.json", TEST_FILE, DISJOINT_FILE, OVERLAPFREE_FILE,
        preds_path.name, verdict_path.name,
    ]
    sums = [
        f"{sha256_file(data_path / name)}  {name}"
        if (data_path / name).exists()
        else f"{sha256_file(out_dir / name)}  {name}"
        for name in sums_files
    ]
    (out_dir / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n",
                                            encoding="utf-8")
    summary = {
        "verdict": str(verdict_path),
        "verdict_sha256": verdict_sha,
        "preds_sha256": preds_sha,
        "alignment": alignment,
        "splits": splits,
        "deltas_cer_pp": verdict["deltas_cer_pp"],
        "jobs": job_ids or {},
        "wall_s": round(time.time() - t0, 1),
    }
    log("verdict: " + json.dumps(summary))
    if not alignment["match"]:
        log("WARNING: full-split alignment check did not match the run-057 row")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("decode", "finalize"), required=True)
    parser.add_argument("--root", type=Path,
                        default=Path(os.environ.get("P_ROOT", DEFAULT_ROOT)))
    parser.add_argument("--data-dir",
                        default=os.environ.get("P_DATA", DEFAULT_DIRNAME))
    parser.add_argument("--out-dir", type=Path,
                        default=os.environ.get("P_OUT"))
    parser.add_argument("--model", type=Path, default=None)
    parser.add_argument("--shard-index", type=int, default=0)
    parser.add_argument("--shard-count", type=int, default=1)
    parser.add_argument("--max-len", type=int, default=MAX_LEN)
    parser.add_argument("--threads", type=int, default=0,
                        help="ONNX intra/inter-op threads (0 = ORT defaults)")
    parser.add_argument("--restart", action="store_true",
                        help="decode: discard existing shard predictions first")
    parser.add_argument("--jobs-json", type=Path, default=None,
                        help="finalize: JSON with job metadata for provenance")
    args = parser.parse_args()
    out_dir = args.out_dir or (args.root / args.data_dir)
    if not out_dir.is_absolute():
        out_dir = args.root / out_dir
    if args.mode == "decode":
        model_path = args.model or (args.root / BUCKET_MODEL_REL)
        decode_shard(
            root=args.root, data_dir=args.data_dir, out_dir=out_dir,
            model_path=model_path, shard_index=args.shard_index,
            shard_count=args.shard_count, max_len=args.max_len,
            threads=args.threads, restart=args.restart,
        )
        return 0
    job_ids = None
    if args.jobs_json and args.jobs_json.exists():
        job_ids = json.loads(args.jobs_json.read_text(encoding="utf-8"))
    finalize(root=args.root, data_dir=args.data_dir, out_dir=out_dir,
             shard_count=args.shard_count, job_ids=job_ids)
    return 0


if __name__ == "__main__":
    sys.exit(main())
