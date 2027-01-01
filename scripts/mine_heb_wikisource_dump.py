#!/usr/bin/env python3
"""WO48b — Hebrew Wikisource database-dump gold-niqqud miner (issue #635).

The he-wiki API route and the he-wikisource API route are exhausted
(WO48: 1,244 pairs / 0 paragraphs). This script mines the canonical
Wikimedia XML dump instead: raw wikitext preserves niqqud inline and is
served under CC BY-SA 4.0 (site ``rightsinfo``: Creative Commons
Attribution-Share Alike 4.0).

Source channel: ``dumps.wikimedia.org/hewikisource/<snapshot>/
hewikisource-<snapshot>-pages-articles.xml.bz2`` (the ``pages-articles``
dump contains all namespaces; ns 0 only is mined). License: CC BY-SA 4.0
— every row retains ``title`` + ``pageid`` + ``revid`` for attribution via
page history; the manifest records the dump snapshot, sha1/md5/sha256 and
the license URL.

Pipeline (single streaming pass, in-job; corpora never touch the laptop):

  1. Stream-download the bz2 dump; record bytes, sha1, sha256, md5 and
     Last-Modified; verify the pinned Wikimedia sha1.
  2. iterparse the XML; keep ns 0 pages, skip redirects
     (``<redirect/>`` / ``#REDIRECT`` / ``#הפניה``).
  3. Wikitext -> text (`clean_wikitext`): comments, ``<noinclude>``
     blocks, refs and tables dropped; ``<br>`` and the Hebrew line-break
     template ``{{ש}}`` become newlines; templates are flattened ONLY
     when the call carries pointed text: positional values (incl. numeric
     ``N=`` keys) and content named args (``תוכן`` / ``מילה``; the
     morphology template's ``מילה=בְּ/רֵאשִׁית`` loses its morpheme
     slashes) are kept — e.g. ``{{מ:אות-ג|בְּ}}`` is the verse's first
     letter, ``{{נוסח|main|2=variant}}`` keeps only the main reading, and
     ``{{צ|סוג=...|תוכן=...}}`` keeps the quote; unpointed metadata
     templates (``{{מ:פסוק|...}}``, navigation, layout) are dropped, as
     are citation/footnote templates (``{{הערה}}``, ``{{מקור}}``) even
     when pointed; ``[[a|b]]`` -> b; category/file links dropped;
     headings unmarked; entities unescaped.
  4. Drop cantillation (U+0591-U+05AF, te'amim) from the target — the
     crown test (Nakdimon-derived) carries zero cantillation — and derive
     ``src`` by the crown skeleton strip (the 18-char ``HEB_MARKS`` set
     incl. maqaf U+05BE; qamats qatan U+05C7 is kept, matching
     ``scripts/eval_heb_clean_subset.py``).
  5. Sentence units: lines split on ``[.!?׃]`` + whitespace. A sentence
     passes when Hebrew letters >= --min-letters AND the share of Hebrew
     letters carrying >= 1 niqqud mark >= --voc-frac AND the Hebrew-letter
     share of non-space chars >= --min-heb-frac; rows with leftover markup
     (braces, pipes, brackets, or a morpheme slash glued to a Hebrew
     letter) are dropped. Calibration: the 1,864-row crown test has density
     min 0.478 / p5 0.583 / median 0.676 (threshold 0.55 sits below the
     p5; a 0.85 threshold would keep only 4 rows).
  6. Contamination: the visible input side (the crown ``src``) is
     normalized by the WO92/WO94 method (``normalize_row`` + 40-char
     windows, stride 20, over the letter stream) and matched against the
     crown test (``hebrew-v4/test.jsonl``) and the pinned Nakdimon gold
     (``elazarg/nakdimon`` tests/new/expected, MIT, commit 66ec5b6; its
     undotted skeleton is the same ``HEB_MARKS`` strip). Exact and window
     hits are dropped and counted.
  7. Dedupe: exact (normalized src + NFC whitespace-collapsed tgt) and
     near-duplicate (src letter stream + pointed letter/mark stream, so
     punctuation-only variants — e.g. the same verse on a ``/ניקוד`` and
     a ``/טעמים`` subpage — collapse). First occurrence in dump order wins.

Modes (counts only in logs; corpus text is only written to the staged
JSONL shards/sample files, never printed):

  probe  threshold sweep (min letters x voc-frac), template/suffix
         diagnostics, eval calibration, canonical-threshold yield +
         contamination counts, and a seeded uniform reservoir sample of
         N rows for spot-check.
  mine   apply chosen thresholds; write contiguous source-order shards,
         manifest.json (counts + provenance + license), SHA256SUMS.txt
         and DONE. ``--skip-suffixes`` excludes title suffixes such as
         ``תרשים טעמים`` (cantillation-diagram pages).

Usage (HF Job; hebrew-v4 dataset mounted at /data-hebrew, bucket at
/ckpt; Nakdimon gold fetched in-job to /tmp/nakdimon-gold):

  python3 scripts/mine_heb_wikisource_dump.py probe \\
      --crown-test /data-hebrew/test.jsonl \\
      --nakdimon-gold /tmp/nakdimon-gold \\
      --out-dir /ckpt/heb-wikisource-mined/probe --sample 40

  python3 scripts/mine_heb_wikisource_dump.py mine \\
      --crown-test /data-hebrew/test.jsonl \\
      --nakdimon-gold /tmp/nakdimon-gold \\
      --out-dir /ckpt/heb-wikisource-mined --shards 8 \\
      --voc-frac 0.55 --min-letters 20
"""

from __future__ import annotations

import argparse
import bz2
import hashlib
import html
import json
import random
import re
import sys
import time
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
_REPO_SRC = Path(__file__).resolve().parent.parent / "src"
if _REPO_SRC.is_dir() and str(_REPO_SRC) not in sys.path:
    sys.path.insert(0, str(_REPO_SRC))
from build_heb_eval_clean_subset import (  # noqa: E402
    HEB_MARKS,
    normalize_row,
    windows_of,
)

