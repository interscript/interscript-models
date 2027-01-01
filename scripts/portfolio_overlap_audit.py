#!/usr/bin/env python3
"""Portfolio train/eval overlap audit for shipped models (issue #612).

Counts-only contamination audit for every `models.yaml` entry whose
reported metric names an evaluation split. Given a manifest of
(eval files, train files) pairs the audit computes, for each pair:

  * exact-row overlap on the visible input side — the eval row's
    normalized skeleton appears verbatim in the training files;
  * 40-character window overlap (stride 20, the WO92 decontamination
    rule) over the normalized letter stream;
  * exact word overlap — share of eval word-token occurrences / unique
    word types that occur in the training vocabulary;
  * overlap-free subset counts (rows with neither an exact-row nor a
    40-char window hit).

Normalization (mirrors the repo's pinned per-language conventions,
`scripts/sota_feas_lexicon_coverage.py` / WO92 / WO94):

  * strip the corpus's own diacritic mark set from both sides:
      ara  U+0610-061A, U+064B-065F, U+0670, U+06D6-06DC, U+06DF-06E8, U+06EA-06ED
      fas  U+064B-0652 + U+0670   (WO94 pinned-eval strip set)
      urd  U+064B-0652            (src keeps U+0654/U+0670)
      heb  the crown niqqud marks incl. maqaf U+05BE (U+05C7/U+034F stay)
  * NFC canonical normalization;
  * row key   = whitespace-normalized exact string (WO94 holdout-law
                mechanism, with internal whitespace collapsed);
  * letter stream = non-letter/non-space characters become spaces,
                whitespace collapsed — used for word tokens and windows.

Counts only: no eval or train text is printed, logged or written. Only
counts, rates, row counts, file sizes and sha256 digests leave the
audit.

Usage (HF Job, mounts at /ckpt, /data-arabic, /data-hebrew, /data-rababa):

  python /repo/scripts/portfolio_overlap_audit.py --default \\
      --out /ckpt/portfolio-overlap/audit.json --inspect

  python /repo/scripts/portfolio_overlap_audit.py --prepare-homorich \\
      --parquet /tmp/HomoRich-train-01.parquet \\
      --out-dir /tmp/portfolio-homorich

Then the default manifest reads the reproduced split from
/tmp/portfolio-homorich/{train,test,val}.jsonl.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import time
import unicodedata
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

WINDOW = 40
STRIDE = 20

# ---------------------------------------------------------------------------
# Per-language mark sets (verbatim from scripts/sota_feas_lexicon_coverage.py)
# ---------------------------------------------------------------------------

URD_MARKS = frozenset(chr(c) for c in range(0x064B, 0x0653))
FAS_MARKS = URD_MARKS | {"\u0670"}
HEB_MARKS = frozenset("ְֱֲֳִֵֶַָֹֺֻּֽֿׁׂ־")
ARA_MARKS = frozenset(
    [chr(c) for c in range(0x0610, 0x061B)]
    + [chr(c) for c in range(0x064B, 0x0660)]
    + ["\u0670"]
    + [chr(c) for c in range(0x06D6, 0x06DD)]
    + [chr(c) for c in range(0x06DF, 0x06E9)]
    + [chr(c) for c in range(0x06EA, 0x06EE)]
)

_MARK_SETS = {"none": None, "ara": ARA_MARKS, "fas": FAS_MARKS, "urd": URD_MARKS, "heb": HEB_MARKS}
_TRANSLATE = {
    name: str.maketrans("", "", "".join(sorted(marks)))
    for name, marks in _MARK_SETS.items()
    if marks
}

_NONLETTER_RE = re.compile(r"[\W\d_]+", re.UNICODE)

SRC_FIELD_CANDIDATES = (
    "src",
    "word",
    "input",
    "text",
    "source",
    "grapheme",
    "Grapheme",
    "Word",
    "sentence",
    "source_text",
)
TGT_FIELD_CANDIDATES = (
    "tgt",
    "phonemic",
    "ipa",
    "output",
    "target",
    "phoneme",
    "Phoneme",
    "target_text",
)

# ---------------------------------------------------------------------------
# HomoRich seed-42 split (same constants as tools/fas_b9_overlap_audit.py)
# ---------------------------------------------------------------------------

HOMORICH_REPO = "https://huggingface.co/datasets/MahtaFetrat/HomoRich-G2P-Persian"
HOMORICH_REVISION = "21b189a76c15e9a899e9606c6a909d30e9dc4596"
HOMORICH_PARQUET_URL = f"{HOMORICH_REPO}/resolve/{HOMORICH_REVISION}/data/train-01.parquet"
HOMORICH_PARQUET_SHA256 = "6003df3dcd5d325b287d6b95f1cffc0f24cc35f2e35eff02f2e3b5c64ad24e74"
HOMORICH_PARQUET_BYTES = 65974041
HOMORICH_ROWS = 528875
HOMORICH_SPLIT_SIZES = {"train": 507688, "val": 10576, "test": 10576}
HOMORICH_SEED = 42
HOMORICH_VAL_FRAC = 0.02
HOMORICH_TEST_FRAC = 0.02

THAI_V4_DATASET_REPO = "https://huggingface.co/datasets/pythainlp/thai-g2p-v4-dataset"
THAI_V4_REVISION = "a85c204f8893ee58d1d33b2ca708fd3be6476a74"
THAI_V4_SPLITS = {
    "test": (
        "data/test-00000-of-00001.parquet",
        "9b61ee354b6203ade616e8b362a1463cf8e4e963b3dddafd3f2aa8e07d05af2a",
        8076,
    ),
    "validation": (
        "data/validation-00000-of-00001.parquet",
        "c66f52083262a38da9ea4ef282477e3458280dd4d103766e2724540a5c6b1684",
        10055,
    ),
}


# ---------------------------------------------------------------------------
# Normalization helpers
# ---------------------------------------------------------------------------


def strip_marks(text: str, marks: str) -> str:
    """Remove the named diacritic mark set from `text`."""
    table = _TRANSLATE.get(marks)
    if table is None:
        if marks not in _MARK_SETS:
            raise ValueError(f"unknown strip set: {marks!r}")
        return text
    return text.translate(table)


def normalize_row(text: str, marks: str) -> tuple[str, str]:
    """Return (row_key, letter_stream) for `text`.

    row_key: NFC, marks stripped, internal whitespace collapsed, trimmed.
    letter_stream: as row_key but every non-letter/digit run -> single space.
    """
    stripped = strip_marks(text, marks)
    s = unicodedata.normalize("NFC", stripped)
    key = " ".join(s.split())
    letter = " ".join(_NONLETTER_RE.sub(" ", s).split())
    return key, letter


def windows_of(letter: str, window: int = WINDOW, stride: int = STRIDE) -> tuple[str, ...]:
    """Unique 40-char windows at stride 20 over a normalized letter stream.

    Strings shorter than `window` characters have no windows: short rows are
    covered by exact-row matching instead.
    """
    if len(letter) < window:
        return ()
    return tuple({letter[i : i + window] for i in range(0, len(letter) - window + 1, stride)})


# ---------------------------------------------------------------------------
# File readers (never log row content)
# ---------------------------------------------------------------------------


def _infer_format(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in (".jsonl", ".json"):
        return "jsonl"
    if suffix == ".parquet":
        return "parquet"
    return "txt"


def _detect_field(keys: list[str], candidates: tuple[str, ...]) -> str | None:
    lower = {k.lower(): k for k in keys}
    for cand in candidates:
        if cand in keys:
            return cand
        if cand.lower() in lower:
            return lower[cand.lower()]
    return None


def _detect_src_from_row(row: dict) -> str | None:
    field = _detect_field(list(row.keys()), SRC_FIELD_CANDIDATES)
    if field is not None and isinstance(row.get(field), str):
        return field
    for key, value in row.items():
        if key in ("id", "poet_name", "poet_url", "poem_title", "poem_id", "cat_path"):
            continue
        if isinstance(value, str) and value.strip():
            return key
    return None


def iter_rows(spec: dict) -> Iterator[str]:
    """Yield raw source text strings for a file spec (no text is logged)."""
    path = Path(spec["path"])
    fmt = spec.get("format") or _infer_format(path)
    src_field = spec.get("src_field")
    split_newlines = bool(spec.get("split_newlines"))
    alternates_first = spec.get("alternates") == "first"

    if fmt == "txt":
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.rstrip("\n").rstrip("\r")
                if not line.strip():
                    continue
                if alternates_first:
                    line = " ".join(tok.split("/", 1)[0] for tok in line.split())
                if split_newlines:
                    for part in line.split("\n"):
                        if part.strip():
                            yield part
                else:
                    yield line
        return

    if fmt == "jsonl":
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"invalid JSONL in {path.name} at line {exc.lineno}: {exc.msg}"
                    ) from None
                if not isinstance(row, dict):
                    continue
                field = src_field if src_field and src_field in row else _detect_src_from_row(row)
                if field is None:
                    continue
                value = row.get(field)
                if value is None:
                    continue
                text = str(value)
                if split_newlines:
                    for part in text.split("\n"):
                        if part.strip():
                            yield part
                else:
                    yield text
        return

    if fmt == "parquet":
        import pyarrow.parquet as pq

        table = pq.read_table(path)
        field = src_field
        if field is None:
            field = _detect_field(table.column_names, SRC_FIELD_CANDIDATES)
        if field is None:
            raise ValueError(f"cannot detect source column in {path.name}")
        for value in table.column(field).to_pylist():
            if value is None:
                continue
            text = str(value)
            if split_newlines:
                for part in text.split("\n"):
                    if part.strip():
                        yield part
            else:
                yield text
        return

    raise ValueError(f"unsupported format {fmt!r} for {path.name}")


def inspect_spec(spec: dict) -> dict:
    """Return field/size metadata for a file spec without any row content."""
    path = Path(spec["path"])
    info: dict = {
        "path": str(spec["path"]),
        "exists": path.exists(),
    }
    if not path.exists():
        return info
    info["bytes"] = path.stat().st_size
    fmt = spec.get("format") or _infer_format(path)
    info["format"] = fmt
    if fmt == "jsonl":
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.strip():
                    row = json.loads(line)
                    info["keys"] = sorted(row.keys())
                    info["src_field"] = spec.get("src_field") or _detect_src_from_row(row)
                    tgt = _detect_field(list(row.keys()), TGT_FIELD_CANDIDATES)
                    info["tgt_field"] = tgt
                    break
    elif fmt == "parquet":
        import pyarrow.parquet as pq

        table = pq.read_table(path)
        info["columns"] = list(table.column_names)
        info["rows"] = table.num_rows
    return info


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ---------------------------------------------------------------------------
# HomoRich split preparation
# ---------------------------------------------------------------------------


def clean_homorich(text: str | None) -> str:
    if text is None:
        return ""
    return " ".join(text.strip().split())


def homorich_pairs(graphemes: list, phonemes: list) -> list[dict[str, str]]:
    """Reproduce the rababa-farsi convert_homorich filter (544-row drop)."""
    pairs: list[dict[str, str]] = []
    for g_raw, p_raw in zip(graphemes, phonemes, strict=True):
        g = clean_homorich(g_raw)
        p = clean_homorich(p_raw)
        if not g or not p or len(g) < 2 or len(p) < 2:
            continue
        if len(g.encode("utf-8")) > 512 or len(p.encode("utf-8")) > 512:
            continue
        pairs.append({"src": g, "tgt": p})
    return pairs


def split_homorich(
    pairs: list[dict[str, str]],
    seed: int = HOMORICH_SEED,
    val_frac: float = HOMORICH_VAL_FRAC,
    test_frac: float = HOMORICH_TEST_FRAC,
) -> dict[str, list[dict[str, str]]]:
    """Deterministic seed-42 shuffle then 2% val / 2% test / 96% train."""
    shuffled = list(pairs)
    random.Random(seed).shuffle(shuffled)
    n_val = int(len(shuffled) * val_frac)
    n_test = int(len(shuffled) * test_frac)
    return {
        "val": shuffled[:n_val],
        "test": shuffled[n_val : n_val + n_test],
        "train": shuffled[n_val + n_test :],
    }


def prepare_homorich(parquet: Path, out_dir: Path) -> dict:
    if sha256_file(parquet) != HOMORICH_PARQUET_SHA256:
        raise SystemExit("HomoRich parquet sha256 mismatch")
    import pyarrow.parquet as pq

    table = pq.read_table(parquet)
    graphemes = table.column("Grapheme").to_pylist()
    phonemes = table.column("Phoneme").to_pylist()
    if table.num_rows != HOMORICH_ROWS:
        raise SystemExit(f"HomoRich rows {table.num_rows} != {HOMORICH_ROWS}")
    pairs = homorich_pairs(graphemes, phonemes)
    split = split_homorich(pairs)
    sizes = {name: len(rows) for name, rows in split.items()}
    if sizes != HOMORICH_SPLIT_SIZES:
        raise SystemExit(f"HomoRich split reproduce failed: {sizes} != {HOMORICH_SPLIT_SIZES}")
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in split.items():
        with (out_dir / f"{name}.jsonl").open("w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return {
        "parquet_sha256": HOMORICH_PARQUET_SHA256,
        "parquet_bytes": HOMORICH_PARQUET_BYTES,
        "rows": HOMORICH_ROWS,
        "pairs_after_filter": len(pairs),
        "sizes": sizes,
        "seed": HOMORICH_SEED,
        "val_frac": HOMORICH_VAL_FRAC,
        "test_frac": HOMORICH_TEST_FRAC,
    }


def write_word_jsonl(words: list, dest: Path) -> int:
    """Write non-empty words as {"word": ...} JSONL rows; returns row count."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with dest.open("w", encoding="utf-8") as fh:
        for word in words:
            if word is None:
                continue
            text = str(word)
            if not text.strip():
                continue
            fh.write(json.dumps({"word": text}, ensure_ascii=False) + "\n")
            count += 1
    return count


