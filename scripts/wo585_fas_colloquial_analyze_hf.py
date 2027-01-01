# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""WO585 — Persian colloquial-register eval slice: gold-free probe analysis.

Issue #585; owner approval 2027-01-01: colloquial-register eval slice on
the licence-clean/owner-approved `cc-fa-web` source (CommonCrawl terms
owner-reviewed/accepted for evaluation; corpus not republished).

The source is raw web text with NO vocalization gold, so the WO585 per-row
CER / oracle / selection-capture protocol CANNOT be computed on this
slice. This job computes what IS measurable without gold, using the frozen
router (`scripts/fas_router.py` + `scripts/fas_router_lexicon.json` +
`scripts/fas_router_policy.json`, copied to the bucket and sha-pinned
here) and the per-row decodes of both shipped checkpoints
(`wo585_fas_colloquial_infer_hf.py`):

  - router decisions on colloquial/web inputs at the owner-approved
    `default-crown` policy (t=0.98) and the recorded `pooled-optimal`
    alternative (t=0.5): routed-to-poetry rate, score distribution;
  - crown-only / poetry-only / router selections on the same rows:
      * skeleton-edit CER: lev(strip_marks(pred), strip_marks(src)) /
        max(1, len(strip_marks(src))), row-mean (input-preservation error;
        any skeleton edit is a definite error; NOT a diacritic-correctness
        or gold-CER number);
      * exact-skeleton rate;
      * mark density (harakat marks per letter) and output length ratio;
      * cross-model disagreement (exact-match rate, normalized char
        distance crown vs specialist);
  - the same summaries on the overlap-free subset (outside crown train
    445,869 + Ganjoor poetry train 215,067, #612 normalization).

The gold-CER block records status NOT COMPUTABLE and the exact remaining
gate (human-vocalized colloquial gold slice).

Outputs (bucket only; corpus text never enters git):
  /ckpt/wo-585-fas-router/colloquial/colloquial-verdict.json
  /ckpt/wo-585-fas-router/colloquial/SHA256SUMS.txt (updated)
  /ckpt/wo-585-fas-router/colloquial/ANALYZE_DONE

Usage (cpu-xl, detached):
  hf jobs uv run --flavor cpu-xl -d --timeout 4h -s HF_TOKEN \\
    -v hf://buckets/Interscript/isx-training:/ckpt:rw \\
    -e COLLOQUIAL_MANIFEST_SHA=<sha> \\
    -e COLLOQUIAL_INFER_SHA=<sha> \\
    --name wo585-fas-colloquial-analyze \\
    scripts/wo585_fas_colloquial_analyze_hf.py
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(os.environ.get("WO585_COLL_ROOT", "/ckpt"))
OUT = ROOT / "wo-585-fas-router/colloquial"
FROZEN = OUT / "frozen"

SLICE_PATH = OUT / "cc-fa-web-colloquial-eval.jsonl"
MANIFEST_PATH = OUT / "manifest.json"
OVERLAP_PATH = OUT / "overlap.json"
INFER_VERDICT_PATH = OUT / "infer-verdict.json"
CROWN_PREDS = OUT / "preds/crown-colloquial.jsonl"
POETRY_PREDS = OUT / "preds/poetry-colloquial.jsonl"

# Frozen router artifacts (copied from scripts/ at dispatch; sha-pinned).
FROZEN_PINS = {
    "fas_router.py": (
        "d58ad187ba7a55948e900903871ba35cbfdf9c9fb67caa57c8ac968b0207c159"
    ),
    "fas_router_lexicon.json": (
        "dac241b9871d59834d322fed7fc61a6e899e202603fa336b1dac6bf66c7a2321"
    ),
    "fas_router_policy.json": (
        "4b8c8b44264d94a227f8ea7a23d1dc24c03db4e3bf2ae1a7e2666b2e85474613"
    ),
}

# Pinned-eval strip set (marks stripped for src derivation / density).
STRIP_MARKS = frozenset(chr(c) for c in range(0x064B, 0x0653)) | {"\u0670"}
_STRIP_TABLE = str.maketrans("", "", "".join(sorted(STRIP_MARKS)))
ARABIC_LETTER_RANGES = ((0x0621, 0x063A), (0x0641, 0x064A), (0x0671, 0x06D3))
LETTERS = frozenset(
    chr(c) for lo, hi in ARABIC_LETTER_RANGES for c in range(lo, hi + 1)
)


def log(msg: object) -> None:
    print("[wo585-coll-an]", msg, flush=True)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def lev(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(
                prev[j] + 1,
                cur[j - 1] + 1,
                prev[j - 1] + (ca != cb),
            ))
        prev = cur
    return prev[-1]


def strip_marks(text: str) -> str:
    return text.translate(_STRIP_TABLE)


def count_letters(text: str) -> int:
    return sum(1 for c in text if c in LETTERS)


def count_marks(text: str) -> int:
    return sum(1 for c in text if c in STRIP_MARKS)


def update_sums(entries: dict[str, str]) -> None:
    path = OUT / "SHA256SUMS.txt"
    lines: list[str] = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            name = line.split("  ", 1)[1]
            if name not in entries:
                lines.append(line)
    for name, sha in entries.items():
        lines.append(f"{sha}  {name}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def load_frozen_router():
    for name, pin in FROZEN_PINS.items():
        got = sha256_file(FROZEN / name)
        if got != pin:
            raise SystemExit(
                f"PIN FAIL: frozen {name} sha {got} != {pin}"
            )
    spec = importlib.util.spec_from_file_location(
        "fas_router_frozen", FROZEN / "fas_router.py"
    )
    if spec is None or spec.loader is None:
        raise SystemExit("PIN FAIL: cannot load frozen fas_router.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod  # dataclasses need the module registered
    spec.loader.exec_module(mod)
    log(f"frozen router loaded: variant={mod.VARIANT} "
        f"default={mod.DEFAULT_POLICY} "
        f"policies={ {k: v.threshold for k, v in mod.POLICIES.items()} }")
    return mod


def load_jsonl_preds(path: Path, n: int, tag: str) -> list[str]:
    preds: list[str] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            preds.append(str(r.get("pred") or ""))
    if len(preds) != n:
        raise SystemExit(f"PIN FAIL: {tag} preds {len(preds)} != {n}")
    return preds


def pct_stats(vals: list[float]) -> dict:
    vs = sorted(vals)
    n = len(vs)
    if not n:
        return {}
    return {
        "min": round(vs[0], 6),
        "median": round(vs[n // 2], 6),
        "p90": round(vs[min(n - 1, int(n * 0.9))], 6),
        "p95": round(vs[min(n - 1, int(n * 0.95))], 6),
        "p99": round(vs[min(n - 1, int(n * 0.99))], 6),
        "max": round(vs[-1], 6),
        "mean": round(sum(vs) / n, 6),
    }


def main() -> None:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)

    for env_name, path in (
        ("COLLOQUIAL_MANIFEST_SHA", MANIFEST_PATH),
        ("COLLOQUIAL_INFER_SHA", INFER_VERDICT_PATH),
    ):
        expected = os.environ.get(env_name, "").strip()
        if not expected:
            raise SystemExit(f"PIN FAIL: {env_name} env not set")
        got = sha256_file(path)
        if got != expected:
            raise SystemExit(
                f"PIN FAIL: {path.name} sha {got} != {expected}"
            )
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    infer_verdict = json.loads(
        INFER_VERDICT_PATH.read_text(encoding="utf-8")
    )
    got = sha256_file(SLICE_PATH)
    if got != manifest["file"]["sha256"]:
        raise SystemExit("PIN FAIL: slice sha mismatch")
    if sha256_file(OVERLAP_PATH) != _sums_sha("overlap.json"):
        raise SystemExit("PIN FAIL: overlap.json sha mismatch vs SHA256SUMS")
    for rel, sha in infer_verdict["preds"].items():
        if sha256_file(OUT / rel) != sha:
            raise SystemExit(f"PIN FAIL: preds {rel} sha mismatch")
    log("pins ok")

    rows: list[dict] = []
    with SLICE_PATH.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))
    n = len(rows)
    if n != manifest["file"]["rows"] or n != infer_verdict["slice"]["rows"]:
        raise SystemExit("PIN FAIL: row count mismatch")
    srcs = [r["src"] for r in rows]
    pred_c = load_jsonl_preds(CROWN_PREDS, n, "crown")
    pred_p = load_jsonl_preds(POETRY_PREDS, n, "poetry")

    fr = load_frozen_router()
    thresholds = {name: p.threshold for name, p in fr.POLICIES.items()}
    default_name = fr.DEFAULT_POLICY
    scores = [fr.score(s) for s in srcs]
    chosen_default = [s >= thresholds[default_name] for s in scores]
    chosen_pooled = [s >= thresholds["pooled-optimal"] for s in scores]

    # per-row derived arrays
    src_skel = [strip_marks(s).strip() for s in srcs]
    skel_c = [strip_marks(p).strip() for p in pred_c]
    skel_p = [strip_marks(p).strip() for p in pred_p]
    skel_err_c = [lev(a, b) / max(1, len(b))
                  for a, b in zip(skel_c, src_skel, strict=True)]
    skel_err_p = [lev(a, b) / max(1, len(b))
                  for a, b in zip(skel_p, src_skel, strict=True)]
    skel_ok_c = [a == b for a, b in zip(skel_c, src_skel, strict=True)]
    skel_ok_p = [a == b for a, b in zip(skel_p, src_skel, strict=True)]
    dist_cp = [
        lev(a, b) / max(1, len(a), len(b))
        for a, b in zip(pred_c, pred_p, strict=True)
    ]
    match_cp = [a.strip() == b.strip()
                for a, b in zip(pred_c, pred_p, strict=True)]
    skel_eq_cp = [a == b for a, b in zip(skel_c, skel_p, strict=True)]
    bytes_c = [len(p.encode("utf-8")) for p in pred_c]
    bytes_p = [len(p.encode("utf-8")) for p in pred_p]
    log(f"row arrays built n={n}")

    overlap = json.loads(OVERLAP_PATH.read_text(encoding="utf-8"))
    free_c = set(overlap["slice_vs_crown_train"]["overlap_free_indices"])
    free_p = set(overlap["slice_vs_poetry_train"]["overlap_free_indices"])
    free_both = sorted(free_c & free_p)

    def selection_summary(flags: list[bool], indices: list[int]) -> dict:
        """crown-only / poetry-only / router summary over `indices`."""
        k = len(indices)
        routed = sum(1 for i in indices if flags[i])
        sel_err = [skel_err_p[i] if flags[i] else skel_err_c[i]
                   for i in indices]
        sel_ok = [skel_ok_p[i] if flags[i] else skel_ok_c[i]
                  for i in indices]
        sel_pred = [pred_p[i] if flags[i] else pred_c[i]
                    for i in indices]
        sel_bytes = [bytes_p[i] if flags[i] else bytes_c[i]
                     for i in indices]
        sel_marks = sum(count_marks(p) for p in sel_pred)
        sel_letters = sum(count_letters(p) for p in sel_pred)
        len_ratio = [len(p) / max(1, len(srcs[i]))
                     for p, i in zip(sel_pred, indices, strict=True)]
        dist_vs_crown = [
            lev(p, pred_c[i]) / max(1, len(p), len(pred_c[i]))
            for p, i in zip(sel_pred, indices, strict=True)
        ]
        match_vs_crown = sum(
            1 for p, i in zip(sel_pred, indices, strict=True)
            if p.strip() == pred_c[i].strip()
        )
        return {
            "rows": k,
            "routed_to_poetry_rows": routed,
            "routed_to_poetry_rate": round(routed / max(1, k), 6),
            "skeleton_edit_cer_row_mean": round(
                sum(sel_err) / max(1, k), 6),
            "exact_skeleton_rate": round(sum(sel_ok) / max(1, k), 6),
            "mark_density": round(sel_marks / max(1, sel_letters), 8),
            "output_len_ratio_mean": round(
                sum(len_ratio) / max(1, k), 6),
            "output_bytes_ge_256_rows": sum(
                1 for b in sel_bytes if b >= 256),
            "exact_match_vs_crown_rate": round(
                match_vs_crown / max(1, k), 6),
            "mean_char_distance_vs_crown": round(
                sum(dist_vs_crown) / max(1, k), 6),
        }

    all_idx = list(range(n))
    flags_crown = [False] * n
    flags_poetry = [True] * n
    flags_router_default = chosen_default
    flags_router_pooled = chosen_pooled

    selections: dict[str, dict] = {}
    for dataset, indices in (
        ("colloquial_full", all_idx),
        ("colloquial_overlap_free_both_trains", free_both),
    ):
        selections[dataset] = {
            "rows": len(indices),
            "crown_only": selection_summary(flags_crown, indices),
            "poetry_only": selection_summary(flags_poetry, indices),
            "router_default_crown_t098": selection_summary(
                flags_router_default, indices),
            "router_pooled_optimal_t05": selection_summary(
                flags_router_pooled, indices),
        }
        log(f"[eval] {dataset}: rows={len(indices)} "
            f"router_t098="
            f"{selections[dataset]['router_default_crown_t098']['routed_to_poetry_rate']} "
            f"router_t05="
            f"{selections[dataset]['router_pooled_optimal_t05']['routed_to_poetry_rate']}")

    routed_default_idx = [i for i in all_idx if chosen_default[i]]
    routed_pooled_idx = [i for i in all_idx if chosen_pooled[i]]

    def subset_scores(indices: list[int]) -> dict:
        return {
            "rows": len(indices),
            "score_stats": pct_stats([scores[i] for i in indices]),
            "exact_match_crown_vs_poetry_rate": round(
                sum(1 for i in indices if match_cp[i]) / max(1, len(indices)),
                6),
            "mean_char_distance_crown_vs_poetry": round(
                sum(dist_cp[i] for i in indices) / max(1, len(indices)), 6),
            "skeleton_equal_rate": round(
                sum(1 for i in indices if skel_eq_cp[i])
                / max(1, len(indices)), 6),
            "crown_mark_density": round(
                sum(count_marks(pred_c[i]) for i in indices)
                / max(1, sum(count_letters(pred_c[i]) for i in indices)), 8),
            "poetry_mark_density": round(
                sum(count_marks(pred_p[i]) for i in indices)
                / max(1, sum(count_letters(pred_p[i]) for i in indices)), 8),
        }

    router_block = {
        "frozen_router": {
            "variant": fr.VARIANT,
            "default_policy": default_name,
            "thresholds": thresholds,
            "frozen_files_sha256": dict(FROZEN_PINS),
            "policy_record": {
                "status": fr.POLICY_RECORD["status"],
                "owner_decision": fr.POLICY_RECORD["owner_decision"],
                "policies": {
                    name: {
                        "threshold": p.threshold,
                        "kind": p.kind,
                        "evidence": p.evidence,
                    }
                    for name, p in fr.POLICIES.items()
                },
            },
        },
        "scores_all_rows": pct_stats(scores),
        "rows_score_ge_0_5": sum(1 for s in scores if s >= 0.5),
        "rows_score_ge_0_98": sum(1 for s in scores if s >= 0.98),
        "routed_to_poetry": {
            "default-crown (t=0.98)": {
                "rows": len(routed_default_idx),
                "rate": round(len(routed_default_idx) / n, 6),
            },
            "pooled-optimal (t=0.5)": {
                "rows": len(routed_pooled_idx),
                "rate": round(len(routed_pooled_idx) / n, 6),
            },
        },
        "routed_to_poetry_subset": subset_scores(routed_default_idx),
        "reference_operating_points": {
            "poetry_gate": {
                "rows": 3497,
                "routed_to_poetry_rate_t098": 0.699743,
                "routed_to_poetry_rate_t05": 0.94624,
            },
            "docs_clean": {
                "rows": 7621,
                "routed_to_poetry_rate_t098": 0.001443,
                "routed_to_poetry_rate_t05": 0.023225,
            },
            "source": "docs/RESULTS.md WO585; router-verdict.json sha256 "
                      "a29f98eeba885ba8667b4bd4b9092d883ad0b2af02bd99ede19a22bb4fc232cc",
        },
    }

    gold_block = {
        "status": "NOT COMPUTABLE ON cc-fa-web",
        "reason": (
            "cc-fa-web is raw Common Crawl web text with no vocalization "
            "gold: the WO585 per-row CER protocol requires a vocalized "
            "`tgt` reference and the source has none (harakat density "
            f"{manifest['stats']['harakat_density']} — sporadic "
            "orthographic marking only). Crown-only / poetry-only / router "
            "gold-CER rows, the per-row oracle, and selection gain capture "
            "therefore CANNOT be computed on this slice."
        ),
        "remaining_gate": {
            "gate": "human-vocalized colloquial gold slice for the WO66/B5 "
                    "register-hold CER acceptance",
            "what_unblocks_it": [
                "human vocalization (harakat) of a held-out colloquial "
                "sample — e.g. the pinned 2,000-row cc-fa-web slice kept on "
                "the private bucket, or the CC-BY-4.0 "
                "shenasa/persian-colloquial-read-speech prompt set (30 "
                "colloquial prompts) — reviewed against the corpus "
                "licence/reposting terms",
                "owner licence + provenance approval for any candidate "
                "gold source (the only HF colloquial register + "
                "diacritized_text dataset found, "
                "Mousiol/fa_tts_dataset_studio, has no licence metadata "
                "and synthetic/unverified diacritization provenance — "
                "not eligible without review; LLM-generated diacritics "
                "are excluded by the standing no-LLM-teacher law)",
            ],
            "then": "decode both checkpoints + router on the gold slice "
                    "under the WO585 lineage protocol and fill the "
                    "crown-only / poetry-only / oracle / router rows",
        },
    }

    verdict = {
        "issue": "585",
        "campaign": "WO585 Persian colloquial-register eval slice — "
                    "gold-free register/routing probe",
        "status": "PROTOTYPE — owner-approved evaluation slice; no release, "
                  "no version",
        "slice": {
            "source": "cc-fa-web (LicenseRef-CommonCrawl-Terms; "
                      "owner-approved for evaluation 2027-01-01; corpus "
                      "not republished)",
            "manifest_sha256": sha256_file(MANIFEST_PATH),
            "slice_sha256": sha256_file(SLICE_PATH),
            "rows": n,
            "stats": manifest["stats"],
        },
        "infer_verdict_sha256": sha256_file(INFER_VERDICT_PATH),
        "decode_protocol": infer_verdict["protocol"],
        "metrics_without_gold": selections,
        "cross_model_behavior": {
            "all_rows": subset_scores(all_idx),
            "overlap_free_both_trains": subset_scores(free_both),
            "differences_note": (
                "skeleton-edit CER is an input-preservation error measure "
                "(lev(strip_marks(pred), strip_marks(src)) / len(src)), NOT "
                "a diacritic-correctness or gold-CER number: stripping the "
                "marks makes a wrong vocalization with the right letters "
                "invisible (verify against the gold reference rows in "
                "docs/RESULTS.md WO585 where poetry-only has 19.93% CER on "
                "clean docs with ~0.01% skeleton edits)"
            ),
        },
        "router": router_block,
        "gold_cer": gold_block,
        "overlap": {
            "crown_train": {k: overlap["slice_vs_crown_train"][k] for k in
                            ("train_rows", "exact_hit_rows",
                             "window_hit_rows", "overlap_free_rows")},
            "poetry_train": {k: overlap["slice_vs_poetry_train"][k] for k in
                             ("train_rows", "exact_hit_rows",
                              "window_hit_rows", "overlap_free_rows")},
            "overlap_free_both_trains_rows": len(free_both),
            "indices_file": "overlap.json",
        },
        "decontam_vs_pinned_evals": manifest["decontam_vs_pinned_evals"],
        "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "elapsed_s": round(time.time() - t0, 1),
    }
    verdict_path = OUT / "colloquial-verdict.json"
    verdict_path.write_text(
        json.dumps(verdict, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )
    update_sums({"colloquial-verdict.json": sha256_file(verdict_path)})
    (OUT / "ANALYZE_DONE").write_text("ok\n", encoding="utf-8")
    log(f"[done] elapsed={time.time() - t0:.0f}s")


def _sums_sha(name: str) -> str:
    """sha256 of `name` recorded in SHA256SUMS.txt."""
    for line in (OUT / "SHA256SUMS.txt").read_text(
        encoding="utf-8"
    ).splitlines():
        if not line.strip():
            continue
        sha, fname = line.split("  ", 1)
        if fname == name:
            return sha
    raise SystemExit(f"PIN FAIL: {name} not in SHA256SUMS.txt")


if __name__ == "__main__":
    main()