# --- Dump provenance (he-wikisource snapshot 20261201) ---------------------
# Pins from dumps.wikimedia.org/hewikisource/20261201/{dumpstatus.json,
# hewikisource-20261201-sha1sums.txt} (probed 2027-01-01).
SNAPSHOT = "20261201"
DUMP_URL = (
    "https://dumps.wikimedia.org/hewikisource/20261201/hewikisource-20261201-pages-articles.xml.bz2"
)
DUMP_SIZE = 470131076
DUMP_SHA1 = "eba4d4c32f4cc1a87ecd2d63ff19add65305aa94"
DUMP_MD5 = "7c002db7ca6f1671883479e33d958dde"
# sha256 of the fetched bytes (recorded by the 2027-01-01 probe job
# rhtse/6b3727e98ed4b5948fa2a703; pinned here so `mine` verifies it).
DUMP_SHA256 = "1ecea077e61127889c7e8a8a6bcb93dc7df0e7f48cd875969a16d211e40104e9"
DUMP_LAST_MODIFIED = "Tue, 01 Dec 2026 20:18:34 GMT"
LICENSE = "CC BY-SA 4.0"
LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
LICENSE_TEXT = "Creative Commons Attribution-Share Alike 4.0"
ATTRIBUTION = (
    "Wikimedia Hebrew Wikisource (he.wikisource.org), dump snapshot "
    f"{SNAPSHOT}; each row carries title + pageid + revid — authors are "
    "attributed via page history (CC BY-SA 4.0 requires attribution and "
    "share-alike on derived corpora)"
)
USER_AGENT = (
    "Interscript-miner/1.0 (https://github.com/interscript/interscript-models; "
    "WO48b Hebrew Wikisource gold-niqqud corpus mining)"
)
MEDIA_NS = "{http://www.mediawiki.org/xml/export-0.11/}"
CORPUS_PREFIX = "heb-wikisource-mined"

# --- Hebrew mark sets --------------------------------------------------------
# HEB_MARKS (18 chars, incl. maqaf U+05BE; qamats qatan U+05C7 kept) is the
# crown skeleton strip set and equals harness.nakdimon.NIQQUD_MARKS.
CANTILLATION = frozenset(chr(c) for c in range(0x0591, 0x05B0))  # te'amim
NIQQUD_DENSITY_MARKS = frozenset(
    [chr(c) for c in range(0x05B0, 0x05BD)] + ["\u05bd", "\u05bf", "\u05c1", "\u05c2", "\u05c7"]
)
# Marks that attach to a preceding letter (excludes maqaf U+05BE, which is a
# word-joining punctuation, and sof pasuq U+05C3).
_CLUSTER_MARKS = frozenset((HEB_MARKS - {"\u05be"}) | CANTILLATION | {"\u05c7"})
_POINTED_ANY = frozenset(NIQQUD_DENSITY_MARKS | CANTILLATION)
_POINTED_RE = re.compile("[\u0591-\u05c7]")
_SOF_PASUQ = "\u05c3"
# Any remaining braces/pipes or tag/link brackets mean the wikitext did not
# fully flatten (parser-function residue, broken links); drop the sentence.
_LEFTOVER_MARKUP = ("{", "}", "|", "[", "]", "<", ">")

# --- Markup regexes ----------------------------------------------------------
_RE_COMMENT = re.compile(r"<!--.*?-->", re.S)
_RE_NOINCLUDE = re.compile(r"<noinclude\b[^>]*>.*?</noinclude>", re.S | re.I)
_RE_REF = re.compile(r"<ref\b[^>]*?/>|<ref\b[^>]*>.*?</ref>", re.S | re.I)
_RE_TABLE = re.compile(r"\{\|.*?\|\}", re.S)
_RE_BR = re.compile(r"<br\b[^>]*>", re.I)
_RE_SH = re.compile(r"\{\{\s*ש\s*\}\}")
_RE_INNER_TEMPLATE = re.compile(r"\{\{([^{}]*)\}\}")
_RE_TAG = re.compile(r"<[^>]+>")
_RE_MAGIC = re.compile(r"__[A-Z]+__")
_RE_CATEGORY_LINK = re.compile(r"\[\[\s*(?:קטגוריה|Category)\s*:[^\]]*\]\]", re.I)
_RE_FILE_LINK = re.compile(r"\[\[\s*(?:קובץ|תמונה|File|Image)\s*:[^\]]*\]\]", re.I)
_RE_LINK_PIPE = re.compile(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]")
_RE_LINK_EXT = re.compile(r"\[(?:https?://|ftp://)\S+\s+([^\]]+)\]")
_RE_LINK_EXT_BARE = re.compile(r"\[(?:https?://|ftp://)\S+\]")
_RE_HEADING = re.compile(r"(?m)^=+\s*([^=\n]+?)\s*=+\s*$")
_RE_LIST = re.compile(r"(?m)^[:;#*]+")
_RE_HR = re.compile(r"(?m)^-{4,}\s*$")
_RE_SENT_SPLIT = re.compile(r"(?<=[.!?\u05c3])\s+")
_RE_HEB_SLASH = re.compile("[\u0590-\u05ff]/|/[\u0590-\u05ff]")


def log(msg: str) -> None:
    print(f"[heb-wikisource-635] {msg}", flush=True)


# --- Hebrew text helpers -----------------------------------------------------


def is_hebrew_letter(ch: str) -> bool:
    return "\u05d0" <= ch <= "\u05ea"


def strip_cantillation(text: str) -> str:
    return "".join(c for c in text if c not in CANTILLATION)


def strip_marks(text: str) -> str:
    """Crown skeleton: remove the 18-char HEB_MARKS set (incl. maqaf)."""
    return "".join(c for c in text if c not in HEB_MARKS)


def niqqud_stats(text: str) -> tuple[int, int]:
    """(hebrew_letters, letters carrying >= 1 niqqud mark).

    A letter's mark cluster is the run of combining marks immediately after
    it (cantillation + niqqud + meteg/rafe/shin/sin/qamats-qatan); maqaf,
    paseq and sof pasuq are not part of the cluster and do not count.
    """
    letters = 0
    marked = 0
    i = 0
    n = len(text)
    while i < n:
        if is_hebrew_letter(text[i]):
            letters += 1
            j = i + 1
            has_mark = False
            while j < n and text[j] in _CLUSTER_MARKS:
                if text[j] in NIQQUD_DENSITY_MARKS:
                    has_mark = True
                j += 1
            if has_mark:
                marked += 1
            i = j
        else:
            i += 1
    return letters, marked


def vocalization_fraction(letters: int, marked: int) -> float:
    return marked / letters if letters else 0.0