def prepare_thai_v4(out_dir: Path) -> dict:
    """Fetch the pinned PyThaiNLP thai-g2p-v4 test/validation words."""
    import urllib.request

    meta: dict = {
        "dataset_repo": THAI_V4_DATASET_REPO,
        "revision": THAI_V4_REVISION,
        "splits": {},
    }
    for name, (relpath, expected_sha, expected_rows) in THAI_V4_SPLITS.items():
        dest = out_dir / f"{name}.parquet"
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists() or sha256_file(dest) != expected_sha:
            url = f"{THAI_V4_DATASET_REPO}/resolve/{THAI_V4_REVISION}/{relpath}"
            with urllib.request.urlopen(url) as response, dest.open("wb") as fh:
                while chunk := response.read(1 << 20):
                    fh.write(chunk)
        got = sha256_file(dest)
        if got != expected_sha:
            raise SystemExit(f"thai-g2p-v4 {name} sha256 mismatch: {got}")
        import pyarrow.parquet as pq

        table = pq.read_table(dest)
        words = table.column("word").to_pylist()
        if len(words) != expected_rows:
            raise SystemExit(f"thai-g2p-v4 {name} rows {len(words)} != {expected_rows}")
        rows = write_word_jsonl(words, out_dir / f"{name}.jsonl")
        meta["splits"][name] = {
            "parquet_sha256": got,
            "rows": rows,
            "jsonl": str(out_dir / f"{name}.jsonl"),
        }
    return meta


