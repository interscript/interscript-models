#!/usr/bin/env python3
"""WO95 he drift experiment: does the toolchain change the torch-vs-ONNX
crown-protocol drift?

Configs (same model, same 100 fixed windows, same crown decode):
  A. shipped zips (opset 14) on current onnxruntime
  B. re-exported at opset 17 on current onnxruntime
  C. shipped zips on a pinned older onnxruntime (if importable)
Reports per-config: corpus CER of the ONNX decode vs gold + the torch-ref
CER (constant) + the delta. The drift = delta - torch_ref_vs_gold.
"""

import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, "/repo/src")

REPO = Path("/repo")
CKPT_DIR = Path("/ckpt/run-098-multi-vocalized/step-80010/model")
OUT = Path("/ckpt/wo95-drift5")
OUT.mkdir(parents=True, exist_ok=True)
HEB = 384
MAXLEN = 512
ORT_VERSION = subprocess.run(
    ["python3", "-c", "import onnxruntime;print(onnxruntime.__version__)"],
    capture_output=True, text=True).stdout.strip()

import numpy as np
import torch
from shutil import copytree

shm = Path("/dev/shm/run-098-model")
if not shm.exists():
    copytree(CKPT_DIR, shm)
from imf.export import encode_bytes, load_byte_seq2seq, onnx_greedy_kv
from imf.parity import _sessions_from_zip
import torch.nn as nn

# imf.export byte tokenizer constants (ByT5: byte + 3; pad 0, eos 1)
PAD_ID = 0
EOS_ID = 1

torch.manual_seed(42)
model = load_byte_seq2seq(shm)
model.eval()
class FoldedEncoder(nn.Module):
    def __init__(self, enc, prefix_id: int):
        super().__init__()
        self.enc = enc
        self.pid = int(prefix_id)

    def forward(self, input_ids):
        emb = self.enc.embed_tokens(input_ids.to(model.device))
        p = self.enc.embed_tokens(torch.full(
            (input_ids.shape[0], 1), self.pid, dtype=torch.long,
            device=model.device))
        return self.enc(inputs_embeds=torch.cat([p, emb], dim=1))[0]


enc_torch = FoldedEncoder(model.get_encoder(), HEB).eval()
print(f"[drift] model loaded; onnxruntime {ORT_VERSION}", flush=True)

NIKUD = frozenset("ְֱֲֳִֵֶַָֹֺֻּֽֿׁׂ־")


def split_planes(w):
    skel, cur = [], []
    for ch in w:
        if ch in NIKUD:
            cur.append(ch)
            continue
        if cur:
            if not skel:
                skel.append("\x00")
            cur = []
        skel.append(ch)
    if cur:
        if not skel:
            skel.append("\x00")
    return "".join(skel)


def windows(gold):
    gold = gold.replace("|", "").strip()
    if len(gold.encode()) <= 230:
        return [gold]
    words = gold.split()
    wins, cur, n = [], [], 0
    for w in words:
        c = len(w.encode()) + 1
        if cur and n + c > 230:
            wins.append(" ".join(cur))
            cur, n = [], 0
        cur.append(w)
        n += c
    if cur:
        wins.append(" ".join(cur))
    return wins


def window_plan(gold):
    out = []
    for w in windows(gold):
        skel = split_planes(w).replace("\x00", "")
        if skel:
            out.append(skel)
    return out


rows = [json.loads(l) for l in
        (REPO / "conformance/wo20/eval600/heb_eval_600.jsonl")
        .read_text(encoding="utf-8").splitlines() if l.strip()]
# 100 windows: stratified — rows 0-14 (short), 290-304 (mid), 575-589 (long)
pick_rows = rows[0:15] + rows[290:305] + rows[575:590]
plans = [window_plan(r["tgt"]) for r in pick_rows]
golds = [r["tgt"].replace("|", "").strip() for r in pick_rows]
n_win = sum(len(p) for p in plans)
print(f"[drift] {len(pick_rows)} rows -> {n_win} windows", flush=True)


def torch_greedy_folded(model, prefix_id: int, text: str, max_len: int) -> list[int]:
    """The house reference decoder math (imf.parity._torch_greedy_tokens)
    with the language fold applied — identical to training, where the
    tokenizer produced [sentinel] + bytes+3. Verbatim from the export gate."""
    ids = torch.tensor([encode_bytes(text)], dtype=torch.long)
    if ids.shape[1] == 1:
        return []
    enc_mod = model.get_encoder()
    emb = enc_mod.embed_tokens(ids)
    p = enc_mod.embed_tokens(torch.full(
        (1, 1), int(prefix_id), dtype=torch.long, device=ids.device))
    enc = enc_mod(inputs_embeds=torch.cat([p, emb], dim=1))[0]
    dec_ids = torch.tensor([[PAD_ID]], dtype=torch.long)
    outs: list[int] = []
    for _ in range(max_len):
        hidden = model.get_decoder()(
            input_ids=dec_ids, encoder_hidden_states=enc)[0]
        logits = model.lm_head(hidden * (model.config.d_model ** -0.5))
        nxt = int(logits[0, -1].argmax())
        if nxt == EOS_ID:
            break
        outs.append(nxt)
        dec_ids = torch.cat([dec_ids, torch.tensor([[nxt]], dtype=torch.long)], 1)
    return outs