def hebrew_fraction(text: str, letters: int) -> float:
    """Hebrew letters / non-space chars excluding combining marks.

    The denominator excludes niqqud/cantillation marks so fully pointed text
    is not penalized: the 1,864-row crown test has min 0.50 / p5 0.82 /
    median 0.95 under this definition (0.32 / 0.46 / 0.53 if marks counted).
    """
    base = sum(1 for c in text if not c.isspace() and c not in _CLUSTER_MARKS)
    return letters / base if base else 0.0


def pointed_stream(text: str) -> str:
    """Hebrew letter+mark stream of a pointed text (punctuation/spaces out)."""
    return "".join(
        c for c in unicodedata.normalize("NFC", text) if is_hebrew_letter(c) or c in _CLUSTER_MARKS
    )


# --- Wikitext cleaning -------------------------------------------------------

# Named template arguments that carry visible CONTENT (kept when the template
# call is pointed): {{צ|סוג=...|תוכן=<quote>}} and {{דקדוק|מילה=<word>|...}}
# (the morphology template on /רכיבים pages; "/" marks morpheme boundaries in
# its OSHB notation and is not rendered).
_NAMED_CONTENT_ARGS = frozenset({"תוכן", "מילה"})
# Citation / footnote templates: dropped whole even when they carry pointed
# text (a footnote is not part of the running verse/prayer text).
_DROP_TEMPLATES = frozenset(
    {
        "הערה",
        "הערות שוליים",
        "הערות שוליים2",
        "הערת שוליים",
        "מקור",
        "ref",
        "Ref",
    }
)


def _is_drop_template(name: str) -> bool:
    return name in _DROP_TEMPLATES or name.startswith("הערה/") or name.startswith("הערות שוליים/")


def _content_arg(arg: str, template: str) -> str | None:
    """Return an argument's visible content value, or None to drop it.

    Plain positional arguments are kept. MediaWiki numeric keys (``1=...``)
    are positional except in ``נוסח`` (where ``2=`` holds variant-reading
    notes). Other named arguments are dropped unless the key is a content
    argument (``תוכן`` / ``מילה``).
    """
    idx = arg.find("=")
    key = arg[:idx].strip() if idx > 0 else ""
    is_named = idx > 0 and 0 < len(key) <= 12 and " " not in key and "\n" not in key
    if not is_named:
        return arg.strip() or None
    if key.isdigit() and template != "נוסח":
        return arg[idx + 1 :].strip() or None
    if key in _NAMED_CONTENT_ARGS:
        value = arg[idx + 1 :].strip()
        if key == "מילה":
            value = value.replace("/", "")
        return value or None
    return None


def _template_replacement(inner: str, diag: dict | None = None) -> str:
    """Flatten one brace-free template call.

    Pointed calls keep their positional argument values (and any content
    named argument); unpointed calls are dropped (they are metadata: verse
    numbers, navigation, headings, layout); parser functions (``#...``) and
    citation/footnote templates are always dropped.
    """
    name = inner.split("|", 1)[0].strip()
    if diag is not None:
        diag["templates_seen"][name[:40]] += 1
    if name.startswith("#") or _is_drop_template(name):
        return " "
    pointed = any(c in _POINTED_ANY for c in inner)
    if not pointed:
        return " "
    if diag is not None:
        diag["templates_kept"][name[:40]] += 1
    kept = []
    for arg in inner.split("|")[1:]:
        value = _content_arg(arg, name)
        if value:
            kept.append(value)
    return " ".join(kept) if kept else " "


def flatten_templates(text: str, diag: dict | None = None, max_passes: int = 20) -> str:
    """Flatten innermost templates first; neutralize residual braces."""
    for _ in range(max_passes):
        new = _RE_INNER_TEMPLATE.sub(lambda m: _template_replacement(m.group(1), diag), text)
        if new == text:
            break
        text = new
    return text.replace("{{", " ").replace("}}", " ")


def clean_wikitext(wt: str, diag: dict | None = None) -> str:
    """Wikitext -> visible text (line structure preserved)."""
    s = wt
    s = _RE_COMMENT.sub(" ", s)
    s = _RE_NOINCLUDE.sub(" ", s)
    s = _RE_REF.sub(" ", s)
    s = _RE_TABLE.sub(" ", s)
    s = _RE_BR.sub("\n", s)
    s = _RE_SH.sub("\n", s)
    s = flatten_templates(s, diag)
    s = _RE_TAG.sub(" ", s)
    s = _RE_MAGIC.sub(" ", s)
    s = _RE_CATEGORY_LINK.sub(" ", s)
    s = _RE_FILE_LINK.sub(" ", s)
    s = _RE_LINK_PIPE.sub(r"\1", s)
    s = _RE_LINK_EXT.sub(r"\1", s)
    s = _RE_LINK_EXT_BARE.sub(" ", s)
    s = _RE_HEADING.sub(r"\1", s)
    s = s.replace("'''", "").replace("''", "")
    s = _RE_LIST.sub("", s)
    s = _RE_HR.sub(" ", s)
    s = html.unescape(s)
    lines = [" ".join(ln.split()) for ln in s.split("\n")]
    return "\n".join(ln for ln in lines if ln)


def split_sentences(line: str) -> list[str]:
    return [s.strip() for s in _RE_SENT_SPLIT.split(line) if s.strip()]


def iter_page_sentences(wt: str, diag: dict | None = None) -> Iterator[str]:
    for line in clean_wikitext(wt, diag).split("\n"):
        yield from split_sentences(line)


def has_leftover_markup(sentence: str) -> bool:
    """True when a sentence carries unflattened markup or morpheme slashes.

    Besides stray braces/pipes/brackets, a slash glued to a Hebrew letter is
    the OSHB morpheme boundary of the /רכיבים subpages (e.g. לְ/אָסָף);
    spaced slashes (the poetry hemistich separator `` / ``) are kept.
    """
    return any(tok in sentence for tok in _LEFTOVER_MARKUP) or bool(_RE_HEB_SLASH.search(sentence))


def analysed_sentence(raw: str) -> dict:
    """Drop cantillation and compute the niqqud statistics of a sentence."""
    canto = sum(1 for c in raw if c in CANTILLATION)
    tgt = strip_cantillation(raw).strip() if canto else raw.strip()
    letters, marked = niqqud_stats(tgt)
    return {"tgt": tgt, "canto": canto, "letters": letters, "marked": marked}