# ---------------------------------------------------------------------------
# Audit engine
# ---------------------------------------------------------------------------


def _len_hist(lens: list[int]) -> dict:
    bins = {"lt20": 0, "20_39": 0, "40_79": 0, "ge80": 0}
    for length in lens:
        if length < 20:
            bins["lt20"] += 1
        elif length < 40:
            bins["20_39"] += 1
        elif length < 80:
            bins["40_79"] += 1
        else:
            bins["ge80"] += 1
    return bins


def _hit_windows_hist(counts: list[int]) -> dict:
    bins = {"1": 0, "2_3": 0, "4_9": 0, "ge10": 0}
    for count in counts:
        if count <= 0:
            continue
        if count == 1:
            bins["1"] += 1
        elif count <= 3:
            bins["2_3"] += 1
        elif count <= 9:
            bins["4_9"] += 1
        else:
            bins["ge10"] += 1
    return bins


class EvalState:
    """Per-pair eval-side index; updated while the train files stream past."""

    def __init__(self, pair: dict, strip: str, unit: str) -> None:
        self.pair = pair
        self.strip = strip
        self.unit = unit
        self.rows = 0
        self.skipped_empty = 0
        self.key_rows: dict[str, list[int]] = defaultdict(list)
        self.window_rows: dict[str, list[int]] = defaultdict(list)
        self.row_tokens: list[list[str]] = []
        self.row_windows: list[tuple[str, ...]] = []
        self.row_exact_hit = 0
        self.row_window_hit = 0
        self.eval_word_tokens = 0
        self.eval_word_types: set[str] = set()
        self.seen_types: set[str] = set()
        self.hit_windows: set[str] = set()
        self.eval_windows: set[str] = set()
        self.hit_keys: set[str] = set()
        self.eval_letter_lens: list[int] = []
        self.row_hit_window_counts: list[int] = []
        self._exact_flags: list[bool] = []
        self._window_flags: list[bool] = []
        self.train_file_labels: list[str] = []
        self._exact_first_file: list[int] = []
        self._window_first_file: list[int] = []
        self._hit_window_first_file: dict[str, int] = {}
        self._load()

    def set_train_files(self, train_specs: list[dict]) -> None:
        labels: list[str] = []
        seen: dict[str, int] = {}
        for i, spec in enumerate(train_specs):
            name = Path(spec["path"]).name or f"file-{i}"
            if name in seen:
                seen[name] += 1
                name = f"{name}#{seen[name]}"
            else:
                seen[name] = 0
            labels.append(name)
        self.train_file_labels = labels

    def _load(self) -> None:
        for spec in self.pair["eval"]:
            for text in iter_rows(spec):
                key, letter = normalize_row(text, self.strip)
                if not key:
                    self.skipped_empty += 1
                    continue
                row_id = self.rows
                self.rows += 1
                self.key_rows[key].append(row_id)
                tokens = letter.split()
                self.row_tokens.append(tokens)
                self.eval_word_tokens += len(tokens)
                self.eval_word_types.update(tokens)
                self.eval_letter_lens.append(len(letter))
                self.row_hit_window_counts.append(0)
                self._exact_flags.append(False)
                self._window_flags.append(False)
                self._exact_first_file.append(-1)
                self._window_first_file.append(-1)
                if self.unit == "line":
                    wins = windows_of(letter)
                    self.row_windows.append(wins)
                    for win in wins:
                        self.window_rows[win].append(row_id)
                        self.eval_windows.add(win)

    def train_row(self, text: str, file_idx: int = 0) -> None:
        key, letter = normalize_row(text, self.strip)
        if not key:
            return
        rows = self.key_rows.get(key)
        if rows:
            self.hit_keys.add(key)
            for row_id in rows:
                if not self._exact_flags[row_id]:
                    self._exact_flags[row_id] = True
                    self._exact_first_file[row_id] = file_idx
                    self.row_exact_hit += 1
        if self.eval_word_types:
            types = self.eval_word_types
            seen = self.seen_types
            for tok in letter.split():
                if tok in types:
                    seen.add(tok)
        if self.unit == "line" and self.window_rows:
            for win in windows_of(letter):
                hit_rows = self.window_rows.get(win)
                if hit_rows:
                    new_window = win not in self.hit_windows
                    if new_window:
                        self.hit_windows.add(win)
                        self._hit_window_first_file[win] = file_idx
                    for row_id in hit_rows:
                        if new_window:
                            self.row_hit_window_counts[row_id] += 1
                        if not self._window_flags[row_id]:
                            self._window_flags[row_id] = True
                            self._window_first_file[row_id] = file_idx
                            self.row_window_hit += 1

    def result(self) -> dict:
        n = self.rows
        exact_hits = self.row_exact_hit
        exact_free = n - exact_hits
        seen_types = self.seen_types
        tokens_hit = sum(1 for toks in self.row_tokens for tok in toks if tok in seen_types)
        rows_with_word_hit = sum(
            1 for toks in self.row_tokens if any(tok in seen_types for tok in toks)
        )
        types_hit = len(seen_types)

        window_block: dict | None
        if self.unit == "line":
            win_hits = len(self.hit_windows)
            win_total = len(self.eval_windows)
            overlap_free = sum(
                1 for i in range(n) if not self._exact_flags[i] and not self._window_flags[i]
            )
            window_block = {
                "window_chars": WINDOW,
                "stride": STRIDE,
                "eval_windows": win_total,
                "hit_windows": win_hits,
                "window_hit_rate": _rate(win_hits, win_total),
                "rows_hit": self.row_window_hit,
                "rows_hit_rate": _rate(self.row_window_hit, n),
                "rows_free": n - self.row_window_hit,
                "rows_free_rate": _rate(n - self.row_window_hit, n),
                "rows_by_hit_windows": _hit_windows_hist(self.row_hit_window_counts),
                "max_hit_windows_per_row": max(self.row_hit_window_counts, default=0),
            }
        else:
            overlap_free = exact_free
            window_block = None

        by_file: dict[str, dict] = {
            label: {
                "exact_rows_first_hit": 0,
                "window_rows_first_hit": 0,
                "hit_windows_first_hit": 0,
            }
            for label in self.train_file_labels
        }

        def _label(idx: int) -> str | None:
            if 0 <= idx < len(self.train_file_labels):
                return self.train_file_labels[idx]
            return None

        for idx in self._exact_first_file:
            label = _label(idx)
            if label is not None:
                by_file[label]["exact_rows_first_hit"] += 1
        for idx in self._window_first_file:
            label = _label(idx)
            if label is not None:
                by_file[label]["window_rows_first_hit"] += 1
        for idx in self._hit_window_first_file.values():
            label = _label(idx)
            if label is not None:
                by_file[label]["hit_windows_first_hit"] += 1

        return {
            "eval_rows": n,
            "eval_rows_skipped_empty": self.skipped_empty,
            "train_first_hit_by_file": by_file,
            "overlap": {
                "exact_row": {
                    "hits": exact_hits,
                    "rate": _rate(exact_hits, n),
                    "rows_free": exact_free,
                    "rows_free_rate": _rate(exact_free, n),
                    "eval_unique_keys": len(self.key_rows),
                    "unique_keys_hit": len(self.hit_keys),
                    "unique_key_hit_rate": _rate(len(self.hit_keys), len(self.key_rows)),
                    "rows_with_duplicate_key": n - len(self.key_rows),
                    "hit_row_letter_len": _len_hist(
                        [self.eval_letter_lens[i] for i in range(n) if self._exact_flags[i]]
                    ),
                    "hit_row_letter_len_max": max(
                        (self.eval_letter_lens[i] for i in range(n) if self._exact_flags[i]),
                        default=0,
                    ),
                },
                "window_40_stride_20": window_block,
                "word": {
                    "eval_word_tokens": self.eval_word_tokens,
                    "word_tokens_hit": tokens_hit,
                    "token_hit_rate": _rate(tokens_hit, self.eval_word_tokens),
                    "eval_word_types": len(self.eval_word_types),
                    "word_types_hit": types_hit,
                    "type_hit_rate": _rate(types_hit, len(self.eval_word_types)),
                    "rows_with_word_hit": rows_with_word_hit,
                    "rows_with_word_hit_rate": _rate(rows_with_word_hit, n),
                },
                "overlap_free_rows": overlap_free,
                "overlap_free_rate": _rate(overlap_free, n),
            },
        }