torch_tok_rows = []


def torch_ref_row(srcs):
    """torch decode for one row's windows (token ids kept for lockstep)."""
    tok_rows = [torch_greedy_folded(model, HEB, sk, MAXLEN) for sk in srcs]
    torch_tok_rows.append(tok_rows)
    return [bytes((t - 3) % 256 for t in o).decode("utf-8", errors="replace")
            for o in tok_rows]


def stitch(window_texts, gold):
    import re
    words = gold.split()
    seps = re.findall(r"\s+", gold)
    sep_for = {i: (seps[i] if i < len(seps) else "") for i in range(len(words))}
    rebuilt = []
    for pred in window_texts:
        for w in pred.split():
            wi = sum(len(part.split()) for part in rebuilt)
            rebuilt.append(w + sep_for.get(wi, " "))
    return "".join(rebuilt)


def cer(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1] / max(1, len(a))


print("[drift] torch reference pass ...", flush=True)
t0 = time.time()
torch_rows = [torch_ref_row(p) for p in plans]
per_win = [cer(bytes((t - 3) % 256 for t in o).decode('utf-8', errors='replace'), g)
           for o, g in zip((o for r in torch_tok_rows for o in r),
                          (w for p in plans for w in p))]
print(f'[drift] sanity window0 tokens[:12]={torch_tok_rows[0][0][:12]} len={len(torch_tok_rows[0][0])} head={torch_rows[0][0][:24]!r}', flush=True)
print(f'[drift] torch per-WINDOW cer vs gold window: mean {sum(per_win)/max(1,len(per_win)):.4f} n={len(per_win)} max {max(per_win) if per_win else 0:.4f}', flush=True)
torch_stitched = [stitch(tr, g) for tr, g in zip(torch_rows, golds)]
print(f"[drift] torch done in {time.time()-t0:.0f}s", flush=True)

import onnxruntime as ort


def decode_config(tag, make_sessions, n_win_cap=10**9):
    enc_s, dec_s = make_sessions()
    first_div = []
    """Decode all planned windows with the given session factories."""
    t0 = time.time()
    deltas = []
    n_done = 0
    for pi, (plan, gold, t_stitched) in enumerate(
            zip(plans, golds, torch_stitched)):
        win_texts = []
        for sk, t_toks in zip(plan, torch_tok_rows[pi]):
            toks = onnx_greedy_kv(enc_s, dec_s, sk, MAXLEN)
            first_div.append(next((i for i, (a, b) in enumerate(zip(toks, t_toks)) if a != b),
                                  None if toks == t_toks else min(len(toks), len(t_toks))))
            win_texts.append(bytes((t - 3) % 256 for t in toks).decode(
                "utf-8", errors="replace"))
        o_stitched = stitch(win_texts, gold)
        deltas.append(cer(o_stitched, gold))
        n_done += len(plan)
        print(f"[drift] {tag}: row {pi + 1}/{len(plans)} "
              f"({n_done}/{n_win} windows) cer {deltas[-1]:.4f} "
              f"({time.time()-t0:.0f}s)", flush=True)
    import statistics
    corpus = sum(d * len(g) for d, g in zip(deltas, golds)) / max(
        1, sum(len(g) for g in golds))
    fd = [x for x in first_div if x is not None]
    import statistics as _st
    div = {"n_windows": len(first_div), "n_identical": len(first_div) - len(fd),
           "n_diverged": len(fd), "frac_div_at_0": round(sum(1 for x in fd if x == 0) / max(1, len(fd)), 4),
           "frac_div_le_1": round(sum(1 for x in fd if x <= 1) / max(1, len(fd)), 4),
           "first_div_median": _st.median(fd) if fd else None,
           "first_div_q1": sorted(fd)[len(fd) // 4] if fd else None,
           "first_div_q3": sorted(fd)[3 * len(fd) // 4] if fd else None,
           "first_div_min": min(fd) if fd else None, "first_div_max": max(fd) if fd else None}
    print(f"[drift] {tag} first-divergence vs torch (free-running greedy): {div}", flush=True)
    return {"tag": tag, "first_divergence": div, "rows": len(plans), "windows": n_done,
            "row_mean_cer": round(statistics.mean(deltas), 4),
            "corpus_cer": round(corpus, 4),
            "secs": round(time.time() - t0, 1)}


results = {"ort_version": ORT_VERSION, "configs": {}}

# A: shipped opset-14 zip, current ORT
results["configs"]["A_shipped_opset14_current_ort"] = decode_config(
    "A-shipped", lambda: _sessions_from_zip(
        Path("/ckpt/wo95-ship/multi-vocalized-base-1.0-fp32.zip")))

# torch reference numbers for the same rows
torch_deltas = [cer(ts, g) for ts, g in zip(torch_stitched, golds)]
import statistics
results["torch_reference"] = {
    "row_mean_cer": round(statistics.mean(torch_deltas), 4),
    "corpus_cer": round(sum(d * len(g) for d, g in
                            zip(torch_deltas, golds)) /
                        max(1, sum(len(g) for g in golds)), 4),
}
print(f"[drift] torch ref: {results['torch_reference']}", flush=True)


print(f'[drift] results at {OUT / "drift.json"} (volume mount; no in-job upload)', flush=True)
