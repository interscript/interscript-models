"""WO70 B9: Hebrew diacritization on the external Nakdimon protocol.

Runs a shipped Hebrew model over the Nakdimon test set (110 documents, 11
sources, 20,474 Hebrew tokens; Gershuni & Pinter, Findings of NAACL 2022)
and scores the predictions with the published DEC / CHA / WOR / VOC
definitions (`src/harness/nakdimon.py`).

Model kinds and their decode protocols of record:
  --kind plane  a plane artifact zip (`heb-vocalized-plane-3.0-int8-dynamic.zip`).
                Crown plane protocol (`benchmarks/heb_plane_eval.py`): the
                undotted skeleton is split into <= 1400-byte word-boundary
                windows, each decoded with the artifact's K-pass greedy
                `interscript.ml.plane.PlaneModel.translate`, and the windows
                are stitched back with the original separators.
  --kind imf    an IMF v1 generative zip (`multi-vocalized-base-1.0-int8-r2.zip`).
                Crown seq2seq protocol (WO95, models#495): the GOLD text is
                split into <= 230-byte word-boundary windows (HE_WINDOW_BYTES),
                each window is undotted to its skeleton and decoded single-row
                greedy via `interscript.ml.model.Model.translate(max_len=512)`,
                and the windows are stitched back with the original separators.

Input to the model is always the undotted skeleton; the output is scored
against the gold as-is. Nothing in the gold's corpus text is printed.

The gold tree is the pinned `tests/new/expected` subtree of
github.com/elazarg/nakdimon at commit 66ec5b615b448f442565bf8b13320ae8565f9c4b
(MIT): tarball sha256 and 110-file manifest sha256 are verified. It is
cached in ~/.cache/heb-nakdimon-gold unless `--gold-dir` points at a
checkout (`<gold-dir>/<source>/<doc>.txt`).

Usage:
  PYTHONPATH=<interscript-py>/src python3 benchmarks/heb_nakdimon_eval.py \\
      --kind plane --model heb-vocalized-plane-3.0-int8-dynamic.zip \\
      --out preds.jsonl
  # rescore an existing predictions file ({"source","name","text"} jsonl)
  python3 benchmarks/heb_nakdimon_eval.py --kind plane --score-only \\
      --preds preds.jsonl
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

import harness.nakdimon as nakdimon  # noqa: E402

PLANE_WINDOW_BYTES = 1400  # heb_plane_eval.py / crown plane protocol
HE_WINDOW_BYTES = 230      # WO95 crown seq2seq protocol (models#495)
IMF_MAX_LEN = 512          # WO95 MAXLEN
GOLD_CACHE = Path.home() / ".cache" / "heb-nakdimon-gold"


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


def predict_plane(
    model, docs: list[nakdimon.GoldDoc]
) -> tuple[list[tuple[nakdimon.GoldDoc, str]], int]:
    out: list[tuple[nakdimon.GoldDoc, str]] = []
    n_windows = 0
    for doc in docs:
        text = doc.text.strip()
        skeleton = nakdimon.strip_marks(text)
        windows = nakdimon.split_windows(skeleton, PLANE_WINDOW_BYTES)
        n_windows += len(windows)
        preds = [model.translate(window) for window in windows]
        out.append((doc, nakdimon.stitch_windows(preds, text)))
    return out, n_windows


def predict_imf(
    model, docs: list[nakdimon.GoldDoc]
) -> tuple[list[tuple[nakdimon.GoldDoc, str]], int]:
    out: list[tuple[nakdimon.GoldDoc, str]] = []
    n_windows = 0
    for doc in docs:
        text = doc.text.replace("|", "").strip()
        windows: list[str] = []
        for window in nakdimon.split_windows(text, HE_WINDOW_BYTES):
            skeleton = nakdimon.strip_marks(window)
            if skeleton:
                windows.append(skeleton)
        n_windows += len(windows)
        preds = [model.translate(window, max_len=IMF_MAX_LEN) for window in windows]
        out.append((doc, nakdimon.stitch_windows(preds, text)))
    return out, n_windows


def score_pairs(pairs: list[tuple[nakdimon.GoldDoc, str]]) -> dict[str, float]:
    scored = [(doc.source, nakdimon.score_texts(pred, doc.text)) for doc, pred in pairs]
    return nakdimon.macro_average(scored)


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


def read_predictions(
    path: Path, docs: list[nakdimon.GoldDoc]
) -> list[tuple[nakdimon.GoldDoc, str]]:
    by_key = {(doc.source, doc.name): doc for doc in docs}
    pairs: list[tuple[nakdimon.GoldDoc, str]] = []
    seen: set[tuple[str, str]] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        key = (row["source"], row["name"])
        if key not in by_key:
            raise SystemExit(f"prediction row not in gold tree: {key}")
        if key in seen:
            raise SystemExit(f"duplicate prediction row: {key}")
        seen.add(key)
        pairs.append((by_key[key], row["text"]))
    missing = set(by_key) - seen
    if missing:
        raise SystemExit(f"predictions missing {len(missing)} gold documents")
    return pairs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--kind", choices=("plane", "imf"), required=True)
    parser.add_argument("--model", type=Path, help="model zip path")
    parser.add_argument("--gold-dir", type=Path, default=None)
    parser.add_argument("--out", type=Path, help="predictions jsonl to write")
    parser.add_argument(
        "--provenance", type=Path, help="provenance json (default: <out>.provenance.json)"
    )
    parser.add_argument("--score-only", action="store_true")
    parser.add_argument("--preds", type=Path, help="existing predictions jsonl (--score-only)")
    parser.add_argument("--limit", type=int, default=0, help="score only the first N docs (smoke)")
    args = parser.parse_args(argv)

    gold_dir = args.gold_dir if args.gold_dir is not None else GOLD_CACHE
    if not (gold_dir / ".gold-verified").exists():
        t0 = time.time()
        nakdimon.fetch_gold(gold_dir)
        print(f"[gold] fetched+verified in {time.time() - t0:.1f}s", flush=True)
    nakdimon.verify_gold_manifest(gold_dir)
    docs = nakdimon.load_gold(gold_dir)
    if args.limit:
        docs = docs[: args.limit]

    provenance = {
        "protocol": "nakdimon-dec-cha-wor-voc",
        "protocol_source": nakdimon.NAKDIMON_REPO,
        "protocol_commit": nakdimon.NAKDIMON_COMMIT,
        "protocol_license": nakdimon.NAKDIMON_LICENSE,
        "gold_manifest_sha256": nakdimon.GOLD_MANIFEST_SHA256,
        "gold_docs": len(docs),
        "kind": args.kind,
        "window_bytes": PLANE_WINDOW_BYTES if args.kind == "plane" else HE_WINDOW_BYTES,
        "max_len": None if args.kind == "plane" else IMF_MAX_LEN,
    }

    if args.score_only:
        if not args.preds:
            raise SystemExit("--score-only needs --preds")
        pairs = read_predictions(args.preds, docs)
        provenance["predictions_file"] = str(args.preds)
        provenance["predictions_sha256"] = sha256_file(args.preds)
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
            pairs, n_windows = predict_plane(model, docs)
        else:
            pairs, n_windows = predict_imf(model, docs)
        provenance["n_windows"] = n_windows
        provenance["generate_s"] = round(time.time() - t0, 1)
        write_predictions(args.out, pairs)
        provenance["predictions_file"] = args.out.name
        provenance["predictions_sha256"] = sha256_file(args.out)
        print(
            f"[gen] {len(docs)} docs / {n_windows} windows in {provenance['generate_s']}s",
            flush=True,
        )

    t0 = time.time()
    metrics = score_pairs(pairs)
    provenance["score_s"] = round(time.time() - t0, 1)
    provenance["metrics"] = {k: round(v * 100, 4) for k, v in metrics.items()}
    prov_path = args.provenance or (
        args.out.with_name(args.out.name + ".provenance.json") if args.out else None
    )
    if prov_path is not None:
        prov_path.parent.mkdir(parents=True, exist_ok=True)
        prov_path.write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(provenance["metrics"], ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