def title_suffix(title: str) -> str:
    return title.rsplit("/", 1)[1] if "/" in title else "(root)"


# --- Evaluation-set loaders / contamination ---------------------------------


def load_crown_test(path: Path) -> tuple[list[str], list[str], dict]:
    """(visible-input texts, gold texts, provenance) for hebrew-v4/test.jsonl."""
    srcs: list[str] = []
    tgts: list[str] = []
    raw_sha = hashlib.sha256()
    with path.open("rb") as fh:
        for raw in fh:
            raw_sha.update(raw)
            if not raw.strip():
                continue
            row = json.loads(raw)
            srcs.append(str(row.get("src", "")))
            tgts.append(str(row.get("tgt", "")))
    meta = {
        "path": path.name,
        "rows": len(srcs),
        "sha256": raw_sha.hexdigest(),
    }
    return srcs, tgts, meta


def load_nakdimon_gold(gold_dir: Path) -> tuple[list[str], dict]:
    """(document texts, provenance) for the pinned Nakdimon gold tree."""
    from harness import nakdimon

    nakdimon.verify_gold_manifest(gold_dir)
    docs = nakdimon.load_gold(gold_dir)
    meta = {
        "commit": nakdimon.NAKDIMON_COMMIT,
        "docs": len(docs),
        "sources": len({d.source for d in docs}),
        "manifest_sha256": nakdimon.GOLD_MANIFEST_SHA256,
        "license": nakdimon.NAKDIMON_LICENSE,
    }
    return [d.text for d in docs], meta


class ContaminationIndex:
    """Exact-key + 40-char-window (stride 20) overlap index on the visible
    input side (WO92/WO94 convention: normalize_row + windows_of)."""

    def __init__(self) -> None:
        self.exact: set[str] = set()
        self.windows: set[str] = set()

    def add_eval_text(self, text: str) -> None:
        key, letter = normalize_row(text)
        if key:
            self.exact.add(key)
        self.windows.update(windows_of(letter))

    def add_eval_key(self, text: str) -> None:
        key, _letter = normalize_row(text)
        if key:
            self.exact.add(key)

    def hit(self, src_key: str, src_letter: str) -> str | None:
        if src_key in self.exact:
            return "exact"
        for win in windows_of(src_letter):
            if win in self.windows:
                return "window"
        return None

    def stats(self) -> dict:
        return {
            "exact_keys": len(self.exact),
            "windows": len(self.windows),
            "window_chars": 40,
            "stride": 20,
        }


def build_contamination_index(
    crown_texts: list[str], gold_texts: list[str]
) -> tuple[ContaminationIndex, ContaminationIndex, ContaminationIndex]:
    crown_idx = ContaminationIndex()
    for text in crown_texts:
        crown_idx.add_eval_text(text)
    gold_idx = ContaminationIndex()
    for doc in gold_texts:
        gold_idx.add_eval_text(doc)  # windows over the whole document
        for line in doc.split("\n"):
            if line.strip():
                gold_idx.add_eval_key(line)
    merged = ContaminationIndex()
    merged.exact = crown_idx.exact | gold_idx.exact
    merged.windows = crown_idx.windows | gold_idx.windows
    return crown_idx, gold_idx, merged


# --- Dedupe keys -------------------------------------------------------------


def row_hashes(src: str, tgt: str) -> dict:
    """Normalized keys for contamination + dedupe (blake2b-16 digests).

    The near key ignores meteg (U+05BD) in the pointed stream: the
    ``/ניקוד`` and ``/טעמים`` subpages of a Tanakh chapter carry the same
    vocalization modulo meteg (and final punctuation), so they collapse to
    one row (first occurrence in dump order wins).
    """
    src_key, src_letter = normalize_row(src)
    tgt_nfc = unicodedata.normalize("NFC", tgt)
    exact_blob = src_key + "\x1f" + " ".join(tgt_nfc.split())
    near_pointed = pointed_stream(tgt_nfc).replace("\u05bd", "")
    near_blob = src_letter + "\x1f" + near_pointed
    return {
        "src_key": src_key,
        "src_letter": src_letter,
        "exact": hashlib.blake2b(exact_blob.encode("utf-8"), digest_size=16).digest(),
        "near": hashlib.blake2b(near_blob.encode("utf-8"), digest_size=16).digest(),
    }


# --- Dump fetch / iteration ---------------------------------------------------


def _hash_file(path: Path) -> dict:
    sha1 = hashlib.sha1()
    sha256 = hashlib.sha256()
    md5 = hashlib.md5()
    size = 0
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            sha1.update(chunk)
            sha256.update(chunk)
            md5.update(chunk)
            size += len(chunk)
    return {
        "size_bytes": size,
        "sha1": sha1.hexdigest(),
        "sha256": sha256.hexdigest(),
        "md5": md5.hexdigest(),
    }


def verify_dump(path: Path, sha1: str = "", sha256: str = "", size: int | None = None) -> dict:
    meta = _hash_file(path)
    if sha1 and meta["sha1"] != sha1:
        raise ValueError(f"dump sha1 mismatch: {meta['sha1']} != {sha1}")
    if sha256 and meta["sha256"] != sha256:
        raise ValueError(f"dump sha256 mismatch: {meta['sha256']} != {sha256}")
    if size is not None and meta["size_bytes"] != size:
        raise ValueError(f"dump size mismatch: {meta['size_bytes']} != {size}")
    meta["last_modified"] = DUMP_LAST_MODIFIED
    return meta


