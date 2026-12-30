#!/usr/bin/env python3
"""WO101/WO102 zero-GPU feasibility: lexicon coverage of the eval slices.

Measures, per language, a word lexicon built from the shipped model's own
training corpora and how much of its eval slice it covers:

  * token coverage  — share of eval word-token occurrences whose
    undiacritized skeleton is in the training lexicon (the issue's
    first-step gate);
  * type coverage, fully-covered row share;
  * mark-weighted coverage — share of diacritic marks sitting on covered
    tokens (the surface a decode-side constraint could govern);
  * gold-admissible rate — among covered tokens, how often the gold
    vocalized form is one of the lexicon's admissible forms (if a hard
    constraint would drop the gold form it can only hurt);
  * lexicon ambiguity (admissible forms per skeleton);
  * per-eval-frequency-bucket coverage (rare-word / OOV slice);
  * automaton size (trie nodes over skeletons and over admissible forms).

Corpora are STREAMED from HF via HfFileSystem (block_size=16 MB) — no
corpus bytes are persisted locally. Zero GPU; CPU only.

Usage:
    python3 scripts/sota_feas_lexicon_coverage.py --langs urd,fas,ara,heb,tha \
        --out /tmp/sota-feas/coverage.json

Per-language mark conventions (derived from the corpora's own src
derivation, verified at load time):
  urd        U+064B..U+0652                     (src keeps U+0654/U+0670)
  fas        U+064B..U+0652 + U+0670            (WO94 pinned-eval strip set)
  ara        the r7 trainer's DIACRITICS_RE
  heb        the crown _NIQQUD_MARKS set        (includes maqaf U+05BE)
  tha        no marks: skeleton = the Thai input word/string
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import regex


def nfc(text: str) -> str:
    """Canonical Unicode normalization: canonically equivalent mark orders
    (shadda/fatha, Hebrew niqqud/meteg orders) are the same vocalization."""
    return unicodedata.normalize("NFC", text)

# ---------------------------------------------------------------------------
# Tokenisation and mark sets
# ---------------------------------------------------------------------------

# A word token is a maximal run of Unicode letters (L*), combining marks
# (M*), and the zero-width joiners. Digits, punctuation and whitespace are
# separators; punctuation carries no diacritics so it never constrains.
WORD_RE = regex.compile(r"[\p{L}\p{M}\u200C\u200D]+")
# Hebrew: the crown's mark set includes maqaf (U+05BE), which is stripped
# from the skeleton and therefore joins the letters on either side of it.
WORD_RE_HEB = regex.compile(r"[\p{L}\p{M}\u200C\u200D\u05BE]+")

URD_MARKS = frozenset(chr(c) for c in range(0x064B, 0x0653))
FAS_MARKS = URD_MARKS | {"\u0670"}
ARA_MARK_RE = re.compile(
    "[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06dc\u06df-\u06e8\u06ea-\u06ed]"
)
HEB_MARKS = frozenset("ְֱֲֳִֵֶַָֹֺֻּֽֿׁׂ־")
# The Hebrew crown set omits U+05C7 (qamats qatan) / U+034F (CGJ); the
# corpus keeps both identically in src and tgt, so they stay in the
# skeleton. No extra stripping is applied.


def strip_set(mark_set):
    def _strip(text: str) -> str:
        return "".join(ch for ch in text if ch not in mark_set)

    return _strip


def strip_ara(text: str) -> str:
    return ARA_MARK_RE.sub("", text)


def count_marks_set(mark_set):
    def _count(text: str) -> int:
        return sum(1 for ch in text if ch in mark_set)

    return _count


# ---------------------------------------------------------------------------
# Streaming HF reader (no local corpus bytes)
# ---------------------------------------------------------------------------

_FS = None


def _fs():
    global _FS
    if _FS is None:
        from huggingface_hub import HfFileSystem

        _FS = HfFileSystem()
    return _FS


def iter_lines(path: str, chunk: int = 8 * 1024 * 1024, block: int = 16 * 1024 * 1024):
    """Yield decoded lines from an HF bucket/dataset file via chunked
    range reads (fsspec block buffering; nothing is written to disk), or
    from a local file when the path is not an HF bucket/dataset path."""
    if not (path.startswith("buckets/") or path.startswith("datasets/")):
        with open(path, "rb") as f:
            for line in f:
                if line:
                    yield line.decode("utf-8", errors="replace")
        return
    with _fs().open(path, "rb", block_size=block) as f:
        buf = b""
        while True:
            data = f.read(chunk)
            if not data:
                break
            buf += data
            parts = buf.split(b"\n")
            buf = parts.pop()
            for part in parts:
                if part:
                    yield part.decode("utf-8", errors="replace")
        if buf:
            yield buf.decode("utf-8", errors="replace")


def iter_jsonl(path: str):
    for line in iter_lines(path):
        line = line.strip()
        if line:
            yield json.loads(line)


# ---------------------------------------------------------------------------
# Lexicon
# ---------------------------------------------------------------------------


class Lexicon:
    """skeleton -> {vocalized_form: count}."""

    def __init__(self, name: str):
        self.name = name
        self.forms: dict[str, dict[str, int]] = {}
        self.token_occurrences = 0
        self.skipped_empty = 0

    def add_token(self, skeleton: str, form: str) -> None:
        if not skeleton:
            self.skipped_empty += 1
            return
        bucket = self.forms.get(skeleton)
        if bucket is None:
            self.forms[skeleton] = {form: 1}
        else:
            bucket[form] = bucket.get(form, 0) + 1
        self.token_occurrences += 1

    def add_text(self, text: str, token_re, strip) -> None:
        add_token = self.add_token
        for tok in token_re.findall(text):
            tok = nfc(tok)
            skel = strip(tok)
            if skel:
                add_token(skel, tok)

    # -- stats -------------------------------------------------------------

    def stats(self) -> dict:
        n_skel = len(self.forms)
        form_counts = [len(c) for c in self.forms.values()]
        form_counts.sort()
        n_forms = sum(form_counts)
        n_form_chars = sum(
            len(f) for c in self.forms.values() for f in c
        )
        n_skel_chars = sum(len(s) for s in self.forms)
        if form_counts:
            mean = n_forms / n_skel
            median = form_counts[len(form_counts) // 2]
            p90 = form_counts[int(0.9 * (len(form_counts) - 1))]
            maxv = form_counts[-1]
            single = sum(1 for c in form_counts if c == 1) / n_skel
        else:
            mean = median = p90 = maxv = single = 0.0
        return {
            "skeletons": n_skel,
            "distinct_forms": n_forms,
            "token_occurrences": self.token_occurrences,
            "skeleton_chars": n_skel_chars,
            "form_chars": n_form_chars,
            "forms_per_skeleton": {
                "mean": round(mean, 4),
                "median": median,
                "p90": p90,
                "max": maxv,
                "single_form_share": round(single, 4),
            },
            "trie_nodes_skeletons": trie_nodes(self.forms.keys()),
            "trie_nodes_forms": trie_nodes(
                (f for c in self.forms.values() for f in c), limit=8_000_000
            ),
        }


def trie_nodes(strings, limit: int | None = None) -> int:
    """Number of nodes in a character trie over ``strings`` (root = 1)."""
    children: list[dict[str, int]] = [{}]
    for s in strings:
        node = 0
        for ch in s:
            nxt = children[node].get(ch)
            if nxt is None:
                nxt = len(children)
                children[node][ch] = nxt
                children.append({})
            node = nxt
        if limit is not None and len(children) > limit:
            return -1  # over the cap; caller records the cap hit
    return len(children)


# ---------------------------------------------------------------------------
# Eval-slice coverage
# ---------------------------------------------------------------------------


def _freq_bucket(n: int) -> str:
    if n == 1:
        return "1"
    if n <= 4:
        return "2-4"
    if n <= 19:
        return "5-19"
    return "20+"


def eval_diacritization(
    lex: Lexicon,
    rows,
    token_re,
    strip,
    count_marks,
    name: str,
    weight_by: str = "marks",
) -> dict:
    """rows: iterable of (skeleton_text, gold_text) or None for gold."""
    rows = list(rows)
    forms = lex.forms

    eval_freq: Counter[str] = Counter()
    for skel_text, _gold in rows:
        for tok in token_re.findall(skel_text):
            tok = strip(nfc(tok))
            if tok:
                eval_freq[tok] += 1

    occ_total = 0
    occ_covered = 0
    marks_total = 0
    marks_covered = 0
    chars_total = 0
    chars_covered = 0
    rows_total = 0
    rows_aligned = 0
    rows_full_covered = 0
    gold_occ = 0
    gold_covered_occ = 0
    gold_admissible = 0
    gold_top1 = 0
    forms_sum_covered = 0
    bucket = defaultdict(lambda: {"occ": 0, "covered": 0, "marks": 0, "marks_covered": 0})
    unmatched_examples: list[str] = []

    for skel_text, gold_text in rows:
        rows_total += 1
        s_toks = []
        for tok in token_re.findall(skel_text):
            tok = strip(nfc(tok))
            if tok:
                s_toks.append(tok)
        pairs: list[tuple[str, str | None]] = []
        aligned = False
        if gold_text is not None:
            g_toks = [nfc(t) for t in token_re.findall(gold_text)]
            g_toks = [t for t in g_toks if strip(t)]
            if len(g_toks) == len(s_toks) and all(
                strip(g) == s for s, g in zip(s_toks, g_toks, strict=True)
            ):
                aligned = True
                pairs = list(zip(s_toks, g_toks, strict=True))
            elif len(unmatched_examples) < 3:
                unmatched_examples.append(
                    f"src={s_toks[:4]} gold={g_toks[:4]}"
                )
        if aligned:
            rows_aligned += 1
        else:
            pairs = [(s, None) for s in s_toks]

        row_ok = True
        for skel, gold in pairs:
            occ_total += 1
            b = _freq_bucket(eval_freq[skel])
            bucket[b]["occ"] += 1
            entry = forms.get(skel)
            covered = entry is not None
            if covered:
                occ_covered += 1
                bucket[b]["covered"] += 1
                forms_sum_covered += len(entry)
            else:
                row_ok = False
            if weight_by == "marks":
                w = count_marks(gold) if gold is not None else 0
            else:
                w = len(gold or skel)
            marks_total += w
            chars_total += len(gold) if gold is not None else len(skel)
            if covered:
                marks_covered += w
                chars_covered += len(gold) if gold is not None else len(skel)
                bucket[b]["marks"] += w
                bucket[b]["marks_covered"] += w
            else:
                bucket[b]["marks"] += w
            if gold is not None:
                gold_occ += 1
                if covered:
                    gold_covered_occ += 1
                    if gold in entry:
                        gold_admissible += 1
                    top = max(entry.items(), key=lambda kv: kv[1])[0]
                    if top == gold:
                        gold_top1 += 1
        if row_ok and s_toks:
            rows_full_covered += 1

    n_types = len(eval_freq)
    covered_types = sum(1 for t in eval_freq if t in forms)
    weight_total = marks_total if weight_by == "marks" else chars_total
    weight_covered = marks_covered if weight_by == "marks" else chars_covered

    out = {
        "slice": name,
        "rows": rows_total,
        "rows_aligned_for_gold": rows_aligned,
        "rows_full_coverage": rows_full_covered,
        "row_full_coverage_rate": round(rows_full_covered / max(rows_total, 1), 6),
        "tokens_total": occ_total,
        "token_types": n_types,
        "token_coverage": round(occ_covered / max(occ_total, 1), 6),
        "type_coverage": round(covered_types / max(n_types, 1), 6),
        "covered_token_mean_forms": round(forms_sum_covered / max(occ_covered, 1), 4),
        f"{weight_by}_total": weight_total,
        f"{weight_by}_covered": weight_covered,
        f"{weight_by}_coverage": round(weight_covered / max(weight_total, 1), 6),
        "covered_occurrences": occ_covered,
        "covered_gold_admissible_rate": round(gold_admissible / max(gold_covered_occ, 1), 6),
        "covered_gold_top1_form_rate": round(gold_top1 / max(gold_covered_occ, 1), 6),
        "gold_occurrences_aligned": gold_occ,
        "overall_gold_admissible_rate": round(gold_admissible / max(gold_occ, 1), 6),
        "by_eval_frequency": {
            k: {
                "token_share": round(bucket[k]["occ"] / max(occ_total, 1), 6),
                "coverage": round(bucket[k]["covered"] / max(bucket[k]["occ"], 1), 6),
                "mark_share": round(bucket[k]["marks"] / max(marks_total, 1), 6),
            }
            for k in ("1", "2-4", "5-19", "20+")
        },
    }
    if unmatched_examples:
        out["alignment_failure_examples"] = unmatched_examples
    return out


# ---------------------------------------------------------------------------
# Thai (G2P) lexicon coverage
# ---------------------------------------------------------------------------


def eval_thai_wordlist(lex: Lexicon, rows) -> dict:
    """rows: list of dict {word, phonemic} — each row is a word entry."""
    forms = lex.forms
    n = 0
    covered = 0
    gold_adm = 0
    gold_cov = 0
    top1 = 0
    forms_sum = 0
    for r in rows:
        word = r["word"].strip()
        gold = r["phonemic"]
        if not word:
            continue
        n += 1
        entry = forms.get(word)
        if entry is not None:
            covered += 1
            gold_cov += 1
            forms_sum += len(entry)
            if gold in entry:
                gold_adm += 1
            if max(entry.items(), key=lambda kv: kv[1])[0] == gold:
                top1 += 1
    return {
        "rows": n,
        "rows_covered": covered,
        "token_coverage": round(covered / max(n, 1), 6),
        "covered_mean_forms": round(forms_sum / max(covered, 1), 4),
        "covered_gold_admissible_rate": round(gold_adm / max(gold_cov, 1), 6),
        "covered_gold_top1_form_rate": round(top1 / max(gold_cov, 1), 6),
    }


def eval_thai_text(lex: Lexicon, rows) -> dict:
    """Sentence-level Kaikki test: greedy longest-match over the lexicon
    word set (Thai has no word spaces)."""
    vocab = {k for k in lex.forms if " " not in k and len(k) >= 2}
    maxlen = max((len(k) for k in vocab), default=1)
    n_rows = 0
    chars = 0
    covered = 0
    full_rows = 0
    exact_rows = 0
    pieces_total = 0
    pieces_hit = 0
    rows_full_list = []
    for r in rows:
        src = r["src"].strip()
        if not src:
            continue
        n_rows += 1
        body = "".join(ch for ch in src if not ch.isspace())
        chars += len(body)
        if body in lex.forms:
            exact_rows += 1
        # whitespace-split pieces (Thai rows occasionally contain spaces)
        for piece in src.split():
            pieces_total += 1
            if piece in lex.forms:
                pieces_hit += 1
        # greedy maximal munch over the non-space string
        i = 0
        cov = 0
        while i < len(body):
            j = min(len(body), i + maxlen)
            hit = 0
            while j > i:
                if body[i:j] in vocab:
                    hit = j - i
                    break
                j -= 1
            if hit:
                cov += hit
                i += hit
            else:
                i += 1
        covered += cov
        if cov == len(body):
            full_rows += 1
        else:
            rows_full_list.append(round(cov / len(body), 3))
    return {
        "rows": n_rows,
        "rows_exact_in_lexicon": exact_rows,
        "rows_exact_rate": round(exact_rows / max(n_rows, 1), 6),
        "whitespace_pieces": pieces_total,
        "whitespace_piece_hit_rate": round(pieces_hit / max(pieces_total, 1), 6),
        "munch_char_coverage": round(covered / max(chars, 1), 6),
        "munch_full_row_rate": round(full_rows / max(n_rows, 1), 6),
        "munch_row_coverage_min": min(rows_full_list) if rows_full_list else 1.0,
    }


# ---------------------------------------------------------------------------
# Per-language pipelines
# ---------------------------------------------------------------------------

AR8 = "datasets/Interscript/arabic-r8"


def build_urd() -> dict:
    base = "buckets/rhtse/jobs-artifacts/rababa-urdu-cc174b96/data-diacrit"
    lex = Lexicon("urd")
    strip = strip_set(URD_MARKS)
    consistency = {"rows": 0, "strip_mismatch": 0}
    t = time.time()
    for r in iter_jsonl(f"{base}/train.jsonl"):
        lex.add_text(r["tgt"], WORD_RE, strip)
        consistency["rows"] += 1
        if strip(r["tgt"]) != r["src"]:
            consistency["strip_mismatch"] += 1
    print(
        f"[urd] lexicon built in {time.time()-t:.1f}s: {len(lex.forms)} skeletons",
        file=sys.stderr,
    )
    rows = [(r["src"], r["tgt"]) for r in iter_jsonl(f"{base}/test.jsonl")]
    ev = eval_diacritization(
        lex, rows, WORD_RE, strip, count_marks_set(URD_MARKS), "urd-test-full-11940"
    )
    return {
        "model": "urd-vocalized-2.1 (run-097 direct-gold ByT5-small, int8)",
        "training_corpora": [f"hf://{base}/train.jsonl (573,130 rows)"],
        "mark_convention": "strip U+064B..U+0652 (src keeps U+0654/U+0670)",
        "train_consistency": consistency,
        "lexicon": lex.stats(),
        "evals": {"urd-test-full": ev},
    }


def build_fas() -> dict:
    base = "buckets/Interscript/isx-training"
    strip = strip_set(FAS_MARKS)
    lex = Lexicon("fas-crown")
    consistency = {"rows": 0, "strip_mismatch": 0}
    t = time.time()
    for r in iter_jsonl(f"{base}/run-076-fas-diac-retrain/train.jsonl"):
        lex.add_text(r["tgt"], WORD_RE, strip)
        consistency["rows"] += 1
        if strip(r["tgt"]) != r["src"]:
            consistency["strip_mismatch"] += 1
    print(
        f"[fas] crown lexicon in {time.time()-t:.1f}s: {len(lex.forms)} skeletons",
        file=sys.stderr,
    )

    def load_jsonl(path):
        out = []
        for r in iter_jsonl(path):
            out.append((r["src"], r["tgt"]))
        return out

    evals = {
        "fas-docs-test-9288": eval_diacritization(
            lex, load_jsonl(f"{base}/run-076-fas-diac-retrain/test.jsonl"),
            WORD_RE, strip, count_marks_set(FAS_MARKS), "fas-docs-test-9288",
        ),
        "fas-docs-clean-7621": eval_diacritization(
            lex,
            load_jsonl(f"{base}/wo94-docs-instrument/docs-test-clean/docs-test-clean.jsonl"),
            WORD_RE, strip, count_marks_set(FAS_MARKS), "fas-docs-clean-7621",
        ),
        "fas-ganjoor-poetry-3497": eval_diacritization(
            lex, load_jsonl(f"{base}/run-089-fas-poetry-eval/fas-poetry-eval.jsonl"),
            WORD_RE, strip, count_marks_set(FAS_MARKS), "fas-ganjoor-poetry-3497",
        ),
    }

    # Secondary: the poetry specialist's own lexicon (Ganjoor shards 0-6).
    lex_p = Lexicon("fas-poetry-specialist")
    t = time.time()
    n = 0
    for i in range(7):
        path = (
            f"{base}/run-098-fas-acquisition/ganjoor-vocalized/"
            f"ganjoor-vocalized-0000{i}-of-00008.jsonl"
        )
        for r in iter_jsonl(path):
            lex_p.add_text(r["tgt"], WORD_RE, strip)
            n += 1
    print(
        f"[fas] poetry lexicon in {time.time()-t:.1f}s ({n} rows): "
        f"{len(lex_p.forms)} skeletons",
        file=sys.stderr,
    )
    evals_p = {
        "fas-ganjoor-poetry-3497": eval_diacritization(
            lex_p, load_jsonl(f"{base}/run-089-fas-poetry-eval/fas-poetry-eval.jsonl"),
            WORD_RE, strip, count_marks_set(FAS_MARKS), "fas-ganjoor-poetry-3497",
        ),
        "fas-docs-clean-7621": eval_diacritization(
            lex_p,
            load_jsonl(f"{base}/wo94-docs-instrument/docs-test-clean/docs-test-clean.jsonl"),
            WORD_RE, strip, count_marks_set(FAS_MARKS), "fas-docs-clean-7621",
        ),
    }
    return {
        "model": "fas-vocalized-base-1.0 (run-078 ByT5-base, int8) + fas-vocalized-poetry-1.0",
        "training_corpora": [
            f"hf://{base}/run-076-fas-diac-retrain/train.jsonl (445,869 rows)",
            f"hf://{base}/run-098-fas-acquisition/ganjoor-vocalized "
            "shards 0-6 (215,067 rows, poetry specialist)",
        ],
        "mark_convention": (
            "strip U+064B..U+0652 + U+0670 (keeps U+0654 hamza-above, WO94)"
        ),
        "train_consistency": consistency,
        "lexicon": lex.stats(),
        "evals": evals,
        "poetry_specialist_lexicon": lex_p.stats(),
        "poetry_specialist_evals": evals_p,
    }


def build_ara() -> dict:
    strip = strip_ara
    mark_chars = (
        {chr(c) for c in range(0x0610, 0x061B)}
        | {chr(c) for c in range(0x064B, 0x0660)}
        | {chr(0x0670)}
        | {chr(c) for c in range(0x06D6, 0x06DD)}
        | {chr(c) for c in range(0x06DF, 0x06E9)}
        | {chr(c) for c in range(0x06EA, 0x06EE)}
    )
    count_marks = count_marks_set(mark_chars)
    lex = Lexicon("ara-r7")
    files = [("domain.txt", 0), ("replay.txt", 0), ("news.txt", 0),
             ("wikinews2014_gold.txt", 0)]
    counts = {}
    t = time.time()
    for fname, _ in files:
        n = 0
        for line in iter_lines(f"{AR8}/{fname}"):
            line = line.strip()
            if not line:
                continue
            lex.add_text(line, WORD_RE, strip)
            n += 1
        counts[fname] = n
        print(f"[ara] {fname}: {n} rows ({time.time()-t:.0f}s elapsed)", file=sys.stderr)

    def load_sadeed():
        import pandas as pd

        df = pd.read_parquet(f"hf://{AR8}/sadeeddiac-25.parquet")
        return [(str(r["input"]), str(r["output"])) for _, r in df.iterrows()]

    def load_wikinews():
        out = []
        for line in iter_lines(f"{AR8}/wikinews/WikiNews_2024_Multi_Ref.txt.diac"):
            line = line.strip()
            if not line:
                continue
            firsts = " ".join(w.split("/", 1)[0] for w in line.split())
            out.append((strip(firsts), firsts))
        return out

    evals = {
        "ara-sadeeddiac25-1200": eval_diacritization(
            lex, load_sadeed(), WORD_RE, strip, count_marks, "ara-sadeeddiac25-1200"
        ),
        "ara-wikinews2024-multiref-356": eval_diacritization(
            lex, load_wikinews(), WORD_RE, strip, count_marks, "ara-wikinews2024-multiref-356"
        ),
    }
    return {
        "model": "ara-vocalized-2.0 (r7 ByT5-base) / ara-vocalized-small-2.1 (student, int8)",
        "training_corpora": [
            "hf://datasets/Interscript/arabic-r8/domain.txt (r5 paragraph units)",
            "hf://datasets/Interscript/arabic-r8/replay.txt (r5 replay units)",
            "hf://datasets/Interscript/arabic-r8/news.txt (r7 news mix)",
            "hf://datasets/Interscript/arabic-r8/wikinews2014_gold.txt (r7 gold)",
        ],
        "train_rows": counts,
        "mark_convention": "r7 trainer DIACRITICS_RE (U+0610-061A, 064B-065F, 0670, 06D6-06ED)",
        "lexicon": lex.stats(),
        "evals": evals,
    }


def build_heb() -> dict:
    strip = strip_set(HEB_MARKS)
    count_marks = count_marks_set(HEB_MARKS)
    t = time.time()
    lex_gold = Lexicon("heb-gold")
    consistency = {"rows": 0, "strip_mismatch": 0}
    for r in iter_jsonl("datasets/Interscript/hebrew-v4/train.jsonl"):
        lex_gold.add_text(r["tgt"], WORD_RE_HEB, strip)
        consistency["rows"] += 1
        if strip(r["tgt"]) != r["src"]:
            consistency["strip_mismatch"] += 1
    print(
        f"[heb] gold lexicon in {time.time()-t:.1f}s: "
        f"{len(lex_gold.forms)} skeletons",
        file=sys.stderr,
    )

    # gold + full weak corpus (8 shards; the trainer capped at 1.5M of the
    # 2.67M unique rows after a seed-42 shuffle — this is the superset).
    lex_all = Lexicon("heb-gold+weak")
    for skel, bucket in lex_gold.forms.items():
        lex_all.forms[skel] = dict(bucket)
    lex_all.token_occurrences = lex_gold.token_occurrences
    t = time.time()
    weak_rows = 0
    pipes = 0
    for i in range(8):
        path = (
            "datasets/Interscript/he-knesset-v6-weak/"
            f"heb-knesset-weak-0000{i}-of-00008.jsonl"
        )
        for r in iter_jsonl(path):
            tgt = r["tgt"]
            if "|" in tgt:
                pipes += 1
                tgt = tgt.replace("|", "")
            lex_all.add_text(tgt, WORD_RE_HEB, strip)
            weak_rows += 1
        print(f"[heb] weak shard {i}: {weak_rows} rows ({time.time()-t:.0f}s)", file=sys.stderr)

    test_rows = [
        (r["src"], r["tgt"]) for r in iter_jsonl("datasets/Interscript/hebrew-v4/test.jsonl")
    ]
    evals_gold = {
        "heb-crown-test-1864": eval_diacritization(
            lex_gold, test_rows, WORD_RE_HEB, strip, count_marks, "heb-crown-test-1864"
        )
    }
    evals_all = {
        "heb-crown-test-1864": eval_diacritization(
            lex_all, test_rows, WORD_RE_HEB, strip, count_marks, "heb-crown-test-1864"
        )
    }
    return {
        "model": "heb-vocalized-plane-3.0 (run-094 ByT5-base plane, int8)",
        "training_corpora": [
            "hf://datasets/Interscript/hebrew-v4/train.jsonl (50,433 gold rows)",
            "hf://datasets/Interscript/he-knesset-v6-weak (8 shards, "
            "2.67M unique machine-labeled rows; trainer sampled 1.5M)",
        ],
        "mark_convention": (
            "crown _NIQQUD_MARKS (incl. maqaf U+05BE; "
            "U+05C7/U+034F stay in the skeleton)"
        ),
        "train_consistency": consistency,
        "weak_rows": weak_rows,
        "weak_rows_with_pipes": pipes,
        "lexicon_gold_only": lex_gold.stats(),
        "evals_gold_only_lexicon": evals_gold,
        "lexicon_gold_plus_weak": lex_all.stats(),
        "evals_gold_plus_weak_lexicon": evals_all,
    }


def build_tha() -> dict:
    base = "buckets/Interscript/isx-training"
    lex = Lexicon("tha-v5")
    for r in iter_jsonl(f"{base}/run-080-thai-lexicon-v5/tha-phonemic-v5-train.jsonl"):
        word = r["word"].strip()
        if word:
            lex.add_token(word, r["phonemic"])
    clean = list(iter_jsonl(f"{base}/run-080-thai-evalclean/tha-phonemic-test-clean.jsonl"))
    # Kaikki sentence-level test is committed in the repo
    kaikki = list(iter_jsonl("benchmarks/thai-kaikki-g2p/test.jsonl"))
    clean_eval = eval_thai_wordlist(lex, clean)
    kaikki_eval = eval_thai_text(lex, kaikki)
    # frequency buckets for clean split
    eval_freq = Counter(r["word"].strip() for r in clean)
    bucket = defaultdict(lambda: {"n": 0, "covered": 0})
    for r in clean:
        w = r["word"].strip()
        b = bucket[_freq_bucket(eval_freq[w])]
        b["n"] += 1
        if w in lex.forms:
            b["covered"] += 1
    clean_eval["by_eval_frequency"] = {
        k: {
            "token_share": round(bucket[k]["n"] / max(len(clean), 1), 6),
            "coverage": round(bucket[k]["covered"] / max(bucket[k]["n"], 1), 6),
        }
        for k in ("1", "2-4", "5-19", "20+")
    }
    # kaikki whitespace pieces
    return {
        "model": "tha-phonemic-1.0 (run-080-thai-lex-v6a ByT5-small; seq2seq, not plane)",
        "training_corpora": [
            f"hf://{base}/run-080-thai-lexicon-v5/tha-phonemic-v5-train.jsonl (92,669 rows)",
        ],
        "mark_convention": "no diacritic marks: skeleton = the Thai input word/string",
        "lexicon": lex.stats(),
        "evals": {
            "tha-clean-test-3210": clean_eval,
            "tha-kaikki-test-1219": kaikki_eval,
        },
    }


BUILDERS = {
    "urd": build_urd,
    "fas": build_fas,
    "ara": build_ara,
    "heb": build_heb,
    "tha": build_tha,
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--langs", default="urd,fas,ara,heb,tha")
    ap.add_argument("--out", default="/tmp/sota-feas/coverage.json")
    args = ap.parse_args()
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    result = {}
    for lang in [x.strip() for x in args.langs.split(",") if x.strip()]:
        print(f"=== {lang}", file=sys.stderr, flush=True)
        t = time.time()
        result[lang] = BUILDERS[lang]()
        print(f"=== {lang} done in {time.time()-t:.1f}s", file=sys.stderr, flush=True)
        # incremental save so a later failure keeps earlier results
        out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {k: {"lexicon": v.get("lexicon")} for k, v in result.items()},
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