def _rate(num: int, den: int) -> float:
    return round(num / den, 6) if den else 0.0


def _file_record(spec: dict, cache: dict[str, dict]) -> dict:
    path_str = str(spec["path"])
    if path_str in cache:
        return cache[path_str]
    path = Path(path_str)
    rec = {"path": path_str, "exists": path.exists()}
    if path.exists():
        rec["sha256"] = sha256_file(path)
        rec["bytes"] = path.stat().st_size
    cache[path_str] = rec
    return rec


def _train_signature(specs: list[dict]) -> str:
    return json.dumps(specs, sort_keys=True)


def run_manifest(manifest: dict, log=print) -> dict:
    """Run every pair in `manifest`, streaming each train set once."""
    t0 = time.time()
    file_cache: dict[str, dict] = {}
    results: list[dict] = []
    groups: dict[tuple[str, str, str], list[EvalState]] = defaultdict(list)
    pair_order: list[dict] = []

    for pair in manifest["pairs"]:
        entry = {
            "id": pair["id"],
            "family": pair.get("family", ""),
            "models": list(pair.get("models", [])),
            "eval_label": pair.get("eval_label", ""),
            "unit": pair.get("unit", "line"),
            "strip": pair.get("strip", "none"),
            "source": pair.get("source", ""),
            "note": pair.get("note", ""),
            "status": "OK",
            "eval": {"files": [_file_record(s, file_cache) for s in pair.get("eval", [])]},
            "train": {"files": [_file_record(s, file_cache) for s in pair.get("train", [])]},
        }
        if pair.get("gate"):
            entry["status"] = "GATED"
            entry["gate"] = pair["gate"]
            # count the accessible eval rows if the eval file is present
            if pair.get("eval") and all(Path(s["path"]).exists() for s in pair["eval"]):
                state = EvalState({"eval": pair["eval"]}, entry["strip"], entry["unit"])
                entry["eval_rows"] = state.rows
                entry["eval_rows_skipped_empty"] = state.skipped_empty
            results.append(entry)
            pair_order.append(entry)
            continue
        state = EvalState(pair, entry["strip"], entry["unit"])
        state.set_train_files(pair.get("train", []))
        key = (_train_signature(pair.get("train", [])), entry["strip"], entry["unit"])
        groups[key].append((pair, entry, state))
        results.append(entry)
        pair_order.append(entry)

    t_groups = time.time()
    for gi, (_key, items) in enumerate(groups.items(), 1):
        train_specs = items[0][0].get("train", [])
        log(
            f"[group {gi}/{len(groups)}] pairs={[it[0]['id'] for it in items]} "
            f"train_files={len(train_specs)} evals={[it[2].rows for it in items]}"
        )
        train_rows = 0
        for fi, spec in enumerate(train_specs):
            path = Path(spec["path"])
            if not path.exists():
                raise SystemExit(f"missing train file: {spec['path']}")
            n = 0
            for text in iter_rows(spec):
                train_rows += 1
                n += 1
                for _pair, _entry, state in items:
                    state.train_row(text, fi)
            log(f"  streamed {path.name}: rows={n}")
        log(f"  train_rows_total={train_rows} elapsed={time.time() - t_groups:.1f}s")
        for pair, entry, state in items:
            res = state.result()
            entry.update(res)
            entry["train"]["rows"] = train_rows
            entry["train_files"] = len(train_specs)
            entry["wall_s"] = round(time.time() - t_groups, 1)
            log(
                f"  [{pair['id']}] eval={res['eval_rows']} "
                f"exact={res['overlap']['exact_row']['hits']} "
                "windows="
                f"{(res['overlap']['window_40_stride_20'] or {}).get('hit_windows', 'n/a')} "
                f"word_types={res['overlap']['word']['word_types_hit']}"
            )

    out = {
        "audit": manifest.get("audit", "portfolio-overlap-audit"),
        "issue": manifest.get("issue", "612"),
        "window_chars": WINDOW,
        "window_stride": STRIDE,
        "method": {
            "row_key": (
                "NFC + per-language diacritic mark strip + whitespace-normalized "
                "exact input equality"
            ),
            "letter_stream": (
                "NFC + mark strip; non-letter/non-space runs -> single space; whitespace collapsed"
            ),
            "window_rule": (
                "40-char windows at stride 20 over the letter stream; "
                "strings shorter than 40 chars have no windows"
            ),
            "word_overlap": (
                "letter-stream whitespace tokens: eval token occurrences and "
                "unique types found in the training vocabulary"
            ),
            "overlap_free_rows": (
                "line pairs: eval rows with neither an exact-row nor a 40-char "
                "window hit; word pairs: eval rows whose word is not in train"
            ),
            "side": "visible input side only (the memorization vector); no target-side matching",
        },
        "pairs": pair_order,
        "wall_s": round(time.time() - t0, 1),
    }
    return out


