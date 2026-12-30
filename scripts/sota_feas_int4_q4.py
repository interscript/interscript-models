# /// script
# requires-python = ">=3.10"
# dependencies = ["onnxruntime>=1.23,<1.24", "numpy>=1.26", "onnx>=1.16"]
# ///
"""WO104 zero-GPU feasibility: int4/q4 export + parity + flip gate (CPU job).

Part A — fresh q4 export of the shipped tha-phonemic-1.0 (fp32, plain
decoder) from the GitHub release asset, then vs the fp32 reference:
  * MatMulNBits (com.microsoft, block 64, symmetric) quantization of
    encoder.onnx + decoder.onnx, fresh int4 zip;
  * teacher-forced single-step margin/flip analysis (fp32 reference);
  * greedy decode parity on a seed-42 sample of the clean test split.

Part B — the shipped KV pair tha-g2p-small-1.0 int8 vs int4:
  * greedy KV decode parity on a seed-42 sample of the 1,219-row Kaikki
    test; teacher-forced margin/flip analysis (int8 = reference).

Every input is sha256-verified against the published release asset
pins. No GPU; CPU only. Reports JSON to stdout and to the mounted
bucket path if given.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import random
import shutil
import time
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
import onnxruntime as ort

EOS_ID = 1
PAD_ID = 0
BYTE_OFFSET = 3
CONFIDENT_FLIP_GATE = 0.01
CER_GATE_INT4_PP = 3.0

URLS = {
    "fp32": (
        "https://github.com/interscript/interscript-models/releases/download/"
        "tha-phonemic-1.0/tha-phonemic-1.0.zip",
        "cbee359e3d7ac4be05800044463ea4d3bdcb4bdd8dcb5a6545aaeca1e2aa6993",
    ),
    "int8": (
        "https://github.com/interscript/interscript-models/releases/download/"
        "tha-g2p-small-1.0/tha-g2p-small-1.0-int8.zip",
        "f2cfa93a42d98aabf08fdc82dfc6bd1574e21993f36558aa581fbe29e0588a94",
    ),
    "int4": (
        "https://github.com/interscript/interscript-models/releases/download/"
        "tha-g2p-small-1.0/tha-g2p-small-1.0-int4.zip",
        "e5d12a3d65c6ac39fa08f52c975c99ff7a51c3e7b7aca7fbb461d2de2345e4cb",
    ),
}


def log(*a):
    print("[wo104]", *a, flush=True)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, dest: Path, want_sha: str) -> Path:
    if dest.exists() and dest.stat().st_size > 0 and sha256(dest) == want_sha:
        log(f"cached {dest.name} {dest.stat().st_size}")
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    log(f"GET {url}")
    t = time.time()
    with urllib.request.urlopen(url) as r, dest.open("wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    got = sha256(dest)
    if got != want_sha:
        raise SystemExit(f"sha mismatch for {dest.name}: {got} != {want_sha}")
    log(f"got {dest.name} {dest.stat().st_size} B in {time.time()-t:.1f}s sha ok")
    return dest


def extract(zip_path: Path, outdir: Path) -> None:
    outdir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(outdir)


def quantize_int4(src: Path, dst: Path) -> None:
    import onnx
    from onnxruntime.quantization.matmul_nbits_quantizer import (
        MatMulNBitsQuantizer,
    )

    model = onnx.load(str(src))
    q = MatMulNBitsQuantizer(model=model, block_size=64, is_symmetric=True)
    q.process()
    q.model.save_model_to_file(str(dst))


def make_session(path: Path) -> ort.InferenceSession:
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    opts.inter_op_num_threads = 1
    return ort.InferenceSession(str(path), opts, providers=["CPUExecutionProvider"])


def zero_pasts(sess: ort.InferenceSession) -> dict:
    pasts = {}
    for meta in sess.get_inputs():
        if not meta.name.startswith("past_"):
            continue
        shape = meta.shape
        heads = shape[1] if isinstance(shape[1], int) else 4
        d_kv = shape[3] if isinstance(shape[3], int) else 8
        dtype = np.float16 if meta.type == "tensor(float16)" else np.float32
        pasts[meta.name] = np.zeros((1, heads, 0, d_kv), dtype=dtype)
    return pasts


def encode_bytes(text: str) -> list[int]:
    return [b + BYTE_OFFSET for b in text.encode("utf-8")] + [EOS_ID]


def decode_tokens(tokens: list[int]) -> str:
    return bytes((t - BYTE_OFFSET) % 256 for t in tokens if t >= BYTE_OFFSET).decode(
        "utf-8", errors="replace"
    )


def greedy_plain(enc, dec, text: str, max_len: int = 256) -> list[int]:
    ids = np.array([encode_bytes(text)], dtype=np.int64)
    if ids.shape[1] == 1:
        return []
    hidden = enc.run(None, {"input_ids": ids})[0]
    dec_ids = np.array([[PAD_ID]], dtype=np.int64)
    gen: list[int] = []
    for _ in range(max_len):
        logits = dec.run(None, {"input_ids": dec_ids, "encoder_hidden_states": hidden})[0]
        nxt = int(np.argmax(logits[0, -1]))
        if nxt == EOS_ID:
            break
        gen.append(nxt)
        dec_ids = np.concatenate([dec_ids, np.array([[nxt]], dtype=np.int64)], axis=1)
    return gen


def greedy_kv(enc, kv, text: str, max_len: int = 256) -> list[int]:
    ids = np.array([encode_bytes(text)], dtype=np.int64)
    if ids.shape[1] == 1:
        return []
    hidden = enc.run(None, {"input_ids": ids})[0]
    pasts = zero_pasts(kv)
    out_names = [o.name for o in kv.get_outputs()]
    current = np.array([[PAD_ID]], dtype=np.int64)
    gen: list[int] = []
    for _ in range(max_len):
        outputs = kv.run(
            None, {"input_ids": current, "encoder_hidden_states": hidden, **pasts}
        )
        results = dict(zip(out_names, outputs, strict=True))
        token = int(np.argmax(results["logits"][0, -1]))
        if token == EOS_ID:
            break
        gen.append(token)
        pasts = {n: results[n.replace("past_", "present_", 1)] for n in pasts}
        current = np.array([[token]], dtype=np.int64)
    return gen


def forced_logits(enc, dec, source: str, target_ids: list[int]) -> np.ndarray:
    ids = np.array([encode_bytes(source)], dtype=np.int64)
    hidden = enc.run(None, {"input_ids": ids})[0]
    dec_ids = np.array([[PAD_ID] + target_ids[:-1]], dtype=np.int64)
    has_past = any(i.name.startswith("past_") for i in dec.get_inputs())
    if has_past:
        out_names = [o.name for o in dec.get_outputs()]
        out = dec.run(
            None,
            {"input_ids": dec_ids, "encoder_hidden_states": hidden, **zero_pasts(dec)},
        )
        return np.asarray(dict(zip(out_names, out, strict=True))["logits"][0], dtype="float64")
    return np.asarray(
        dec.run(None, {"input_ids": dec_ids, "encoder_hidden_states": hidden})[0][0],
        dtype="float64",
    )


def edit_distance(a, b) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def cer(pred: str, gold: str) -> float:
    if not gold:
        return 0.0 if not pred else 1.0
    return edit_distance(list(pred), list(gold)) / len(gold)


def per_tok(pred: str, gold: str) -> float:
    p, g = pred.split(), gold.split()
    if not g:
        return 0.0 if not p else 1.0
    return edit_distance(p, g) / len(g)


def sample(rows, n: int, seed: int = 42):
    if n >= len(rows):
        return rows
    idx = list(range(len(rows)))
    random.Random(seed).shuffle(idx)
    return [rows[i] for i in sorted(idx[:n])]


def margin_analysis(pairs, ref_enc, ref_dec, cand_enc, cand_dec, max_len=256):
    """pairs: list of (source, target). Returns the WO20u flip report."""
    margins_c, flips_c, kld_sum, tokens = [], [], 0.0, 0
    t = time.time()
    for source, target in pairs:
        ids = encode_bytes(target)[:max_len]
        if len(ids) < 2:
            continue
        ref = forced_logits(ref_enc, ref_dec, source, ids)
        got = forced_logits(cand_enc, cand_dec, source, ids)
        n = min(len(ref), len(got))
        ref, got = ref[:n], got[:n]
        top2 = np.sort(ref, axis=-1)[:, -2:]
        margins = top2[:, 1] - top2[:, 0]
        flips = ref.argmax(-1) != got.argmax(-1)
        logp_ref = ref - ref.max(-1, keepdims=True)
        logp_got = got - got.max(-1, keepdims=True)
        p_ref = np.exp(logp_ref)
        logp_ref -= np.log(np.clip(p_ref.sum(-1, keepdims=True), 1e-30, None))
        p_got = np.exp(logp_got)
        logp_got -= np.log(np.clip(p_got.sum(-1, keepdims=True), 1e-30, None))
        kld_sum += float((p_ref * (logp_ref - logp_got)).sum())
        margins_c.append(margins)
        flips_c.append(flips)
        tokens += int(n)
    margins = np.concatenate(margins_c)
    flips = np.concatenate(flips_c)
    p10 = float(np.quantile(margins, 0.10))
    n_flips = int(flips.sum())
    confident = int((margins[flips] >= p10).sum()) if n_flips else 0
    return {
        "tokens": tokens,
        "flip_rate": round(n_flips / max(tokens, 1), 6),
        "confident_flip_rate": round(confident / max(tokens, 1), 6),
        "confident_flips": confident,
        "flip_low_margin_share": round(
            float((margins[flips] < p10).mean()) if n_flips else 0.0, 4
        ),
        "margin_p10": round(p10, 4),
        "margin_p50": round(float(np.quantile(margins, 0.50)), 4),
        "kld_mean": round(kld_sum / max(tokens, 1), 8),
        "elapsed_s": round(time.time() - t, 2),
    }


def decode_and_score(rows, enc, dec, greedy, max_len=256):
    t = time.time()
    outs, ids = [], []
    for src, _tgt in rows:
        toks = greedy(enc, dec, src, max_len)
        ids.append(toks)
        outs.append(decode_tokens(toks))
    dt = time.time() - t
    return {
        "decode_s": round(dt, 2),
        "s_per_row": round(dt / max(len(rows), 1), 4),
        "row_mean_cer_char_pct": round(
            100 * sum(cer(o, g) for o, (_, g) in zip(outs, rows, strict=True)) / len(rows), 4
        ),
        "row_mean_per_token_pct": round(
            100 * sum(per_tok(o, g) for o, (_, g) in zip(outs, rows, strict=True)) / len(rows), 4
        ),
        "outputs": outs,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/tmp/wo104")
    ap.add_argument(
        "--clean-test",
        default="/ckpt/run-080-thai-evalclean/tha-phonemic-test-clean.jsonl",
    )
    ap.add_argument("--kaikki-test", default="/job/kaikki-test.jsonl")
    ap.add_argument("--a-margin-rows", type=int, default=500)
    ap.add_argument("--a-decode-rows", type=int, default=100)
    ap.add_argument("--b-rows", type=int, default=600)
    ap.add_argument("--out", default="/ckpt/wo104-feas/report.json")
    args = ap.parse_args()
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    out_path = Path(args.out)
    report: dict = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": platform.platform(),
        "python": platform.python_version(),
        "onnxruntime": ort.__version__,
        "cpu_count": os.cpu_count(),
    }

    def save():
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")

    # =====================================================================
    # Part A — fresh q4 export of tha-phonemic-1.0 (fp32 reference)
    # =====================================================================
    fp32_zip = download(URLS["fp32"][0], work / "tha-phonemic-1.0.zip", URLS["fp32"][1])
    extract(fp32_zip, work / "fp32")
    q4dir = work / "q4"
    q4dir.mkdir(exist_ok=True)
    sizes = {}
    t = time.time()
    for name in ("encoder.onnx", "decoder.onnx"):
        src = work / "fp32" / name
        dst = q4dir / name
        t0 = time.time()
        quantize_int4(src, dst)
        sizes[name] = {
            "fp32": src.stat().st_size,
            "int4": dst.stat().st_size,
            "quantize_s": round(time.time() - t0, 1),
        }
        log(f"quantized {name} {sizes[name]}")
    q4_zip = work / "tha-phonemic-1.0-int4-feas.zip"
    meta = (work / "fp32" / "metadata.yaml").read_text(encoding="utf-8")
    meta = meta.replace("precision: fp32", "precision: int4")
    meta += "sha256:\n"
    for name in ("encoder.onnx", "decoder.onnx"):
        meta += f"  {name}: {sha256(q4dir / name)}\n"
    with zipfile.ZipFile(q4_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("metadata.yaml", meta)
        for name in ("encoder.onnx", "decoder.onnx"):
            zf.write(q4dir / name, name)
        zf.writestr("README.md", "WO104 feasibility int4 export (not a release)\n")
    report["part_a_fresh_q4"] = {
        "model": "tha-phonemic-1.0 (ByT5-small, run-080 v6a; plain decoder)",
        "fp32_zip_bytes": fp32_zip.stat().st_size,
        "fp32_zip_sha256": URLS["fp32"][1],
        "member_sizes": sizes,
        "quantize_total_s": round(time.time() - t, 1),
        "int4_zip_bytes": q4_zip.stat().st_size,
    }
    log("q4 export:", report["part_a_fresh_q4"])
    save()

    with open(args.clean_test, encoding="utf-8") as fh:
        clean = [json.loads(line) for line in fh if line.strip()]
    rows_a = sample([(r["word"], r["phonemic"]) for r in clean], args.a_margin_rows, seed=42)
    rows_a_decode = rows_a[: args.a_decode_rows]
    report["part_a_fresh_q4"]["eval_slice"] = {
        "file": args.clean_test, "rows_total": len(clean),
        "margin_rows": len(rows_a), "decode_rows": len(rows_a_decode), "seed": 42,
    }
    t = time.time()
    enc32 = make_session(work / "fp32" / "encoder.onnx")
    dec32 = make_session(work / "fp32" / "decoder.onnx")
    enc4 = make_session(q4dir / "encoder.onnx")
    dec4 = make_session(q4dir / "decoder.onnx")
    report["part_a_fresh_q4"]["session_create_s"] = round(time.time() - t, 1)
    save()
    log("sessions ready; margin analysis...")
    rep_flip = margin_analysis(rows_a, enc32, dec32, enc4, dec4, 256)
    log("flip:", rep_flip)
    report["part_a_fresh_q4"]["flip"] = rep_flip
    save()
    log("greedy plain decode...")
    d32 = decode_and_score(rows_a_decode, enc32, dec32, greedy_plain, 256)
    d4 = decode_and_score(rows_a_decode, enc4, dec4, greedy_plain, 256)
    agree = sum(
        1 for a, b in zip(d32["outputs"], d4["outputs"], strict=True) if a == b
    )
    d32.pop("outputs")
    d4.pop("outputs")
    cer_delta = round(abs(d4["row_mean_cer_char_pct"] - d32["row_mean_cer_char_pct"]), 4)
    report["part_a_fresh_q4"]["decode"] = {
        "fp32": d32, "int4": d4,
        "row_exact_agree": agree, "row_exact_agreement": round(agree / len(rows_a_decode), 6),
        "cer_delta_pp": cer_delta,
        "samples_ge_gate_floor": len(rows_a_decode) >= 500,
    }
    report["part_a_fresh_q4"]["gates"] = {
        "cer_delta_gate_int4_pp": CER_GATE_INT4_PP,
        "cer_delta_within_limit": cer_delta <= CER_GATE_INT4_PP,
        "cer_gate_pass": cer_delta <= CER_GATE_INT4_PP and len(rows_a_decode) >= 500,
        "confident_flip_gate": CONFIDENT_FLIP_GATE,
        "flip_gate_pass": rep_flip["confident_flip_rate"] <= CONFIDENT_FLIP_GATE,
    }
    log("part A decode:", report["part_a_fresh_q4"]["decode"], report["part_a_fresh_q4"]["gates"])
    save()

    # =====================================================================
    # Part B — shipped KV pair tha-g2p-small-1.0 int8 vs int4
    # =====================================================================
    int8_zip = download(URLS["int8"][0], work / "tha-g2p-small-1.0-int8.zip", URLS["int8"][1])
    int4_zip = download(URLS["int4"][0], work / "tha-g2p-small-1.0-int4.zip", URLS["int4"][1])
    extract(int8_zip, work / "int8")
    extract(int4_zip, work / "int4")
    with open(args.kaikki_test, encoding="utf-8") as fh:
        kaikki = [json.loads(line) for line in fh if line.strip()]
    rows_b = sample([(r["src"], r["tgt"]) for r in kaikki], args.b_rows, seed=42)
    e8 = make_session(work / "int8" / "encoder.onnx")
    k8 = make_session(work / "int8" / "decoder-kv.onnx")
    k4s = make_session(work / "int4" / "decoder-kv.onnx")
    e4 = make_session(work / "int4" / "encoder.onnx")
    dl8 = decode_and_score(rows_b, e8, k8, greedy_kv, 256)
    dl4 = decode_and_score(rows_b, e4, k4s, greedy_kv, 256)
    agree_b = sum(
        1 for a, b in zip(dl8["outputs"], dl4["outputs"], strict=True) if a == b
    )
    dl8.pop("outputs")
    dl4.pop("outputs")
    fl_b = margin_analysis(rows_b, e8, k8, e4, k4s, 256)
    cer_delta_b = round(abs(dl4["row_mean_cer_char_pct"] - dl8["row_mean_cer_char_pct"]), 4)
    report["part_b_shipped_kv_pair"] = {
        "model": "tha-g2p-small-1.0 (ByT5-small, run-003; KV decoder)",
        "int8_zip_bytes": int8_zip.stat().st_size,
        "int4_zip_bytes": int4_zip.stat().st_size,
        "int8_zip_sha256": URLS["int8"][1],
        "int4_zip_sha256": URLS["int4"][1],
        "eval_slice": {
            "file": args.kaikki_test, "rows_total": len(kaikki),
            "sample_rows": len(rows_b), "seed": 42,
        },
        "decode": {
            "int8": dl8, "int4": dl4,
            "row_exact_agree": agree_b,
            "row_exact_agreement": round(agree_b / len(rows_b), 6),
            "cer_delta_pp": cer_delta_b,
        },
        "flip": fl_b,
        "gates": {
            "cer_delta_gate_int4_pp": CER_GATE_INT4_PP,
            "cer_gate_pass": cer_delta_b <= CER_GATE_INT4_PP and len(rows_b) >= 500,
            "confident_flip_gate": CONFIDENT_FLIP_GATE,
            "flip_gate_pass": fl_b["confident_flip_rate"] <= CONFIDENT_FLIP_GATE,
        },
    }
    log("part B:", report["part_b_shipped_kv_pair"])
    save()
    print(json.dumps(report, indent=1, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
