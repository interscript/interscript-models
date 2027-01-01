#!/usr/bin/env python3
"""WO69 B8 — stage the three community-intake corpora into sha256-pinned splits.

Reads the pinned upstream artifacts (sha256-verified against the intake
record `TODO.sota/69-b8-community-intake.md`) and writes the ``{src,tgt}``
JSONL splits the recipe path trains on. Deterministic: same input bytes,
same output bytes.

Usage:
    python scripts/stage_b8_wo69.py vie --parquet-dir <dir> --out <dir>
    python scripts/stage_b8_wo69.py mya --data <data.jsonl> --out <dir>
    python scripts/stage_b8_wo69.py mlt --parquet <part.parquet> --out <dir>

Split rules (pre-registered in the intake, 2027-01-01):
- vie: the dataset's own train/validation/test parquet splits
  (10,403 / 1,263 / 1,427 rows), ``src = input``, ``tgt = target``.
- mya: no split in the card; ``sha256(line_id) mod 4 == 0`` -> test
  (642 test / 1,858 train), target = BGN/PCGN column.
- mlt: ``lang_code == "mt"``, one distinct IPA string per word, word
  without hyphen/space, IPA phonemic ``/.../`` -> 13,470 words; word-hash
  split ``sha256(word) mod 10 == 0`` -> test (1,308 test / 12,162 train).
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

# sha256 of the upstream files as fetched for the intake probe (2027-01-01).
UPSTREAM_SHA = {
    "vie/train.parquet": "5f02a1a5cbac21bb8585e170cc8e4f77013827144dafdd9721c14b6784cd40b1",
    "vie/validation.parquet": "10c37de2b68741ecdf63a7938f00e3ca06d2ceb864012d2bef804fed5c32ed4f",
    "vie/test.parquet": "a353b6c3cdc51fddf85892f9f3959e21688a15f95c17ec4e6053f9d96035b54d",
    "mya/data.jsonl": "26714c6af93627da5aa6442bae985e9ec596c74d3c6891ee38b49aa09361ba62",
    "mlt/data_0.parquet": "e6a6c669ee1eb7e5cb66180174046c5f97632a0dd48c0c5c3c23f3f20a565cff",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_mod(text: str, mod: int) -> int:
    """The pre-registered hash split: int(sha256(text)) mod mod."""
    return int(hashlib.sha256(text.encode("utf-8")).hexdigest(), 16) % mod


def write_jsonl(path: Path, rows: list[dict]) -> str:
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return sha256_file(path)


def stage_vie(parquet_dir: Path, out: Path) -> dict:
    import pandas as pd

    manifest: dict = {"task": "diacritization", "splits": {}}
    names = {"train": "train.parquet", "val": "validation.parquet", "test": "test.parquet"}
    for split, fname in names.items():
        src_path = parquet_dir / fname
        got = sha256_file(src_path)
        want = UPSTREAM_SHA[f"vie/{fname}"]
        assert got == want, f"{src_path}: sha256 {got} != pinned {want}"
        df = pd.read_parquet(src_path)
        rows = []
        for _, r in df.iterrows():
            src = str(r["input"]).strip()
            tgt = str(r["target"]).strip()
            assert src and tgt, f"empty row in {fname}"
            rows.append({"src": src, "tgt": tgt})
        digest = write_jsonl(out / f"{split}.jsonl", rows)
        manifest["splits"][split] = {
            "path": f"{split}.jsonl",
            "rows": len(rows),
            "sha256": digest,
            "upstream": fname,
            "upstream_sha256": want,
        }
        print(f"vie {split}: {len(rows)} rows sha256 {digest}")
    return manifest


def stage_mya(data_path: Path, out: Path) -> dict:
    got = sha256_file(data_path)
    want = UPSTREAM_SHA["mya/data.jsonl"]
    assert got == want, f"{data_path}: sha256 {got} != pinned {want}"
    rows = [json.loads(line) for line in data_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len({r["line_id"] for r in rows}) == len(rows), "duplicate line_id"
    train, test = [], []
    for r in rows:
        row = {
            "line_id": str(r["line_id"]),
            "src": str(r["burmese"]).strip(),
            "tgt": str(r["bgn_pcgn"]).strip(),
        }
        assert row["src"] and row["tgt"], f"empty row {r['line_id']}"
        (test if sha256_mod(row["line_id"], 4) == 0 else train).append(row)
    manifest: dict = {"task": "transliteration", "splits": {}}
    for split, srows in (("train", train), ("test", test)):
        digest = write_jsonl(out / f"{split}.jsonl", srows)
        manifest["splits"][split] = {
            "path": f"{split}.jsonl",
            "rows": len(srows),
            "sha256": digest,
            "upstream": "data.jsonl",
            "upstream_sha256": want,
        }
        print(f"mya {split}: {len(srows)} rows sha256 {digest}")
    return manifest


def mlt_extract(parquet_path: Path) -> list[tuple[str, str]]:
    import pandas as pd

    got = sha256_file(parquet_path)
    want = UPSTREAM_SHA["mlt/data_0.parquet"]
    assert got == want, f"{parquet_path}: sha256 {got} != pinned {want}"
    df = pd.read_parquet(parquet_path)
    mt = df[df["lang_code"] == "mt"]
    mt = mt[mt["ipa"].notna()]
    # drop affixes/phrases; one distinct IPA string per word; phonemic /.../
    words: dict[str, set[str]] = {}
    for word, ipa in zip(mt["word"], mt["ipa"]):
        if not isinstance(word, str):
            continue
        if "-" in word or " " in word or not word.strip():
            continue
        if not isinstance(ipa, str):
            continue
        words.setdefault(word, set()).add(ipa)
    out = []
    for word, ipas in words.items():
        if len(ipas) != 1:
            continue
        ipa = next(iter(ipas)).strip()
        if not (ipa.startswith("/") and ipa.endswith("/")):
            continue
        out.append((word, ipa))
    return sorted(out)


def stage_mlt(parquet_path: Path, out: Path) -> dict:
    pairs = mlt_extract(parquet_path)
    train, test = [], []
    for word, ipa in pairs:
        row = {"src": word, "tgt": ipa}
        (test if sha256_mod(word, 10) == 0 else train).append(row)
    manifest: dict = {"task": "g2p", "splits": {}}
    for split, srows in (("train", train), ("test", test)):
        digest = write_jsonl(out / f"{split}.jsonl", srows)
        manifest["splits"][split] = {
            "path": f"{split}.jsonl",
            "rows": len(srows),
            "sha256": digest,
            "upstream": "data_0.parquet",
            "upstream_sha256": UPSTREAM_SHA["mlt/data_0.parquet"],
        }
        print(f"mlt {split}: {len(srows)} rows sha256 {digest}")
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="lang", required=True)
    v = sub.add_parser("vie")
    v.add_argument("--parquet-dir", type=Path, required=True)
    v.add_argument("--out", type=Path, required=True)
    m = sub.add_parser("mya")
    m.add_argument("--data", type=Path, required=True)
    m.add_argument("--out", type=Path, required=True)
    t = sub.add_parser("mlt")
    t.add_argument("--parquet", type=Path, required=True)
    t.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.lang == "vie":
        manifest = stage_vie(args.parquet_dir, args.out)
    elif args.lang == "mya":
        manifest = stage_mya(args.data, args.out)
    else:
        manifest = stage_mlt(args.parquet, args.out)
    manifest["stage"] = "scripts/stage_b8_wo69.py"
    manifest["upstream_sha256"] = {
        k: v for k, v in UPSTREAM_SHA.items() if k.startswith(args.lang + "/")
    }
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