def summary_text(result: dict) -> str:
    """Plain-text counts-only table (no corpus text)."""
    lines = [
        f"audit={result['audit']} issue={result['issue']} wall_s={result['wall_s']}",
        "id | status | eval_rows | exact_hits | exact_rate | win_hit_windows | "
        "win_eval_windows | win_rows_hit | word_types_hit | word_types | "
        "overlap_free_rows | overlap_free_rate | gate",
    ]
    for p in result["pairs"]:
        if p["status"] == "GATED":
            lines.append(
                f"{p['id']} | GATED | {p.get('eval_rows', '?')} | - | - | - | - | - | - | - | "
                "- | - | "
                f"{p.get('gate', '')}"
            )
            continue
        ov = p["overlap"]
        win = ov["window_40_stride_20"] or {}
        lines.append(
            f"{p['id']} | OK | {p['eval_rows']} | {ov['exact_row']['hits']} | "
            f"{ov['exact_row']['rate']} | {win.get('hit_windows', 'n/a')} | "
            f"{win.get('eval_windows', 'n/a')} | {win.get('rows_hit', 'n/a')} | "
            f"{ov['word']['word_types_hit']} | {ov['word']['eval_word_types']} | "
            f"{ov['overlap_free_rows']} | {ov['overlap_free_rate']} | -"
        )
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Default portfolio manifest (paths assume the HF Job mounts below)
# ---------------------------------------------------------------------------

AR8 = "/data-arabic"
HEB = "/data-hebrew"
RAB = "/data-rababa"
CK = "/ckpt"
HOMORICH_DIR = "/tmp/portfolio-homorich"
THAI_V4_DIR = "/tmp/portfolio-thai-v4"
REPO = Path(__file__).resolve().parent.parent

THAI_LEGACY_GATE = (
    "train labels not staged: the legacy 48,757 beam-4 teacher labels over "
    "Kaikki + epitran Wikipedia (`thai-ipa-expanded/train.jsonl`, secryst "
    "volume) are absent from the isx-training bucket (recursive listing "
    "2027-01-01: no kaikki/epitran/thai-ipa files) and from accessible HF "
    "datasets; eval set is committed at benchmarks/thai-kaikki-g2p/test.jsonl"
)

_TRAIN_ARABIC_R5 = [
    {"path": f"{AR8}/domain.txt", "format": "txt"},
    {"path": f"{AR8}/replay.txt", "format": "txt"},
]
_TRAIN_ARABIC_R7 = _TRAIN_ARABIC_R5 + [
    {"path": f"{AR8}/news.txt", "format": "txt"},
    {"path": f"{AR8}/wikinews2014_gold.txt", "format": "txt"},
]
_EVAL_SADEED = [
    {
        "path": f"{AR8}/sadeeddiac-25.parquet",
        "format": "parquet",
        "src_field": "input",
        "tgt_field": "output",
    }
]
_EVAL_WIKINEWS = [
    {
        "path": f"{AR8}/wikinews/WikiNews_2024_Multi_Ref.txt.diac",
        "format": "txt",
        "alternates": "first",
    }
]
_TRAIN_ARABIC_NEWS = [
    {
        "path": f"{AR8}/qcri-wiki.jsonl",
        "format": "jsonl",
        "src_field": "text",
        "split_newlines": True,
    }
]
_EVAL_HEB = [{"path": f"{HEB}/test.jsonl", "format": "jsonl", "src_field": "src"}]
_TRAIN_HEB = [{"path": f"{HEB}/train.jsonl", "format": "jsonl", "src_field": "src"}]
_EVAL_THAI_CLEAN = [
    {
        "path": f"{CK}/run-080-thai-evalclean/tha-phonemic-test.jsonl",
        "format": "jsonl",
        "src_field": "word",
        "tgt_field": "phonemic",
    }
]
_TRAIN_THAI_V5 = [
    {
        "path": f"{CK}/run-080-thai-lexicon-v5/tha-phonemic-v5-train.jsonl",
        "format": "jsonl",
        "src_field": "word",
        "tgt_field": "phonemic",
    }
]
_TRAIN_THAI_V1 = [
    {
        "path": f"{CK}/run-080-thai-lexicon/tha-phonemic-train.jsonl",
        "format": "jsonl",
        "src_field": "word",
        "tgt_field": "phonemic",
    }
]
_EVAL_THAI_V4_TEST = [{"path": f"{THAI_V4_DIR}/test.jsonl", "format": "jsonl", "src_field": "word"}]
_EVAL_THAI_V4_VAL = [
    {"path": f"{THAI_V4_DIR}/validation.jsonl", "format": "jsonl", "src_field": "word"}
]
_TRAIN_FAS_CROWN = [{"path": f"{CK}/run-076-fas-diac-retrain/train.jsonl", "format": "jsonl"}]
_EVAL_FAS_DOCS = [{"path": f"{CK}/run-076-fas-diac-retrain/test.jsonl", "format": "jsonl"}]
_EVAL_FAS_DOCS_CLEAN = [
    {
        "path": f"{CK}/wo94-docs-instrument/docs-test-clean/docs-test-clean.jsonl",
        "format": "jsonl",
    }
]
_EVAL_FAS_POETRY = [
    {"path": f"{CK}/run-089-fas-poetry-eval/fas-poetry-eval.jsonl", "format": "jsonl"}
]
_TRAIN_FAS_POETRY = [
    {
        "path": (
            f"{CK}/run-098-fas-acquisition/ganjoor-vocalized/"
            f"ganjoor-vocalized-{i:05d}-of-00008.jsonl"
        ),
        "format": "jsonl",
    }
    for i in range(7)
]
_EVAL_FAS_GANJOOR_VAL = [
    {
        "path": (
            f"{CK}/run-098-fas-acquisition/ganjoor-vocalized/ganjoor-vocalized-00007-of-00008.jsonl"
        ),
        "format": "jsonl",
    }
]
_EVAL_URD_DIAC = [{"path": f"{RAB}/data-diacrit/test.jsonl", "format": "jsonl"}]
_TRAIN_URD_DIAC = [{"path": f"{RAB}/data-diacrit/train.jsonl", "format": "jsonl"}]
_EVAL_URD_G2P = [{"path": f"{RAB}/data/test.jsonl", "format": "jsonl"}]
_TRAIN_URD_G2P = [{"path": f"{RAB}/data/train.jsonl", "format": "jsonl"}]

