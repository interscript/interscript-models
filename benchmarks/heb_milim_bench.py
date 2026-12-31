"""WO70 B9: Hebrew G2P on the external MILIM-Bench protocol.

Runs the Hebrew G2P chain on MILIM-Bench (1,653 sentences / 3,110 target
words / 11 categories; ReNikud, arXiv 2606.20179; MIT, HF
renikud/MILIM-Bench pinned revision) and scores it with the leaderboard
definitions (`src/harness/milim.py`).

The chain is the WO05/WO07 chain of record:
    undotted Hebrew sentence -> shipped vocalization artifact ->
    `interscript.ml.nikud_ipa.nikud_to_ipa` rules -> MILIM phoneme
    normalization (evaluator side). With ``--stress`` the deterministic
    lexical-stress layer v0 (WO07, interscript-py#100) is applied by the
    rules layer; without it no stress mark is produced (WER/exact are
    then structural — every MILIM gold target carries U+02C8).
The plane artifact (`--kind plane`, e.g. heb-vocalized-plane-3.0) is
decoded with its crown protocol (K-pass greedy, 1400-byte skeleton
windows); the IMF generative artifact (`--kind imf`, e.g.
multi-vocalized-base-1.0 he fold) is decoded single-row greedy
(max_len 512, 230-byte skeleton windows). Each row's Text is undotted
first (the plane runtime's translate contract is skeleton input; one
gold row carries stray niqqud).

Target-word alignment: the vocalized sentence is split on whitespace
(1:1 with the input tokens — the plane render preserves every char) and
`nikud_to_ipa` runs on the whole vocalized sentence; its whitespace
tokens map onto the input tokens. If any token renders empty and breaks
that 1:1 map, the row falls back to per-token `nikud_to_ipa` and is
counted in the provenance (`n_fallback_rows`).

The prediction file is the dataset's submission shape: a TSV with one
column, one `index=IPA` cell per gold row in gold order, plus a
provenance JSON. No Hebrew corpus text is printed.

Usage:
  PYTHONPATH=<interscript-py>/src python3 benchmarks/heb_milim_bench.py \\
      --kind plane --model heb-vocalized-plane-3.0-int8-dynamic.zip \\
      --column interscript-plane-3.0 --out preds.tsv
  ... --score-only --preds preds.tsv --column interscript-plane-3.0
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

import harness.milim as milim  # noqa: E402
import harness.nakdimon as nakdimon  # noqa: E402

PLANE_WINDOW_BYTES = 1400  # crown plane protocol
HE_WINDOW_BYTES = 230      # WO95 crown seq2seq protocol (models#495)
IMF_MAX_LEN = 512          # WO95 MAXLEN


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _model_id(zip_path: Path) -> str:
    import zipfile

    import yaml

    with zipfile.ZipFile(zip_path) as zf:
        if "metadata.yaml" in zf.namelist():
            meta = yaml.safe_load(zf.read("metadata.yaml")) or {}
            return str(meta.get("id", ""))
    return ""


def load_model(kind: str, zip_path: Path):
    data = zip_path.read_bytes()
    if kind == "plane":
        from interscript.ml.plane import PlaneModel

        return PlaneModel.from_zip(data)
    if kind == "imf":
        from interscript.ml.model import Model

        return Model(zip_path)
    raise SystemExit(f"unknown model kind: {kind}")


def vocalized_to_ipa_tokens(vocalized: str, *, stress: bool = False) -> tuple[list[str], bool]:
    """Sentence IPA split onto the input tokens; (tokens, aligned_1to1)."""
    from interscript.ml.nikud_ipa import nikud_to_ipa

    voc_tokens = vocalized.split()
    ipa_tokens = nikud_to_ipa(vocalized, stress=stress).split()
    if len(ipa_tokens) == len(voc_tokens):
        return ipa_tokens, True
    return [nikud_to_ipa(token, stress=stress) for token in voc_tokens], False


def predict_plane(
    model, rows: list[milim.MilimRow], *, stress: bool = False
) -> tuple[list[str], int]:
    cells: list[str] = []
    fallbacks = 0
    for row in rows:
        skeleton = nakdimon.strip_marks(row.text)
        vocalized = model.translate(skeleton)
        tokens, aligned = vocalized_to_ipa_tokens(vocalized, stress=stress)
        if not aligned:
            fallbacks += 1
        targets = row.targets
        cells.append(" ".join(f"{i}={tokens[i]}" for i in targets if i < len(tokens)))
    return cells, fallbacks


def predict_imf(
    model, rows: list[milim.MilimRow], *, stress: bool = False
) -> tuple[list[str], int]:
    cells: list[str] = []
    fallbacks = 0
    for row in rows:
        skeleton = nakdimon.strip_marks(row.text)
        windows = nakdimon.split_windows(skeleton, HE_WINDOW_BYTES)
        preds = [model.translate(window, max_len=IMF_MAX_LEN) for window in windows]
        vocalized = nakdimon.stitch_windows(preds, skeleton)
        tokens, aligned = vocalized_to_ipa_tokens(vocalized, stress=stress)
        if not aligned:
            fallbacks += 1
        targets = row.targets
        cells.append(" ".join(f"{i}={tokens[i]}" for i in targets if i < len(tokens)))
    return cells, fallbacks


def write_cells(path: Path, column: str, cells: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        fh.write(f"{column}\n")
        for cell in cells:
            fh.write(cell + "\n")


def read_cells(path: Path) -> list[str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines:
        raise SystemExit(f"empty predictions file: {path}")
    return lines[1:]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--kind", choices=("plane", "imf"), required=True)
    parser.add_argument("--model", type=Path, help="model zip path")
    parser.add_argument(
        "--gold", type=Path, default=None, help="gold.tsv (default: pinned download)"
    )
    parser.add_argument("--column", default="interscript", help="prediction column name")
    parser.add_argument("--out", type=Path, help="prediction TSV to write")
    parser.add_argument(
        "--provenance", type=Path, help="provenance json (default: <out>.provenance.json)"
    )
    parser.add_argument("--score-only", action="store_true")
    parser.add_argument("--preds", type=Path, help="existing prediction TSV (--score-only)")
    parser.add_argument("--limit", type=int, default=0, help="score only the first N rows (smoke)")
    parser.add_argument(
        "--stress",
        action="store_true",
        help="apply the WO07 lexical-stress layer v0 in nikud_to_ipa",
    )
    args = parser.parse_args(argv)

    gold_path = args.gold if args.gold is not None else milim.fetch_gold(
        Path.home() / ".cache" / "heb-milim" / "gold.tsv"
    )
    got = sha256_file(gold_path)
    if got != milim.MILIM_GOLD_SHA256:
        raise SystemExit(f"gold.tsv sha256 mismatch: {got}")
    rows = milim.load_gold(gold_path)
    if len(rows) != milim.MILIM_GOLD_ROWS:
        raise SystemExit(f"gold row count {len(rows)} != {milim.MILIM_GOLD_ROWS}")
    if args.limit:
        rows = rows[: args.limit]

    provenance = {
        "protocol": "milim-bench",
        "protocol_source": milim.MILIM_REPO,
        "protocol_revision": milim.MILIM_REVISION,
        "protocol_license": milim.MILIM_LICENSE,
        "gold_sha256": milim.MILIM_GOLD_SHA256,
        "gold_rows": len(rows),
        "kind": args.kind,
        "chain": (
            "vocalization artifact -> nikud_to_ipa rules (WO07)"
            + (" + stress layer v0" if args.stress else " (no stress)")
            + " -> MILIM normalization"
        ),
        "stress_layer_v0": bool(args.stress),
        "window_bytes": PLANE_WINDOW_BYTES if args.kind == "plane" else HE_WINDOW_BYTES,
        "max_len": None if args.kind == "plane" else IMF_MAX_LEN,
        "column": args.column,
    }

    if args.score_only:
        if not args.preds:
            raise SystemExit("--score-only needs --preds")
        cells = read_cells(args.preds)
        if len(cells) != len(rows):
            raise SystemExit(f"predictions rows {len(cells)} != gold rows {len(rows)}")
        provenance["predictions_file"] = args.preds.name
        provenance["predictions_sha256"] = sha256_file(args.preds)
        fallbacks = None
    else:
        if not args.model or not args.out:
            raise SystemExit("evaluation needs --model and --out")
        t0 = time.time()
        model = load_model(args.kind, args.model)
        provenance["model_file"] = args.model.name
        provenance["model_sha256"] = sha256_file(args.model)
        provenance["model_id"] = _model_id(args.model)
        provenance["model_load_s"] = round(time.time() - t0, 1)
        print(
            f"[model] {provenance['model_id']} sha256={provenance['model_sha256'][:12]}",
            flush=True,
        )
        t0 = time.time()
        if args.kind == "plane":
            cells, fallbacks = predict_plane(model, rows, stress=args.stress)
        else:
            cells, fallbacks = predict_imf(model, rows, stress=args.stress)
        provenance["n_fallback_rows"] = fallbacks
        provenance["generate_s"] = round(time.time() - t0, 1)
        write_cells(args.out, args.column, cells)
        provenance["predictions_file"] = args.out.name
        provenance["predictions_sha256"] = sha256_file(args.out)
        print(
            f"[gen] {len(rows)} rows, {fallbacks} fallback rows, {provenance['generate_s']}s",
            flush=True,
        )

    t0 = time.time()
    scores = milim.score(rows, cells)
    stripped = milim.score(rows, cells, strip_stress=True)
    provenance["score_s"] = round(time.time() - t0, 1)
    provenance["scores"] = scores
    provenance["scores_stress_stripped_informational"] = {
        "micro": stripped["micro"],
        "note": "stress mark U+02C8 removed from ref and hyp; informational "
                "view for a chain that emits no stress (not the MILIM protocol)",
    }
    prov_path = args.provenance or (
        args.out.with_name(args.out.name + ".provenance.json") if args.out else None
    )
    if prov_path is not None:
        prov_path.parent.mkdir(parents=True, exist_ok=True)
        prov_path.write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    m = scores["micro"]
    print(
        json.dumps(
            {
                "wer": round(m["wer"] * 100, 2),
                "cer": round(m["cer"] * 100, 2),
                "exact": round(m["exact"] * 100, 2),
                "items": m["items"],
            }
        ),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