def ensure_dump(
    dump_dir: Path, url: str = DUMP_URL, sha1: str = DUMP_SHA1, sha256: str = DUMP_SHA256
) -> tuple[Path, dict]:
    """Download (stream, once) the dump and verify hashes."""
    dump_dir.mkdir(parents=True, exist_ok=True)
    dest = dump_dir / url.rsplit("/", 1)[-1]
    if dest.exists():
        meta = verify_dump(dest, sha1, sha256, DUMP_SIZE or None)
        log(f"[fetch] cached {dest.name} bytes={meta['size_bytes']} sha256={meta['sha256'][:16]}…")
        return dest, meta
    log(f"[fetch] streaming {url}")
    h_sha1 = hashlib.sha1()
    h_sha256 = hashlib.sha256()
    h_md5 = hashlib.md5()
    size = 0
    t0 = time.time()
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    last_modified = DUMP_LAST_MODIFIED
    with urllib.request.urlopen(req, timeout=180) as resp, dest.open("wb") as fh:
        last_modified = resp.headers.get("Last-Modified", last_modified)
        while True:
            chunk = resp.read(1 << 20)
            if not chunk:
                break
            fh.write(chunk)
            h_sha1.update(chunk)
            h_sha256.update(chunk)
            h_md5.update(chunk)
            size += len(chunk)
            if size % (100 << 20) < (1 << 20):
                log(f"[fetch] {size / 1e6:.0f} MB in {time.time() - t0:.0f}s")
    meta = {
        "size_bytes": size,
        "sha1": h_sha1.hexdigest(),
        "sha256": h_sha256.hexdigest(),
        "md5": h_md5.hexdigest(),
        "last_modified": last_modified,
    }
    if sha1 and meta["sha1"] != sha1:
        raise ValueError(f"dump sha1 mismatch: {meta['sha1']} != {sha1}")
    if sha256 and meta["sha256"] != sha256:
        raise ValueError(f"dump sha256 mismatch: {meta['sha256']} != {sha256}")
    if DUMP_SIZE and size != DUMP_SIZE:
        raise ValueError(f"dump size mismatch: {size} != {DUMP_SIZE}")
    log(
        f"[fetch] done bytes={size} sha1={meta['sha1'][:12]}… "
        f"sha256={meta['sha256'][:16]}… in {time.time() - t0:.0f}s"
    )
    return dest, meta


def iter_dump_pages(path: Path, media_ns: str = MEDIA_NS) -> Iterator[dict]:
    """Stream ns->dict pages out of a bz2 MediaWiki export dump."""
    with bz2.open(path, "rt", encoding="utf-8", errors="replace") as fh:
        for _event, elem in ET.iterparse(fh, events=("end",)):
            if elem.tag != media_ns + "page":
                continue
            rev = elem.find(media_ns + "revision")
            page = {
                "ns": (elem.findtext(media_ns + "ns") or "").strip(),
                "title": (elem.findtext(media_ns + "title") or "").strip(),
                "pageid": (elem.findtext(media_ns + "id") or "").strip(),
                "revid": (rev.findtext(media_ns + "id") or "").strip() if rev is not None else "",
                "text": (rev.findtext(media_ns + "text") or "") if rev is not None else "",
                "redirect": elem.find(media_ns + "redirect") is not None,
            }
            elem.clear()
            yield page


def is_redirect(page: dict) -> bool:
    if page["redirect"]:
        return True
    head = page["text"].lstrip()[:16].upper()
    return head.startswith("#REDIRECT") or page["text"].lstrip().startswith("#הפניה")


# --- Eval calibration ---------------------------------------------------------


def _percentile(sorted_xs: list[float], p: float) -> float:
    if not sorted_xs:
        return 0.0
    idx = min(len(sorted_xs) - 1, int(p * len(sorted_xs)))
    return sorted_xs[idx]


def density_summary(texts: list[str]) -> dict:
    """Density distribution + threshold pass counts for a set of pointed texts."""
    dens: list[float] = []
    letters_total = 0
    for text in texts:
        letters, marked = niqqud_stats(text)
        if not letters:
            continue
        letters_total += letters
        dens.append(marked / letters)
    dens_sorted = sorted(dens)
    return {
        "rows": len(dens),
        "letters_total": letters_total,
        "density_min": round(dens_sorted[0], 4) if dens_sorted else 0.0,
        "density_p5": round(_percentile(dens_sorted, 0.05), 4),
        "density_median": round(_percentile(dens_sorted, 0.5), 4),
        "density_p95": round(_percentile(dens_sorted, 0.95), 4),
        "density_max": round(dens_sorted[-1], 4) if dens_sorted else 0.0,
        "pass_by_threshold": {
            str(th): sum(1 for x in dens if x >= th) for th in (0.3, 0.55, 0.7, 0.85)
        },
    }


def letter_fraction_summary(texts: list[str]) -> dict:
    """Hebrew-letter share (marks excluded from the denominator) distribution."""
    fr: list[float] = []
    for text in texts:
        letters, _marked = niqqud_stats(text)
        if not letters:
            continue
        fr.append(hebrew_fraction(text, letters))
    fr_sorted = sorted(fr)
    return {
        "rows": len(fr),
        "min": round(fr_sorted[0], 4) if fr_sorted else 0.0,
        "p5": round(_percentile(fr_sorted, 0.05), 4),
        "median": round(_percentile(fr_sorted, 0.5), 4),
        "p95": round(_percentile(fr_sorted, 0.95), 4),
        "pass_0.5": sum(1 for x in fr if x >= 0.5),
    }


# --- Probe mode ---------------------------------------------------------------

SWEEP_MIN_LETTERS = (8, 20, 40)
SWEEP_VOC = (0.3, 0.55, 0.7, 0.85)
# combos whose de-duplicated unique count is tracked (memory-bounded)
UNIQUE_COMBOS = ((8, 0.55), (20, 0.3), (20, 0.55), (20, 0.7), (20, 0.85), (40, 0.55))
CANONICAL = (20, 0.55)


def _empty_diag() -> dict:
    return {"templates_seen": Counter(), "templates_kept": Counter()}


def _merge_diag(into: dict, diag: dict) -> None:
    into["templates_seen"].update(diag["templates_seen"])
    into["templates_kept"].update(diag["templates_kept"])


