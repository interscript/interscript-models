"""WO69 B8 — candidate IMF export + parity + golden + conformance vectors.

One model per job (B8_MODEL=vie-diac|mya-latn|mlt-g2p):

  - reads /ckpt/<run>/best (the trained ByT5-small checkpoint) and
    /ckpt/<run>/test.jsonl (sha256 asserted against the corpus pin);
  - exports fp32 graphs via imf.export.export_graphs (encoder, decoder,
    decoder-kv; opset 14) and builds the fp32 + int8 candidate zips
    (int8 = house quantize_int8 on the decoder graphs only, head matmuls
    kept fp32; encoder stays fp32);
  - runs the torch reference greedy decode and the ORT single-row greedy
    decode of both zips over the parity slice (first N test rows,
    N >= 500), measures CER deltas and row flips, writes the parity
    block into the int8 zip (strict-validated);
  - writes golden tokens (int8 arm) and the frozen conformance vectors
    (first VECTOR_ROWS slice rows, `out` = shipped int8 decode);
  - records verdict.json, SHA256SUMS.txt and EXPORT_DONE under
    /ckpt/wo69-b8/<recipe>/.

Candidate ids carry the `-cand-0.0` placeholder (the IMF schema requires
a trailing major.minor; the release version is owner-stated — no release,
tag or version is chosen here).

Env: B8_MODEL (required), CKPT (/ckpt).
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
from pathlib import Path

CKPT = Path(os.environ.get("CKPT", "/ckpt"))
OUT_ROOT = CKPT / "wo69-b8"
WORK = Path("/tmp/wo69-b8-work")
MAXLEN = 512  # decode budget (runtime contract; all targets <= 411 B)
FLIP_GATE = 0.01
SEED = 42

MODELS = {
    "vie-diac": {
        "id": "vie-vocalized-cand-0.0",
        "run": "run-102-vie-diac",
        "task": "diacritization",
        "source_script": "Latn",
        "target": "Latn",
        "lang": "vie",
        "test_sha256": (
            "be78a04d8f720b55d6a1a04520b56a6bed4565af326ce8e9716aaa282dbd7844"),
        "test_rows": 1427,
        "slice_rows": 600,
        "vectors": 12,
        "anchor": (
            "wo69-b8a-vietnamese-diacritization-vie-diac-issue-636-2027-01-01"),
        "metric_protocol": (
            "row-mean raw-char CER, greedy num_beams=1 bs 16; "
            "1,427-row test split"),
    },
    "mya-latn": {
        "id": "mya-latn-cand-0.0",
        "run": "run-103-mya-latn",
        "task": "translit",
        "source_script": "Mymr",
        "target": "Latn",
        "lang": "mya",
        "test_sha256": (
            "cb0faa0694d56894157d444e96c1d3e61bcce65509b24984571fb4cfd471b45d"),
        "test_rows": 642,
        "slice_rows": 642,
        "vectors": 12,
        "anchor": (
            "wo69-b8b-burmese-romanization-mya-latn-issue-636-2027-01-01"),
        "metric_protocol": (
            "row-mean raw-char CER and token PER (whitespace BGN/PCGN "
            "tokens), greedy num_beams=1 bs 16; pre-registered 642-row "
            "test split (sha256(line_id) mod 4 == 0)"),
    },
    "mlt-g2p": {
        "id": "mlt-phonemic-cand-0.0",
        "run": "run-104-mlt-g2p",
        "task": "g2p",
        "source_script": "Latn",
        "target": "IPA",
        "lang": "mlt",
        "test_sha256": (
            "e9b2be76c9018cf5465b2f3ec0a8158f6179e78c61148a1774381440a6d122c2"),
        "test_rows": 1308,
        "slice_rows": 600,
        "vectors": 12,
        "anchor": (
            "wo69-b8c-maltese-g2p-mlt-g2p-issue-636-2027-01-01"),
        "metric_protocol": (
            "row-mean raw-char CER and IPA phoneme-token PER, greedy "
            "num_beams=1 bs 16; 1,308-word test split (sha256(word) mod "
            "10 == 0)"),
    },
}


def log(msg: str) -> None:
    print(f"[wo69-b8] {msg}", flush=True)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_test(test_path: Path, want_sha: str) -> list[tuple[str, str]]:
    got = sha256_file(test_path)
    assert got == want_sha, f"{test_path}: sha256 {got} != pinned {want_sha}"
    rows = [json.loads(line) for line in
            test_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    pairs = [(str(r["src"]).strip(), str(r["tgt"]).strip()) for r in rows]
    assert all(s and t for s, t in pairs), "empty test row"
    return pairs


def read_resume(path: Path) -> dict[int, list[int]]:
    done: dict[int, list[int]] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                done[int(row["i"])] = row["tokens"]
    return done


def onnx_decode_all(enc, kv, srcs: list[str], max_len: int, path: Path) -> list[list[int]]:
    """Single-row greedy decode of every source, append-resumable."""
    from imf.export import onnx_greedy_kv

    done = read_resume(path)
    results: list[list[int]] = [[] for _ in srcs]
    with path.open("a", encoding="utf-8") as fh:
        for i, src in enumerate(srcs):
            if i in done:
                results[i] = done[i]
                continue
            tokens = onnx_greedy_kv(enc, kv, src, max_len)
            results[i] = tokens
            fh.write(json.dumps({"i": i, "tokens": tokens}) + "\n")
            if i % 25 == 0:
                fh.flush()
    return results


def torch_batched_generate(model, tok, srcs: list[str], max_len: int,
                           bf16: bool) -> list[str]:
    """Torch greedy generate (the quality-protocol decode arm).

    Batched bs 16 with the tokenizer's attention mask; the encoder input is
    never truncated (MAXLEN is the decode budget only). ``bf16`` selects the
    training-protocol precision (CUDA autocast); otherwise fp32.
    """
    import torch

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    m = model.to(device).eval()
    results: list[str] = []
    with torch.no_grad():
        for i in range(0, len(srcs), 16):
            enc = tok(srcs[i:i + 16], return_tensors="pt",
                      padding=True).to(device)
            if bf16:
                with torch.autocast(device.type, torch.bfloat16):
                    gen = m.generate(**enc, max_new_tokens=max_len,
                                     num_beams=1)
            else:
                gen = m.generate(**enc, max_new_tokens=max_len, num_beams=1)
            results.extend(tok.batch_decode(gen, skip_special_tokens=True))
    return results


def main() -> None:
    model_key = os.environ.get("B8_MODEL", "").strip()
    if model_key not in MODELS:
        raise SystemExit(f"B8_MODEL must be one of {sorted(MODELS)}")
    cfg = MODELS[model_key]
    run = cfg["run"]
    out = OUT_ROOT / model_key
    (out / "golden").mkdir(parents=True, exist_ok=True)
    work = WORK / model_key
    work.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    test_path = CKPT / run / "test.jsonl"
    pairs = load_test(test_path, cfg["test_sha256"])
    assert len(pairs) == cfg["test_rows"], (
        f"test rows {len(pairs)} != pinned {cfg['test_rows']}")
    slice_pairs = pairs[: cfg["slice_rows"]]
    srcs = [s for s, _g in slice_pairs]
    golds = [g for _s, g in slice_pairs]
    n = len(slice_pairs)
    log(f"{model_key}: test {len(pairs)} rows sha ok; parity slice {n}")

    verdict_path = CKPT / run / "verdict.json"
    train_verdict = json.loads(verdict_path.read_text(encoding="utf-8"))
    log(f"train verdict: {json.dumps({k: train_verdict.get(k) for k in ('cer', 'per', 'word_acc', 'verdict')})}")

    # ---------------- checkpoint (local copy, then load) ----------------
    ckpt_dir = CKPT / run / "best"
    local_ckpt = Path("/tmp") / f"wo69-b8-{model_key}-best"
    if not local_ckpt.exists():
        shutil.copytree(ckpt_dir, local_ckpt)
    state = local_ckpt / "model.safetensors"
    state_sha = sha256_file(state) if state.exists() else ""
    log(f"checkpoint {ckpt_dir} (model.safetensors sha256 {state_sha or 'n/a'})")

    from imf.export import (
        decode_tokens,
        export_graphs,
        head_matmul_names,
        load_byte_seq2seq,
        quantize_int8,
    )
    from imf.pack import pack_zip
    from imf.parity import ParityReport, _sessions_from_zip, write_parity
    from transformers import AutoTokenizer
    from imf.schema import Metric, ModelMetadata
    from imf.text_metrics import char_error_rate
    from imf.validator import validate_zip

    import torch
    torch.manual_seed(SEED)
    model = load_byte_seq2seq(local_ckpt)
    model.eval()
    log(f"model loaded vocab={model.config.vocab_size}")

    # ---------------- graphs + zips ----------------
    graphs_dir = work / "graphs"
    graphs = export_graphs(model, graphs_dir)
    log("fp32 graphs exported " + ", ".join(sorted(graphs)))

    trained_from = (
        f"{run}/best (model.safetensors sha256 {state_sha}): "
        "google/byt5-small, WO69 B8 community-intake proof "
        f"({model_key}); train verdict cer={train_verdict.get('cer')} "
        f"per={train_verdict.get('per')} word_acc={train_verdict.get('word_acc')} "
        f"({train_verdict.get('verdict')}); candidate export — version "
        "owner-stated, no release"
    )

    def meta_for(precision: str) -> ModelMetadata:
        metrics = [
            Metric(
                name="cer",
                value=float(train_verdict["cer"]),
                protocol=cfg["metric_protocol"],
                source=(
                    "interscript/interscript-models "
                    f"docs/RESULTS.md#{cfg['anchor']}"),
            ),
        ]
        if "per" in train_verdict:
            metrics.append(
                Metric(
                    name="per",
                    value=float(train_verdict["per"]),
                    protocol=(
                        cfg["metric_protocol"]
                        + f"; PER convention {train_verdict.get('per_convention')}"),
                    source=(
                        "interscript/interscript-models "
                        f"docs/RESULTS.md#{cfg['anchor']}"),
                ),
            )
        if "word_acc" in train_verdict:
            metrics.append(
                Metric(
                    name="word_acc",
                    value=float(train_verdict["word_acc"]),
                    protocol="exact-match fraction on the test split",
                    source=(
                        "interscript/interscript-models "
                        f"docs/RESULTS.md#{cfg['anchor']}"),
                ),
            )
        return ModelMetadata(
            format="imf-v1",
            id=cfg["id"],
            task=cfg["task"],
            source_script=cfg["source_script"],
            target=cfg["target"],
            tokenizer="bytes",
            opset=14,
            decoder="kv",
            precision=precision,
            license="BSD-3-Clause",
            trained_from=trained_from,
            metrics=tuple(metrics),
        )

    readme = (
        f"# {cfg['id']}\n\n"
        f"Candidate IMF v1 artifact (WO69 B8, `{model_key}`, task "
        f"`{cfg['task']}`, {cfg['source_script']} -> {cfg['target']}) — "
        "community-intake proof model. ByT5-small byte-level tokenizer "
        "(pad=0, EOS=1, byte b -> id b+3), decoder: kv, greedy decode, "
        f"max_new_tokens {MAXLEN}.\n\n"
        f"Trained from: {trained_from}\n"
        "License: BSD-3-Clause (weights); the training corpus is "
        "recorded in interscript-models corpora/.\n\n"
        "Candidate only — no release; the version/model id is owner-stated.\n"
    )

    zips: dict[str, Path] = {}
    for precision in ("fp32", "int8"):
        pdir = work / precision
        pdir.mkdir(parents=True, exist_ok=True)
        for name, src in graphs.items():
            dst = pdir / name
            if precision == "fp32":
                dst.write_bytes(src.read_bytes())
            elif name == "encoder.onnx":
                shutil.copy(src, dst)  # int8 arm keeps the encoder fp32
            else:
                quantize_int8(src, dst, nodes_to_exclude=head_matmul_names(src))
        fname = f"{cfg['id']}-{precision}.zip"
        z = out / fname
        pack_zip(pdir, meta_for(precision), readme, z)
        zips[precision] = z
        log(f"exported {precision}: {fname} {z.stat().st_size} B")

    # ---------------- parity decode (torch arms + ONNX arms) ----------------
    tok = AutoTokenizer.from_pretrained(str(local_ckpt))
    log(f"torch fp32 generate ({n} rows, maxlen {MAXLEN})")
    ref_strs = torch_batched_generate(model, tok, srcs, MAXLEN, bf16=False)
    log("torch fp32 generate done")
    log(f"torch bf16 generate ({n} rows, maxlen {MAXLEN})")
    bf_strs = torch_batched_generate(model, tok, srcs, MAXLEN, bf16=True)
    log("torch bf16 generate done")

    t32 = onnx_decode_all(*_sessions_from_zip(zips["fp32"]), srcs, MAXLEN,
                          work / "fp32.jsonl")
    log("fp32 onnx decode done")
    t8 = onnx_decode_all(*_sessions_from_zip(zips["int8"]), srcs, MAXLEN,
                         work / "int8.jsonl")
    log("int8 onnx decode done")

    o32_strs = [decode_tokens(t) for t in t32]
    o8_strs = [decode_tokens(t) for t in t8]

    cer_ref_sum = cer_f32_sum = cer_i8_sum = cer_bf_sum = 0.0
    flips = sanity_flips = token_mismatches = 0
    agree_ref_ort = 0
    agree_bf16_ort = 0
    for i in range(n):
        r32, rbf, a32, a8 = ref_strs[i], bf_strs[i], o32_strs[i], o8_strs[i]
        if t8[i] != t32[i]:
            flips += 1
        if a32 != r32:
            sanity_flips += 1
        if a8 != r32:
            token_mismatches += 1
        if a8 == r32:
            agree_ref_ort += 1
        if a8 == rbf:
            agree_bf16_ort += 1
        cer_ref_sum += char_error_rate(r32, golds[i])
        cer_f32_sum += char_error_rate(a32, golds[i])
        cer_i8_sum += char_error_rate(a8, golds[i])
        cer_bf_sum += char_error_rate(rbf, golds[i])

    cer_ref_pp = round(100.0 * cer_ref_sum / n, 4)
    cer_f32_pp = round(100.0 * cer_f32_sum / n, 4)
    cer_i8_pp = round(100.0 * cer_i8_sum / n, 4)
    cer_bf_pp = round(100.0 * cer_bf_sum / n, 4)
    delta_f32 = round(abs(cer_f32_pp - cer_ref_pp), 4)
    delta_i8 = round(abs(cer_i8_pp - cer_ref_pp), 4)
    flip_rate = round(flips / n, 6)
    gate_pass = delta_i8 <= 2.0 and flip_rate <= FLIP_GATE and n >= 500

    # house parity-Gate JSON shape (`isxml gate --parity`): ort_single_cer is
    # the ORT single-row CER on a 0-1 scale; single_vs_batched_agree is the
    # torch-reference vs ORT single-row row agreement; agree_bf16_ort is the
    # bf16 torch vs ORT single-row row agreement (three-way probe).
    parity_json = {
        "ort_single_cer": round(cer_i8_sum / n, 5),
        "single_vs_batched_agree": round(agree_ref_ort / n, 4),
        "agree_bf16_ort": round(agree_bf16_ort / n, 4),
        "samples": n,
        "precision": "int8",
        "cer_torch_reference": round(cer_ref_sum / n, 5),
        "cer_torch_bf16": round(cer_bf_sum / n, 5),
        "cer_fp32_ort": round(cer_f32_sum / n, 5),
        "cer_int8_ort": round(cer_i8_sum / n, 5),
        "single_vs_batched_agree_note": (
            "torch batched-mask greedy generate (fp32, bs 16) vs ORT int8 "
            "single-row decode, row-exact agreement"),
        "agree_bf16_ort_note": (
            "torch batched-mask greedy generate (bf16 autocast, bs 16) vs "
            "ORT int8 single-row decode, row-exact agreement"),
    }
    (out / "parity.json").write_text(json.dumps(parity_json, indent=1))

    verdict: dict = {
        "run": model_key,
        "model_id": cfg["id"],
        "candidate": True,
        "maxlen": MAXLEN,
        "checkpoint": {"path": f"isx-training:/{run}/best",
                       "model_safetensors_sha256": state_sha},
        "slice": {
            "source": f"isx-training:/{run}/test.jsonl first {n} rows",
            "test_sha256": cfg["test_sha256"],
            "rows": n,
        },
        "train_verdict": train_verdict,
        "gates": {"cer_delta_pp_max": 2.0, "flip_rate_max": FLIP_GATE,
                  "min_samples": 500},
        "torch_reference_vs_gold_cer_pp": cer_ref_pp,
        "torch_bf16_vs_gold_cer_pp": cer_bf_pp,
        "fp32_zip_vs_gold_cer_pp": cer_f32_pp,
        "int8_zip_vs_gold_cer_pp": cer_i8_pp,
        "fp32_parity_sanity_delta_pp": delta_f32,
        "int8_parity_cer_delta_pp": delta_i8,
        "int8_parity_gate_pass": delta_i8 <= 2.0 and n >= 500,
        "single_vs_batched_agree": round(agree_ref_ort / n, 4),
        "agree_bf16_ort": round(agree_bf16_ort / n, 4),
        "row_flips_int8_vs_fp32": flips,
        "row_flip_rate": flip_rate,
        "flip_gate_pass": flip_rate <= FLIP_GATE,
        "fp32onnx_vs_torch_sanity_flips": sanity_flips,
        "token_mismatches_int8_vs_torch": token_mismatches,
        "gate_pass": gate_pass,
    }
    log(f"GATE {'PASS' if gate_pass else 'FAIL'} delta_i8={delta_i8}pp "
        f"flips={flip_rate} sanity_flips={sanity_flips}")

    # parity block into the shipped int8 zip (strict-validated)
    report = ParityReport(
        samples=n,
        cer_reference=cer_ref_pp,
        cer_onnx=cer_i8_pp,
        cer_delta=delta_i8,
        token_mismatches=token_mismatches,
        precision="int8",
    )
    try:
        write_parity(zips["int8"], report)
        log("parity block written + strict validation ok")
    except RuntimeError as e:
        log(f"write_parity FAILED: {e}")
        gate_pass = False
        verdict["write_parity_error"] = str(e)
        verdict["gate_pass"] = False

    # golden from the int8 arm
    golden_path = out / "golden" / f"{cfg['id']}-int8.jsonl"
    with golden_path.open("w", encoding="utf-8") as fh:
        for i, src in enumerate(srcs):
            fh.write(json.dumps({"input": src, "tokens": t8[i]},
                                ensure_ascii=False) + "\n")
    verdict["golden_rows"] = n

    # frozen conformance vectors (single-row greedy, shipped int8 arm)
    k = cfg["vectors"]
    vectors = {
        "model": cfg["id"],
        "decode": {"mode": "single-row-greedy", "maxlen": MAXLEN},
        "source_slice": {
            "file": f"isx-training:/{run}/test.jsonl (first {n} rows)",
            "test_sha256": cfg["test_sha256"],
            "rows": n,
            "lang": cfg["lang"],
        },
        "candidate": {
            "zip_file": zips["int8"].name,
            "zip_sha256": sha256_file(zips["int8"]),
        },
        "vectors": [
            {"src": srcs[i], "out": decode_tokens(t8[i]), "lang": cfg["lang"]}
            for i in range(min(k, n))
        ],
    }
    vec_path = out / f"{cfg['id']}-vectors.json"
    vec_path.write_text(json.dumps(vectors, indent=1, ensure_ascii=False),
                        encoding="utf-8")
    verdict["vectors_rows"] = len(vectors["vectors"])

    # verify the frozen vectors against the reference runtime decoder
    from pipeline.conformance import ort_single_row_decoder, run_conformance

    conf = run_conformance(vectors, ort_single_row_decoder(zips["int8"]))
    verdict["conformance_checked"] = conf.checked
    verdict["conformance_mismatches"] = len(conf.mismatches)
    verdict["conformance_passed"] = conf.passed
    log(f"conformance {conf.checked - len(conf.mismatches)}/{conf.checked} "
        f"byte-exact")
    if not conf.passed:
        gate_pass = False

    for precision, zp in zips.items():
        r = validate_zip(zp, strict=(precision == "int8"))
        verdict[f"strict_zip_validation_{precision}"] = bool(r.ok)
        if not r.ok:
            gate_pass = False
            log(f"{precision} validation FAILED: {r.errors}")

    verdict["all_pass"] = gate_pass
    verdict["seconds"] = round(time.time() - t0, 1)
    (out / "verdict.json").write_text(json.dumps(verdict, indent=1))
    log("VERDICT " + json.dumps({"all_pass": gate_pass,
                                 "int8_parity_cer_delta_pp": delta_i8,
                                 "row_flip_rate": flip_rate}))

    sums = []
    for p in sorted(out.rglob("*")):
        if p.is_file() and p.name not in ("SHA256SUMS.txt", "EXPORT_DONE"):
            sums.append(f"{sha256_file(p)}  {p.relative_to(out)}")
    (out / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")
    (out / "EXPORT_DONE").write_text("ok\n" if gate_pass else "GATE FAIL\n")
    log(f"done in {verdict['seconds']}s; artifacts at {out}")


if __name__ == "__main__":
    main()