DEFAULT_PORTFOLIO = {
    "audit": "evaluation-integrity-portfolio-audit-612",
    "issue": "612",
    "pairs": [
        # ---- Arabic diacritization -------------------------------------
        {
            "id": "ara-sadeed-vs-r5",
            "family": "Arabic diacritization — SadeedDiac-25",
            "models": [
                "ara-vocalized-1.0",
                "ara-vocalized-small-1.0",
                "ara-vocalized-small-1.0-int8",
                "ara-vocalized-small-2.0",
                "ara-vocalized-small-2.0-int8",
                "ara-vocalized-small-2.1",
                "ara-vocalized-small-2.1-int8",
                "ara-vocalized-small-2.1-fp16",
                "ara-vocalized-small-int8static-2.1",
                "ara-vocalized-layerdrop-1.0",
                "ara-vocalized-layerdrop-1.0-int8",
                "ara-vocalized-layerdrop-1.0-int4",
            ],
            "eval_label": "SadeedDiac-25 (1,200 paragraphs)",
            "eval": _EVAL_SADEED,
            "train": _TRAIN_ARABIC_R5,
            "unit": "line",
            "strip": "ara",
            "source": (
                "WO101 lineage: r5-units domain.txt 500,000 + replay.txt 100,000; "
                "r6 teacher and the r6/r7-label students trained on r5-units "
                "(small-1.0/2.0/2.1, layerdrop)"
            ),
        },
        {
            "id": "ara-sadeed-vs-r7",
            "family": "Arabic diacritization — SadeedDiac-25",
            "models": [
                "ara-vocalized-2.0",
                "ara-vocalized-2.0-int8",
                "ara-vocalized-plane-1.0",
                "ara-vocalized-plane-large-1.0",
            ],
            "eval_label": "SadeedDiac-25 (1,200 paragraphs)",
            "eval": _EVAL_SADEED,
            "train": _TRAIN_ARABIC_R7,
            "unit": "line",
            "strip": "ara",
            "source": (
                "WO101 lineage: r5-units + news.txt 13,986 + wikinews2014_gold.txt 400 (r7); "
                "r7 teacher and the 551k-unit plane models (run-018/019)"
            ),
        },
        {
            "id": "ara-wikinews-vs-r5",
            "family": "Arabic diacritization — WikiNews-2024 multiref (OOD)",
            "models": ["ara-vocalized-1.0"],
            "eval_label": "WikiNews-2024 multiref (356 texts, first-alternate)",
            "eval": _EVAL_WIKINEWS,
            "train": _TRAIN_ARABIC_R5,
            "unit": "line",
            "strip": "ara",
            "source": "r6 OOD row (README, rababa r6 table): vs r5-units train",
        },
        {
            "id": "ara-wikinews-vs-r7",
            "family": "Arabic diacritization — WikiNews-2024 multiref (OOD)",
            "models": [
                "ara-vocalized-2.0",
                "ara-vocalized-2.0-int8",
                "ara-vocalized-plane-1.0",
                "ara-vocalized-plane-large-1.0",
            ],
            "eval_label": "WikiNews-2024 multiref (356 texts, first-alternate)",
            "eval": _EVAL_WIKINEWS,
            "train": _TRAIN_ARABIC_R7,
            "unit": "line",
            "strip": "ara",
            "source": "r7 OOD row: vs r5-units + news + wikinews2014_gold train",
        },
        {
            "id": "ara-sadeed-vs-news-silver",
            "family": "Arabic diacritization — news specialist (SadeedDiac-25 ID)",
            "models": ["ara-vocalized-news-1.0", "ara-diac-news-1.1"],
            "eval_label": "SadeedDiac-25 (1,200 paragraphs)",
            "eval": _EVAL_SADEED,
            "train": _TRAIN_ARABIC_NEWS,
            "unit": "line",
            "strip": "ara",
            "source": (
                "run-029 news specialist: 900K QCRI silver units (qcri-wiki.jsonl, "
                "run-040 stripped subset)"
            ),
        },
        {
            "id": "ara-wikinews-vs-news-silver",
            "family": "Arabic diacritization — news specialist (WikiNews-2024 multiref)",
            "models": ["ara-vocalized-news-1.0", "ara-diac-news-1.1"],
            "eval_label": "WikiNews-2024 multiref (356 texts, first-alternate)",
            "eval": _EVAL_WIKINEWS,
            "train": _TRAIN_ARABIC_NEWS,
            "unit": "line",
            "strip": "ara",
            "source": "run-029 news specialist: 900K QCRI silver units (qcri-wiki.jsonl)",
        },
        # ---- Hebrew diacritization -------------------------------------
        {
            "id": "heb-crown-test-vs-train",
            "family": "Hebrew diacritization — hebrew-v4 crown test (Nakdimon-derived, 1,864)",
            "models": [
                "heb-vocalized-1.0",
                "heb-vocalized-1.1",
                "heb-vocalized-small-1.0",
                "heb-vocalized-plane-1.0",
                "heb-vocalized-plane-2.0",
                "heb-vocalized-plane-3.0",
                "heb-vocalized-int8static-1.1",
                "multi-vocalized-base-1.0",
            ],
            "eval_label": "hebrew-v4 test.jsonl (1,864 rows)",
            "eval": _EVAL_HEB,
            "train": _TRAIN_HEB,
            "unit": "line",
            "strip": "heb",
            "source": (
                "corpora/hebrew-v4.yaml (train 50,433 / test 1,864); external Nakdimon "
                "audit already 0 hits (heb-b9-overlap); weak pretrain corpus "
                "pre-decontaminated 40-char windows vs test (manifest contam_dropped=1)"
            ),
        },
        # ---- Thai phonemic ---------------------------------------------
        {
            "id": "tha-cleanv1-vs-v5",
            "family": "Thai phonemic G2P — clean v1 test (3,210)",
            "models": ["tha-phonemic-1.0"],
            "eval_label": "clean v1 test (3,210 words)",
            "eval": _EVAL_THAI_CLEAN,
            "train": _TRAIN_THAI_V5,
            "unit": "word",
            "strip": "none",
            "source": "WO82 lexicon-first audit (PR #606): 783/3,210 = 24.39%; follow-up #610",
        },
        {
            "id": "tha-cleanv1-vs-v1train",
            "family": "Thai phonemic G2P — clean v1 test (3,210) vs v1 lexicon train",
            "models": ["tha-phonemic-1.0"],
            "eval_label": "clean v1 test (3,210 words)",
            "eval": _EVAL_THAI_CLEAN,
            "train": _TRAIN_THAI_V1,
            "unit": "word",
            "strip": "none",
            "source": "TODO.sota/67: v1 split was clean (0 overlap); v1 train 28,644",
        },
        {
            "id": "tha-kaikki-vs-legacy",
            "family": "Thai phonemic G2P — legacy Kaikki benchmark (1,219)",
            "models": [
                "tha-phonemic-base-1.0",
                "tha-phonemic-small-1.0",
                "tha-phonemic-small-1.0-int4",
            ],
            "eval_label": "thai-kaikki-g2p test (1,219 sentences)",
            "eval": [
                {
                    "path": str(REPO / "benchmarks/thai-kaikki-g2p/test.jsonl"),
                    "format": "jsonl",
                    "src_field": "src",
                }
            ],
            "train": [],
            "unit": "line",
            "strip": "none",
            "gate": THAI_LEGACY_GATE,
            "source": (
                "docs/RESULTS.md tha-g2p-base-1.0 / tha-g2p-small-1.0 (Kaikki 1,219 held-out)"
            ),
        },
        {
            "id": "tha-v4-test-vs-v5",
            "family": (
                "Thai phonemic G2P — external thai-g2p-v4 test (8,076) vs shipped v5 corpus"
            ),
            "models": ["tha-phonemic-1.0"],
            "eval_label": "thai-g2p-v4 test words (8,076 rows)",
            "eval": _EVAL_THAI_V4_TEST,
            "train": _TRAIN_THAI_V5,
            "unit": "word",
            "strip": "none",
            "source": (
                "WO70 B9 audit measured 1,286/8,076 (15.92%) against the v1 lexicon train "
                "(28,644 rows); the shipped tha-phonemic-1.0 (run-080-thai-lex-v6a) trained "
                "on the v5 corpus (92,669 rows; 27,621 of the 28,644 v1 words included), "
                "so the overlap against the actual training corpus is audited here"
            ),
        },
        {
            "id": "tha-v4-val-vs-v5",
            "family": (
                "Thai phonemic G2P — external thai-g2p-v4 validation (10,055) vs shipped v5 corpus"
            ),
            "models": ["tha-phonemic-1.0"],
            "eval_label": "thai-g2p-v4 validation words (10,055 rows)",
            "eval": _EVAL_THAI_V4_VAL,
            "train": _TRAIN_THAI_V5,
            "unit": "word",
            "strip": "none",
            "source": (
                "WO70 B9 audit measured 1,549/10,055 (15.41%) against the v1 lexicon train; "
                "shipped v6a trained on the v5 corpus (92,669 rows) — audited here"
            ),
        },
        {
            "id": "tha-v4-test-vs-v1",
            "family": ("Thai phonemic G2P — external thai-g2p-v4 test (8,076) vs v1 lexicon train"),
            "models": [],
            "eval_label": "thai-g2p-v4 test words (8,076 rows)",
            "eval": _EVAL_THAI_V4_TEST,
            "train": _TRAIN_THAI_V1,
            "unit": "word",
            "strip": "none",
            "source": "reproduces the WO70 B9 overlap audit (15.92% test; PR #609)",
        },
        {
            "id": "tha-v4-val-vs-v1",
            "family": (
                "Thai phonemic G2P — external thai-g2p-v4 validation (10,055) vs v1 lexicon train"
            ),
            "models": [],
            "eval_label": "thai-g2p-v4 validation words (10,055 rows)",
            "eval": _EVAL_THAI_V4_VAL,
            "train": _TRAIN_THAI_V1,
            "unit": "word",
            "strip": "none",
            "source": "reproduces the WO70 B9 overlap audit (15.41% validation; PR #609)",
        },
        # ---- Khmer -----------------------------------------------------
        {
            "id": "khm-multi-test-vs-train",
            "family": "Khmer phonemic — multi-task test (997)",
            "models": ["khm-phonemic-1.0"],
            "eval_label": "khm-multi-test.jsonl (997 rows)",
            "eval": [{"path": f"{CK}/run-090-khm-multi/khm-multi-test.jsonl", "format": "jsonl"}],
            "train": [{"path": f"{CK}/run-090-khm-multi/khm-multi-train.jsonl", "format": "jsonl"}],
            "unit": "line",
            "strip": "none",
            "source": "WO88 run-090-khm-multi (models.yaml dev CER 24.50, 997 rows)",
        },
        {
            "id": "khm-latn-test-vs-train",
            "family": "Khmer transliteration — secryst test split (895)",
            "models": ["khm-latn-1.0"],
            "eval_label": "khmer-translit test.jsonl (895 rows)",
            "eval": [
                {"path": f"{CK}/khmer-translit/run-081-recovery/test.jsonl", "format": "jsonl"}
            ],
            "train": [
                {"path": f"{CK}/khmer-translit/run-081-recovery/train.jsonl", "format": "jsonl"}
            ],
            "unit": "word",
            "strip": "none",
            "source": (
                "corpora/khm-latn.yaml (train 16,120 / val 895 / test 895); WO68/WO88 "
                "lineage reproduction"
            ),
        },
        {
            "id": "khm-lexicon-test-vs-train",
            "family": "Khmer lexicon arm (context; khm-dict corpus holdout 326)",
            "models": [],
            "eval_label": "khm-lexicon-test.jsonl (326 rows)",
            "eval": [
                {"path": f"{CK}/run-080-khm-lexicon/khm-lexicon-test.jsonl", "format": "jsonl"}
            ],
            "train": [
                {"path": f"{CK}/run-080-khm-lexicon/khm-lexicon-train.jsonl", "format": "jsonl"}
            ],
            "unit": "word",
            "strip": "none",
            "source": (
                "corpora/khm-dict.yaml (train 74,983 / test 326); dictionary-internal arm (WO68)"
            ),
        },
        # ---- Persian G2P -----------------------------------------------
        {
            "id": "fas-homorich-test-vs-train",
            "family": "Persian G2P — HomoRich seed-42 test split (10,576)",
            "models": ["fas-phonemic-1.0"],
            "eval_label": "HomoRich test (10,576 rows, reproduced seed-42 split)",
            "eval": [
                {
                    "path": f"{HOMORICH_DIR}/test.jsonl",
                    "format": "jsonl",
                    "src_field": "src",
                }
            ],
            "train": [
                {
                    "path": f"{HOMORICH_DIR}/train.jsonl",
                    "format": "jsonl",
                    "src_field": "src",
                }
            ],
            "unit": "line",
            "strip": "none",
            "source": (
                "tools/fas_b9_overlap_audit.py split recipe (seed 42; "
                "507,688/10,576/10,576); SentenceBench audit cited separately (174/400; #611)"
            ),
        },
        # ---- Persian vocalized (crown) ---------------------------------
        {
            "id": "fas-docs-test-vs-crown-train",
            "family": "Persian vocalized — docs test (9,288; historical instrument)",
            "models": ["fas-vocalized-base-1.0"],
            "eval_label": "fas docs test.jsonl (9,288 rows)",
            "eval": _EVAL_FAS_DOCS,
            "train": _TRAIN_FAS_CROWN,
            "unit": "line",
            "strip": "fas",
            "source": (
                "WO94 docs re-baseline (#496): 1,667 colliding rows on this instrument; "
                "historical 0.603% superseded by clean 0.6527%"
            ),
        },
        {
            "id": "fas-docs-clean-vs-crown-train",
            "family": "Persian vocalized — clean docs instrument (7,621)",
            "models": ["fas-vocalized-base-1.0"],
            "eval_label": "WO94 clean docs (7,621 rows)",
            "eval": _EVAL_FAS_DOCS_CLEAN,
            "train": _TRAIN_FAS_CROWN,
            "unit": "line",
            "strip": "fas",
            "source": (
                "WO94 clean instrument (#496): exact-row collisions removed by construction; "
                "metric docs_cer_row_mean_clean 0.6527"
            ),
        },
        {
            "id": "fas-poetry-vs-crown-train",
            "family": "Persian pitch — poetry gate vs crown train (baseline 0.3367)",
            "models": ["fas-vocalized-base-1.0"],
            "eval_label": "Ganjoor poetry gate (3,497 verses)",
            "eval": _EVAL_FAS_POETRY,
            "train": _TRAIN_FAS_CROWN,
            "unit": "line",
            "strip": "fas",
            "source": "WO99 poetry gate baseline row (crown 0.3367) vs crown train",
        },
        {
            "id": "fas-poetry-vs-poetry-train",
            "family": "Persian vocalized — poetry gate vs specialist train (0.148401)",
            "models": ["fas-vocalized-poetry-1.0"],
            "eval_label": "Ganjoor poetry gate (3,497 verses)",
            "eval": _EVAL_FAS_POETRY,
            "train": _TRAIN_FAS_POETRY,
            "unit": "line",
            "strip": "fas",
            "source": (
                "WO99: poetry_cer_row_mean 0.148401; train = Ganjoor vocalized shards 0-6 "
                "(215,067 rows), 40-char decontam vs both pinned evals"
            ),
        },
        {
            "id": "fas-docs-clean-vs-poetry-train",
            "family": (
                "Persian vocalized — clean docs vs poetry specialist train (informational 0.199303)"
            ),
            "models": ["fas-vocalized-poetry-1.0"],
            "eval_label": "WO94 clean docs (7,621 rows)",
            "eval": _EVAL_FAS_DOCS_CLEAN,
            "train": _TRAIN_FAS_POETRY,
            "unit": "line",
            "strip": "fas",
            "source": "WO99 docs_cer_row_mean_informational 0.199303 vs specialist train",
        },
        {
            "id": "fas-ganjoor-val-vs-poetry-train",
            "family": (
                "Persian vocalized — Ganjoor held-out shard 7 vs specialist train (0.037071)"
            ),
            "models": ["fas-vocalized-poetry-1.0"],
            "eval_label": (
                "Ganjoor vocalized shard 7 (30,724 verses; ganjoor_val 5,000-row "
                "slice drew from it)"
            ),
            "eval": _EVAL_FAS_GANJOOR_VAL,
            "train": _TRAIN_FAS_POETRY,
            "unit": "line",
            "strip": "fas",
            "source": ("WO99: ganjoor_val_cer_row_mean 0.037071 (5,000 rows, held-out shard 7)"),
        },
        # ---- Urdu vocalized --------------------------------------------
        {
            "id": "urd-diac-test-vs-train",
            "family": "Urdu vocalized — urd-dia held-out split (11,940)",
            "models": [
                "urd-vocalized-1.0",
                "urd-vocalized-2.0",
                "urd-vocalized-2.1",
                "urd-vocalized-base-1.0",
                "urd-vocalized-int8static-1.0",
                "multi-vocalized-base-1.0",
                "multi-vocalized-base-1.0-ur",
            ],
            "eval_label": "urd-dia test.jsonl (11,940 rows)",
            "eval": _EVAL_URD_DIAC,
            "train": _TRAIN_URD_DIAC,
            "unit": "line",
            "strip": "urd",
            "source": (
                "corpora/urd-dia.yaml (train 573,130 / test 11,940); 2.0 trained on relabeled "
                "439,786-row subset of the same train; multi-vocalized ur fold same corpus"
            ),
        },
        # ---- Urdu G2P --------------------------------------------------
        {
            "id": "urd-g2p-test-vs-train",
            "family": "Urdu G2P — humair025 held-out test split (12,699)",
            "models": ["urd-ipa-1.0", "urd-ipa-base-1.0"],
            "eval_label": "urd-g2p-dict test.jsonl (12,699 rows)",
            "eval": _EVAL_URD_G2P,
            "train": _TRAIN_URD_G2P,
            "unit": "line",
            "strip": "none",
            "source": (
                "corpora/urd-g2p-dict.yaml (train 609,580 / test 12,699); WO37/WO38 "
                "full-split protocol"
            ),
        },
    ],
}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _print_inspect(manifest: dict) -> None:
    seen: set[str] = set()
    for pair in manifest["pairs"]:
        print(f"== pair {pair['id']} (gate={'yes' if pair.get('gate') else 'no'})")
        for role in ("eval", "train"):
            for spec in pair.get(role, []):
                path = spec["path"]
                if path in seen:
                    continue
                seen.add(path)
                info = inspect_spec(spec)
                print(f"  [{role}] {json.dumps(info, ensure_ascii=False)}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, help="manifest JSON file")
    parser.add_argument("--default", action="store_true", help="run the default portfolio manifest")
    parser.add_argument("--out", type=Path, help="write the audit JSON here")
    parser.add_argument("--summary", type=Path, help="write the counts-only summary table here")
    parser.add_argument("--inspect", action="store_true", help="print file/field metadata only")
    parser.add_argument(
        "--prepare-homorich", action="store_true", help="reproduce the HomoRich seed-42 split"
    )
    parser.add_argument(
        "--prepare-thai-v4", action="store_true", help="fetch the pinned thai-g2p-v4 splits"
    )
    parser.add_argument(
        "--parquet", type=Path, help="HomoRich parquet path (for --prepare-homorich)"
    )
    parser.add_argument("--out-dir", type=Path, help="output dir for --prepare-*")
    parser.add_argument("--thai-v4-dir", type=Path, default=Path(THAI_V4_DIR))
    args = parser.parse_args(argv)

    if args.prepare_homorich:
        parquet = args.parquet
        if parquet is None:
            raise SystemExit("--prepare-homorich requires --parquet")
        meta = prepare_homorich(parquet, args.out_dir or Path(HOMORICH_DIR))
        print("HOMORICH_PREPARE " + json.dumps(meta, ensure_ascii=False), flush=True)
        return 0

    if args.prepare_thai_v4:
        meta = prepare_thai_v4(args.out_dir or args.thai_v4_dir)
        print("THAI_V4_PREPARE " + json.dumps(meta, ensure_ascii=False), flush=True)
        return 0

    if args.default:
        manifest = DEFAULT_PORTFOLIO
    elif args.manifest:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    else:
        raise SystemExit("pass --default or --manifest")

    if args.inspect:
        _print_inspect(manifest)
        return 0

    result = run_manifest(manifest)
    summary = summary_text(result)
    print(summary, flush=True)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {args.out}", flush=True)
    if args.summary:
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        args.summary.write_text(summary, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