def probe_sweep(
    dump_path: Path,
    crown_src: list[str],
    crown_tgt: list[str],
    gold_texts: list[str],
    out_dir: Path,
    sample_rows: int = 40,
    skip_suffixes: frozenset[str] = frozenset(),
) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    dump_meta = verify_dump(dump_path)
    crown_idx, gold_idx, contam = build_contamination_index(crown_src, gold_texts)

    ns_counts: Counter = Counter()
    redirects = 0
    pages_no_pointed = 0
    pages_cleaned = 0
    pages_suffix_skipped = 0
    ns0_pages = 0
    suffix_pages: Counter = Counter()
    suffix_rows: Counter = Counter()
    tmpl_diag = _empty_diag()
    sweep_raw: Counter = Counter()
    unique_sets: dict[tuple[int, float], set[bytes]] = {c: set() for c in UNIQUE_COMBOS}
    # canonical-threshold funnel (dedupe + contamination)
    canon = Counter()
    canon_seen: set[bytes] = set()
    canon_suffix: Counter = Counter()
    canon_dup_suffix: Counter = Counter()
    # {sample reservoir: seeded, uniform over dump order}
    rng = random.Random(635)
    sample: list[dict] = []
    leftover_examples = 0
    t0 = time.time()
    pages_seen = 0

    for page in iter_dump_pages(dump_path):
        pages_seen += 1
        ns_counts[page["ns"]] += 1
        if page["ns"] != "0":
            continue
        ns0_pages += 1
        if is_redirect(page):
            redirects += 1
            continue
        if skip_suffixes and title_suffix(page["title"]) in skip_suffixes:
            pages_suffix_skipped += 1
            continue
        if not _POINTED_RE.search(page["text"]):
            pages_no_pointed += 1
            continue
        pages_cleaned += 1
        diag = _empty_diag()
        kept_in_page = 0
        for raw in iter_page_sentences(page["text"], diag):
            if has_leftover_markup(raw):
                leftover_examples += 1
                continue
            rec = analysed_sentence(raw)
            letters = rec["letters"]
            if letters < min(SWEEP_MIN_LETTERS):
                continue
            voc = vocalization_fraction(letters, rec["marked"])
            for ml in SWEEP_MIN_LETTERS:
                if letters < ml:
                    continue
                for vf in SWEEP_VOC:
                    if voc >= vf:
                        sweep_raw[(ml, vf)] += 1
            tgt = rec["tgt"]
            src = strip_marks(tgt)
            hashes = row_hashes(src, tgt)
            for combo in UNIQUE_COMBOS:
                if letters >= combo[0] and voc >= combo[1]:
                    if combo == CANONICAL:
                        continue  # handled by the canonical funnel below
                    unique_sets[combo].add(hashes["near"])
            if letters >= CANONICAL[0] and voc >= CANONICAL[1]:
                canon["raw"] += 1
                h = hashes["near"]
                if h in canon_seen:
                    canon["dup_near"] += 1
                    canon_dup_suffix[title_suffix(page["title"])] += 1
                    continue
                canon_seen.add(h)
                hit = contam.hit(hashes["src_key"], hashes["src_letter"])
                if hit == "exact":
                    canon["contam_exact"] += 1
                    continue
                if hit == "window":
                    canon["contam_window"] += 1
                    continue
                canon["kept"] += 1
                canon["kept_letters"] += letters
                canon_suffix[title_suffix(page["title"])] += 1
                kept_in_page += 1
                if sample_rows > 0:
                    entry = {
                        "title": page["title"],
                        "pageid": page["pageid"],
                        "revid": page["revid"],
                        "src": src,
                        "tgt": tgt,
                    }
                    if canon["kept"] <= sample_rows:
                        sample.append(entry)
                    else:
                        j = rng.randrange(canon["kept"])
                        if j < sample_rows:
                            sample[j] = entry
        if kept_in_page:
            suffix_pages[title_suffix(page["title"])] += 1
            suffix_rows[title_suffix(page["title"])] += kept_in_page
        _merge_diag(tmpl_diag, diag)
        if pages_seen % 20000 == 0:
            log(
                f"[probe] pages={pages_seen} cleaned={pages_cleaned} "
                f"canon_kept={canon['kept']} t={time.time() - t0:.0f}s"
            )

    sweep = {}
    for ml in SWEEP_MIN_LETTERS:
        for vf in SWEEP_VOC:
            row = {"raw": sweep_raw[(ml, vf)]}
            if (ml, vf) == CANONICAL:
                row["unique"] = canon["kept"] + canon["contam_exact"] + canon["contam_window"]
            elif (ml, vf) in unique_sets:
                row["unique"] = len(unique_sets[(ml, vf)])
            sweep[f"min_letters={ml},voc_frac={vf}"] = row

    sample_path = out_dir / "sample.jsonl"
    with sample_path.open("w", encoding="utf-8") as fh:
        for row in sample:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    sample_sha = hashlib.sha256(sample_path.read_bytes()).hexdigest()

    suffix_top = {
        "pages_with_kept": suffix_pages.most_common(30),
        "rows_kept": suffix_rows.most_common(30),
    }
    report = {
        "mode": "probe",
        "corpus_id": CORPUS_PREFIX,
        "snapshot": SNAPSHOT,
        "dump": {
            "url": DUMP_URL,
            "size_bytes": dump_meta["size_bytes"],
            "sha1": dump_meta["sha1"],
            "sha256": dump_meta["sha256"],
            "md5": dump_meta["md5"],
            "last_modified": dump_meta["last_modified"],
        },
        "license": {"id": LICENSE, "url": LICENSE_URL, "text": LICENSE_TEXT},
        "pages": {
            "pages_seen": pages_seen,
            "ns_counts": ns_counts.most_common(12),
            "ns0_pages": ns0_pages,
            "redirects": redirects,
            "suffix_skipped": pages_suffix_skipped,
            "ns0_no_pointed": pages_no_pointed,
            "ns0_cleaned": pages_cleaned,
        },
        "sweep": sweep,
        "canonical": {
            "min_letters": CANONICAL[0],
            "voc_frac": CANONICAL[1],
            "raw": canon["raw"],
            "dup_near": canon["dup_near"],
            "dup_near_suffixes": canon_dup_suffix.most_common(20),
            "contam_exact": canon["contam_exact"],
            "contam_window": canon["contam_window"],
            "kept": canon["kept"],
            "kept_letters": canon["kept_letters"],
            "suffixes": canon_suffix.most_common(20),
        },
        "suffixes": suffix_top,
        "contamination": {
            "crown_test": {**crown_idx.stats(), "rows": len(crown_src)},
            "nakdimon_gold": {**gold_idx.stats(), "docs": len(gold_texts)},
            "merged": contam.stats(),
        },
        "calibration": {
            "crown_test_tgt_density": density_summary(crown_tgt),
            "crown_test_tgt_letter_fraction": letter_fraction_summary(crown_tgt),
            "nakdimon_gold_density": density_summary(gold_texts),
            "nakdimon_gold_letter_fraction": letter_fraction_summary(gold_texts),
        },
        "diagnostics": {
            "leftover_markup_rows": leftover_examples,
            "templates_seen_top": tmpl_diag["templates_seen"].most_common(40),
            "templates_kept_top": tmpl_diag["templates_kept"].most_common(60),
            "templates_distinct": {
                "seen": len(tmpl_diag["templates_seen"]),
                "kept": len(tmpl_diag["templates_kept"]),
            },
        },
        "sample": {"path": sample_path.name, "rows": len(sample), "sha256": sample_sha},
        "elapsed_s": round(time.time() - t0, 1),
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    (out_dir / "probe.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (out_dir / "PROBE_DONE").write_text("ok\n", encoding="utf-8")
    log(f"[probe] done pages={pages_seen} kept={canon['kept']} elapsed={report['elapsed_s']}s")
    return report


# --- Mine mode ----------------------------------------------------------------


def _write_shards(out_dir: Path, rows: list[dict], n_shards: int) -> tuple[list[dict], str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    total = len(rows)
    n = max(1, min(n_shards, total)) if total else 1
    base = (total + n - 1) // n if total else 0
    shards: list[dict] = []
    sums_lines: list[str] = []
    for i in range(n):
        chunk = rows[i * base : (i + 1) * base] if total else []
        if total and not chunk:
            continue
        name = f"{CORPUS_PREFIX}-{i:05d}-of-{n:05d}.jsonl"
        path = out_dir / name
        h = hashlib.sha256()
        size = 0
        with path.open("wb") as fh:
            for row in chunk:
                blob = (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8")
                fh.write(blob)
                h.update(blob)
                size += len(blob)
        entry = {
            "path": name,
            "rows": len(chunk),
            "bytes": size,
            "sha256": h.hexdigest(),
        }
        shards.append(entry)
        sums_lines.append(f"{entry['sha256']}  {name}\n")
    return shards, "".join(sums_lines)


def mine_dump(
    dump_path: Path,
    crown_texts: list[str],
    gold_texts: list[str],
    crown_meta: dict,
    gold_meta: dict,
    out_dir: Path,
    voc_frac: float = 0.55,
    min_letters: int = 20,
    min_heb_frac: float = 0.5,
    n_shards: int = 8,
    skip_suffixes: frozenset[str] = frozenset(),
) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    dump_meta = verify_dump(dump_path)
    crown_idx, gold_idx, contam = build_contamination_index(crown_texts, gold_texts)
    counters: Counter = Counter()
    ns_counts: Counter = Counter()
    suffix_pages: Counter = Counter()
    suffix_rows: Counter = Counter()
    exact_seen: set[bytes] = set()
    near_seen: set[bytes] = set()
    rows: list[dict] = []
    t0 = time.time()
    pages_seen = 0

    for page in iter_dump_pages(dump_path):
        pages_seen += 1
        ns_counts[page["ns"]] += 1
        if page["ns"] != "0":
            continue
        counters["ns0_pages"] += 1
        if is_redirect(page):
            counters["redirects"] += 1
            continue
        if skip_suffixes and title_suffix(page["title"]) in skip_suffixes:
            counters["suffix_skipped"] += 1
            continue
        if not _POINTED_RE.search(page["text"]):
            counters["ns0_no_pointed"] += 1
            continue
        counters["ns0_cleaned"] += 1
        kept_in_page = 0
        for raw in iter_page_sentences(page["text"]):
            counters["sentences"] += 1
            if has_leftover_markup(raw):
                counters["drop_leftover_markup"] += 1
                continue
            rec = analysed_sentence(raw)
            tgt = rec["tgt"]
            letters = rec["letters"]
            if rec["canto"]:
                counters["rows_canto_stripped_marks"] += rec["canto"]
            if letters < min_letters:
                counters["drop_min_letters"] += 1
                continue
            if vocalization_fraction(letters, rec["marked"]) < voc_frac:
                counters["drop_voc_frac"] += 1
                continue
            if hebrew_fraction(tgt, letters) < min_heb_frac:
                counters["drop_heb_frac"] += 1
                continue
            src = strip_marks(tgt)
            if not src:
                continue
            hashes = row_hashes(src, tgt)
            hit = contam.hit(hashes["src_key"], hashes["src_letter"])
            if hit == "exact":
                counters["drop_contam_exact"] += 1
                continue
            if hit == "window":
                counters["drop_contam_window"] += 1
                continue
            if hashes["exact"] in exact_seen:
                counters["drop_dup_exact"] += 1
                continue
            if hashes["near"] in near_seen:
                counters["drop_dup_near"] += 1
                continue
            exact_seen.add(hashes["exact"])
            near_seen.add(hashes["near"])
            rows.append(
                {
                    "src": src,
                    "tgt": tgt,
                    "title": page["title"],
                    "pageid": int(page["pageid"]) if page["pageid"].isdigit() else 0,
                    "revid": int(page["revid"]) if page["revid"].isdigit() else 0,
                }
            )
            counters["kept"] += 1
            counters["kept_letters"] += letters
            counters["kept_marked_letters"] += rec["marked"]
            if "\u05bd" in tgt:
                counters["kept_rows_with_meteg"] += 1
            if _SOF_PASUQ in tgt:
                counters["kept_sof_pasuq_rows"] += 1
            kept_in_page += 1
        if kept_in_page:
            counters["pages_with_kept"] += 1
            suffix_pages[title_suffix(page["title"])] += 1
            suffix_rows[title_suffix(page["title"])] += kept_in_page
        if pages_seen % 20000 == 0:
            log(f"[mine] pages={pages_seen} kept={counters['kept']} t={time.time() - t0:.0f}s")

    shards, sums = _write_shards(out_dir, rows, n_shards)
    manifest = {
        "corpus_id": CORPUS_PREFIX,
        "task": "diacritization",
        "language": "he",
        "status": "candidate — owner sign-off required before any training use",
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source": {
            "site": "he.wikisource.org",
            "dump_url": DUMP_URL,
            "snapshot": SNAPSHOT,
            "size_bytes": dump_meta["size_bytes"],
            "sha1": dump_meta["sha1"],
            "sha256": dump_meta["sha256"],
            "md5": dump_meta["md5"],
            "last_modified": dump_meta["last_modified"],
            "license": LICENSE,
            "license_url": LICENSE_URL,
            "license_text": LICENSE_TEXT,
            "attribution": ATTRIBUTION,
        },
        "policy": {
            "unit": "sentence",
            "min_letters": min_letters,
            "voc_frac": voc_frac,
            "min_heb_frac": min_heb_frac,
            "voc_frac_definition": (
                "share of Hebrew letters (U+05D0-U+05EA) carrying >= 1 niqqud "
                "mark (U+05B0-U+05BD, U+05BF, U+05C1, U+05C2, U+05C7); "
                "cantillation U+0591-U+05AF excluded from the target and count"
            ),
            "skeleton": (
                "src = tgt stripped of the 18-char HEB_MARKS set "
                "(incl. maqaf U+05BE; qamats qatan U+05C7 kept) — the crown "
                "eval_heb_clean_subset.py convention"
            ),
            "dedupe": (
                "exact (normalized src + NFC tgt) then near (src letter stream "
                "+ pointed letter/mark stream ignoring meteg U+05BD)"
            ),
            "skip_suffixes": sorted(skip_suffixes),
            "contamination": (
                "visible-input normalized key + 40-char windows (stride 20) "
                "vs hebrew-v4/test.jsonl and the pinned Nakdimon gold"
            ),
            "row_fields": ["src", "tgt", "title", "pageid", "revid"],
        },
        "counts": {
            "pages_seen": pages_seen,
            "ns0_pages": counters["ns0_pages"],
            "redirects": counters["redirects"],
            "suffix_skipped": counters["suffix_skipped"],
            "ns0_no_pointed": counters["ns0_no_pointed"],
            "ns0_cleaned": counters["ns0_cleaned"],
            "pages_with_kept": counters["pages_with_kept"],
            "sentences": counters["sentences"],
            "drop_leftover_markup": counters["drop_leftover_markup"],
            "drop_min_letters": counters["drop_min_letters"],
            "drop_voc_frac": counters["drop_voc_frac"],
            "drop_heb_frac": counters["drop_heb_frac"],
            "drop_contam_exact": counters["drop_contam_exact"],
            "drop_contam_window": counters["drop_contam_window"],
            "drop_dup_exact": counters["drop_dup_exact"],
            "drop_dup_near": counters["drop_dup_near"],
            "kept": counters["kept"],
            "kept_letters": counters["kept_letters"],
            "kept_marked_letters": counters["kept_marked_letters"],
            "kept_rows_with_meteg": counters["kept_rows_with_meteg"],
            "kept_sof_pasuq_rows": counters["kept_sof_pasuq_rows"],
            "canto_marks_stripped": counters["rows_canto_stripped_marks"],
            "ns_counts": dict(ns_counts.most_common(12)),
            "suffixes_pages": suffix_pages.most_common(30),
            "suffixes_rows": suffix_rows.most_common(30),
        },
        "contamination": {
            "crown_test": {**crown_idx.stats(), **crown_meta},
            "nakdimon_gold": {**gold_idx.stats(), **gold_meta},
            "merged": contam.stats(),
        },
        "shards": shards,
        "totals": {"rows": counters["kept"], "shards": len(shards)},
    }
    manifest_blob = json.dumps(manifest, ensure_ascii=False, indent=1).encode("utf-8")
    (out_dir / "manifest.json").write_bytes(manifest_blob)
    manifest_sha = hashlib.sha256(manifest_blob).hexdigest()
    sums += f"{manifest_sha}  manifest.json\n"
    (out_dir / "SHA256SUMS.txt").write_text(sums, encoding="utf-8")
    (out_dir / "DONE").write_text(f"ok {manifest_sha}\n", encoding="utf-8")
    log(
        f"[mine] done rows={counters['kept']} shards={len(shards)} "
        f"manifest_sha256={manifest_sha} elapsed={time.time() - t0:.0f}s"
    )
    return manifest


# --- CLI ----------------------------------------------------------------------


def _add_common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--dump-dir", default="/tmp/hebws")
    p.add_argument("--dump-url", default=DUMP_URL)
    p.add_argument("--dump-sha1", default=DUMP_SHA1)
    p.add_argument("--dump-sha256", default=DUMP_SHA256)
    p.add_argument("--crown-test", required=True)
    p.add_argument("--nakdimon-gold", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument(
        "--skip-suffixes",
        default="",
        help="comma-separated title suffixes to skip (e.g. 'טעמים')",
    )


def _parse_suffixes(raw: str) -> frozenset[str]:
    return frozenset(s.strip() for s in raw.split(",") if s.strip())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    sub = ap.add_subparsers(dest="mode", required=True)
    sp = sub.add_parser("probe", help="threshold sweep + diagnostics (counts only)")
    _add_common(sp)
    sp.add_argument("--sample", type=int, default=40)
    sm = sub.add_parser("mine", help="write shards + manifest + SHA256SUMS")
    _add_common(sm)
    sm.add_argument("--voc-frac", type=float, default=0.55)
    sm.add_argument("--min-letters", type=int, default=20)
    sm.add_argument("--min-heb-frac", type=float, default=0.5)
    sm.add_argument("--shards", type=int, default=8)
    args = ap.parse_args(argv)

    dump_path, _meta = ensure_dump(
        Path(args.dump_dir), args.dump_url, args.dump_sha1, args.dump_sha256
    )
    crown_src, crown_tgt, crown_meta = load_crown_test(Path(args.crown_test))
    gold_texts, gold_meta = load_nakdimon_gold(Path(args.nakdimon_gold))
    log(
        f"loaded crown_test rows={len(crown_src)} sha256={crown_meta['sha256'][:12]}…; "
        f"nakdimon_gold docs={gold_meta['docs']} "
        f"manifest={gold_meta['manifest_sha256'][:12]}…"
    )

    skip_suffixes = _parse_suffixes(args.skip_suffixes)
    if args.mode == "probe":
        probe_sweep(
            dump_path,
            crown_src,
            crown_tgt,
            gold_texts,
            Path(args.out_dir),
            args.sample,
            skip_suffixes=skip_suffixes,
        )
        return 0

    manifest = mine_dump(
        dump_path,
        crown_src,
        gold_texts,
        crown_meta,
        gold_meta,
        Path(args.out_dir),
        voc_frac=args.voc_frac,
        min_letters=args.min_letters,
        min_heb_frac=args.min_heb_frac,
        n_shards=args.shards,
        skip_suffixes=skip_suffixes,
    )
    log(f"manifest totals: {json.dumps(manifest['totals'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
