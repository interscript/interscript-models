#!/usr/bin/env python3
"""SadeedDiac-25 clean-subset re-evaluation — r6/r7 teacher checkpoints (issue #622).

Runs the exact published teacher eval protocol (windowed zero-skip,
greedy bf16 decode, haraqat projection, Misraj evaluator — the
``train_arabic_r6.py`` / ``train_arabic_r7.py`` eval loop: batch 8
windows, tokenizer max_length 1600, ``max_new_tokens=3200``) over the
two ByT5-base teacher checkpoints released at ``teachers-arabic-v1`` and
records full-set / clean-subset evaluator counts:

  run-006-morph  r6 teacher -> ``ara-vocalized-1.0`` (published full-set
                 Total DER 2.5793 / Morph 1.5317; clean subset vs r5)
  run-007-news   r7 teacher -> ``ara-vocalized-2.0`` (published full-set
                 Total DER 2.2864 / Morph 1.3343; clean subset vs r7)

These are the two affected model rows whose published full-set metric has
no surviving per-row prediction file; the checkpoint predictions provide
the same-model clean-subset row. All 1,200 SadeedDiac-25 paragraphs are
<=1,310 bytes (one window each).

Counts only: per-row evaluator counts JSONL + verdict JSON on the bucket;
no corpus text is printed or persisted.

Usage (HF Jobs GPU, a100-large; arabic-r8 dataset at /data-arabic,
isx-training bucket at /ckpt):

  python3 scripts/eval_ara_sadeed_teachers.py \\
      --split-dir /ckpt/wo101-ara-sadeed-622 --data-dir /data-arabic \\
      --work-dir /tmp/ara-teacher
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
for extra in (HERE, REPO / "src", REPO / "runtime" / "src"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import eval_ara_sadeed_clean as ev  # noqa: E402

TEACHERS_RELEASE_URL = (
    "https://github.com/interscript/interscript-models/releases/download/"
    "teachers-arabic-v1/"
)
TEACHERS = {
    "ara-vocalized-1.0": {
        "checkpoint": "run-006-morph",
        "role": "r6 teacher (lexical-morphological aux stream)",
        "subset": "r5",
        "published": {"der_total_greedy": 2.5793, "der_morph_greedy": 1.5317},
        "published_morph_matches": True,
        "parts": [
            {
                "name": "run-006-morph.zip.part-00",
                "size": 1500000000,
                "sha256": "4a0e0d1275fa5551c4b62115e63890e9728211ca46b69a70c5bc9f9f198dea7a",
            },
            {
                "name": "run-006-morph.zip.part-01",
                "size": 656117153,
                "sha256": "4ddeae190fe572bfee29943e42e0e79af126f913d3e7a4ea8789a99fee5b1a7d",
            },
        ],
    },
    "ara-vocalized-2.0": {
        "checkpoint": "run-007-news",
        "role": "r7 teacher (morph + news-domain adaptation)",
        "subset": "r7",
        "published": {"der_total_greedy": 2.2864, "der_morph_greedy": 1.3343},
        "published_morph_matches": True,
        "parts": [
            {
                "name": "run-007-news.zip.part-00",
                "size": 1500000000,
                "sha256": "87ee8ecd69718017e7ef69866358514a63eb133d71e384fdac5bef054637a351",
            },
            {
                "name": "run-007-news.zip.part-01",
                "size": 656112908,
                "sha256": "f1f869bfb59c30e67167686afeb8966fe03304d3d835bf3a732a35d81afa7969",
            },
        ],
    },
}

BATCH_WINDOWS = 8
TOKENIZER_MAX_LENGTH = 1600
MAX_NEW_TOKENS = 3200


def log(*args: object, **kwargs: object) -> None:
    print("[ara-teacher]", *args, **kwargs)


def download(url: str, dest: Path, expected_size: int) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".dl")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=600) as resp, tmp.open("wb") as fh:
                while chunk := resp.read(1 << 20):
                    fh.write(chunk)
            if tmp.stat().st_size != expected_size:
                raise OSError(f"size {tmp.stat().st_size} != {expected_size}")
            tmp.replace(dest)
            return
        except Exception as exc:  # pragma: no cover - network path
            log(f"download attempt {attempt + 1} failed: {type(exc).__name__}")
            time.sleep(5 * (attempt + 1))
    raise SystemExit(f"download failed: {url}")


def fetch_checkpoint(spec: dict, work_dir: Path) -> Path:
    """Download + verify the release zip parts; extract the HF checkpoint dir."""
    ckpt_dir = work_dir / "ckpts" / spec["checkpoint"]
    if ckpt_dir.is_dir() and list(ckpt_dir.rglob("config.json")):
        return next(ckpt_dir.rglob("config.json")).parent
    parts_dir = work_dir / "parts"
    part_paths: list[Path] = []
    for part in spec["parts"]:
        dest = parts_dir / part["name"]
        if (
            not dest.is_file()
            or dest.stat().st_size != int(part["size"])
            or ev.sha256_file(dest) != part["sha256"]
        ):
            log("GET", part["name"])
            download(
                TEACHERS_RELEASE_URL + part["name"], dest, int(part["size"])
            )
            got = ev.sha256_file(dest)
            if got != part["sha256"]:
                raise SystemExit(f"{part['name']} sha256 mismatch: {got}")
        part_paths.append(dest)
    zip_path = work_dir / "ckpts" / f"{spec['checkpoint']}.zip"
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    if not zip_path.is_file():
        tmp = zip_path.with_suffix(".zip.tmp")
        with tmp.open("wb") as out:
            for part_path in part_paths:
                with part_path.open("rb") as fh:
                    while chunk := fh.read(1 << 20):
                        out.write(chunk)
        tmp.replace(zip_path)
    extract_dir = work_dir / "ckpts" / spec["checkpoint"]
    if not (extract_dir.is_dir() and list(extract_dir.rglob("config.json"))):
        with zipfile.ZipFile(zip_path) as zf:
            zf.extractall(extract_dir)
    configs = list(extract_dir.rglob("config.json"))
    if not configs:
        raise SystemExit(f"{spec['checkpoint']}: no config.json in zip")
    return configs[0].parent


def evaluate_checkpoint(
    ckpt_path: Path, inputs: list[str], golds: list[str]
) -> list[dict | None]:
    import torch
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

    from harness.sadeed import project_haraqat, split_windows, strip_diacritics
    from sadeedbench.scoring import per_item_counts

    device = "cuda" if torch.cuda.is_available() else "cpu"
    tokenizer = AutoTokenizer.from_pretrained(str(ckpt_path))
    model = AutoModelForSeq2SeqLM.from_pretrained(str(ckpt_path)).to(device)
    model.eval()

    all_windows: list[str] = []
    counts_per_para: list[int] = []
    for text in inputs:
        windows = split_windows(strip_diacritics(text), ev.WINDOW_BYTES)
        counts_per_para.append(len(windows))
        all_windows.extend(windows)
    log(f"checkpoint {ckpt_path.name}: {len(inputs)} paragraphs -> {len(all_windows)} windows")
    if any(c != 1 for c in counts_per_para):
        raise SystemExit("expected single-window Sadeed paragraphs")

    predictions: list[str] = []
    with torch.no_grad():
        for start in range(0, len(all_windows), BATCH_WINDOWS):
            batch = all_windows[start : start + BATCH_WINDOWS]
            enc = tokenizer(
                batch,
                return_tensors="pt",
                padding=True,
                truncation=True,
                max_length=TOKENIZER_MAX_LENGTH,
            ).to(device)
            with torch.autocast("cuda" if device == "cuda" else "cpu", torch.bfloat16):
                gen = model.generate(**enc, max_new_tokens=MAX_NEW_TOKENS, num_beams=1)
            predictions.extend(
                tokenizer.batch_decode(gen, skip_special_tokens=True)
            )
            if (start // BATCH_WINDOWS) % 20 == 0:
                log(f"decoded {min(start + BATCH_WINDOWS, len(all_windows))}/{len(all_windows)}")

    index = 0
    paragraphs: list[str] = []
    for text, count in zip(inputs, counts_per_para, strict=True):
        stitched = " ".join(predictions[index : index + count])
        index += count
        paragraphs.append(project_haraqat(stitched, strip_diacritics(text)))
    return per_item_counts(paragraphs, golds)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--split-dir", type=Path, default=Path("/ckpt/wo101-ara-sadeed-622"))
    parser.add_argument("--data-dir", type=Path, default=Path("/data-arabic"))
    parser.add_argument("--work-dir", type=Path, default=Path("/tmp/ara-teacher"))
    parser.add_argument("--models", default=None, help="comma-separated teacher model ids")
    args = parser.parse_args(argv)
    args.work_dir.mkdir(parents=True, exist_ok=True)
    _manifest, subsets, manifest_sha = ev.load_split(args.split_dir)
    inputs, golds = ev.load_eval(args.data_dir)
    script_sha = ev.sha256_file(Path(__file__).resolve())
    wanted = (
        [m.strip() for m in args.models.split(",") if m.strip()]
        if args.models
        else list(TEACHERS)
    )
    for model in wanted:
        spec = TEACHERS[model]
        split = subsets[spec["subset"]]
        t0 = time.time()
        ckpt_path = fetch_checkpoint(spec, args.work_dir)
        counts = evaluate_checkpoint(ckpt_path, inputs, golds)
        scored = ev.score_blocks(counts, split)
        full = scored["full_set"]
        clean = scored["clean_subset"]
        published = spec["published"]
        verdict = {
            "model": model,
            "issue": ev.ISSUE,
            "status": "ok",
            "subset": split["subset"],
            "role": "teacher checkpoint re-evaluation",
            "checkpoint": {
                "release": "teachers-arabic-v1",
                "name": spec["checkpoint"],
                "parts": spec["parts"],
                "checkpoint_role": spec["role"],
            },
            "protocol": ev.PROTOCOL,
            "decode": (
                "torch transformers 4.46.3 greedy decode, batch 8 windows, bf16 "
                "autocast, tokenizer max_length 1600, max_new_tokens 3200, "
                "haraqat projection (train_arabic_r6.py / train_arabic_r7.py "
                "eval loop)"
            ),
            "published": published,
            "published_der_total_greedy": published["der_total_greedy"],
            "full_set_delta_vs_published": round(
                full["der_ce"] - published["der_total_greedy"], 4
            ),
            "split_id": ev.SPLIT_ID,
            "manifest_sha256": manifest_sha,
            "counts_file": f"counts/teacher-{model}.counts.jsonl",
            **scored,
            "script_sha256": script_sha,
            "library_versions": ev.library_versions(),
            "wall_s": round(time.time() - t0, 1),
        }
        counts_path = args.split_dir / "counts" / f"teacher-{model}.counts.jsonl"
        counts_path.parent.mkdir(parents=True, exist_ok=True)
        counts_path.write_text(
            "".join(
                json.dumps(ev._record_of(i, c)) + "\n" for i, c in enumerate(counts)
            ),
            encoding="utf-8",
        )
        verdict["counts_sha256"] = ev.sha256_file(counts_path)
        out = args.split_dir / f"verdict-teacher-{model}.json"
        out.write_text(
            json.dumps(verdict, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        log(
            "teacher",
            model,
            f"full der_ce={full['der_ce']} (published {published['der_total_greedy']}, "
            f"delta {verdict['full_set_delta_vs_published']:+.4f}) "
            f"der_morph={full['der_morph']} (published {published['der_morph_greedy']})",
            f"clean({split['subset']} n={split['clean_rows']}) "
            f"der_ce={clean['der_ce']} der_morph={clean['der_morph']}",
            f"wall={verdict['wall_s']}s",
            flush=True,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
