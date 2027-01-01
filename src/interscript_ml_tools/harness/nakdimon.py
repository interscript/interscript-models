"""The Nakdimon Hebrew diacritization protocol — published test set and
DEC/CHA/WOR/VOC metrics, in one place.

Protocol source: Gershuni & Pinter (2022), "Restoring Hebrew Diacritics
Without a Dictionary", Findings of NAACL 2022, arXiv 2105.05209, §2.3
(the 110-document, 11-source test set, 20,474 Hebrew tokens) and §4
(the four metrics, document-level macro %). Reference implementation:
https://github.com/elazarg/nakdimon (MIT, © 2022 Elazar Gershuni),
commit 66ec5b615b448f442565bf8b13320ae8565f9c4b —
`packages/nakdimon/src/nakdimon/{hebrew.py,data/hebrew.json}` and
`packages/nakdimon-train/src/nakdimon_train/{metrics,tokens}.py`.

The order-tolerant v2 parser (`spec/golden/metrics_v2.json`) is ported:
marks may follow a base letter in any order, last-wins per channel. It
is NFC-invariant and reproduces the published Table 3 values on the
NFC test tree (Nakdimon 97.91/96.37/89.75/91.64, Dicta
97.95/96.77/94.11/94.92, ..., pinned in `spec/golden/metrics_v2.json`).

Definitions (matching the paper's §4 wording):
- DEC — decision accuracy: pooled over every possible decision — the
  niqqud channel for letters that take niqqud, the dagesh/mappiq channel
  for letters that take dagesh, and the shin/sin dot for shin.
- CHA — character accuracy: characters that end in their intended final
  form (one character can combine two or three decisions).
- WOR — word accuracy: tokens with more than one Hebrew letter that
  carry no mistake.
- VOC — vocalization accuracy: tokens with more than one Hebrew letter
  whose dotting errors do not change pronunciation class (coarse vowel
  classes: shva dropped, dagesh kept only on בכפ, sin/shin dot kept).

Aggregation: mean over documents within each of the 11 sources, then
mean over the 11 sources (the paper's "document-level macro" Table 3).
Items/tokens are zipped positionally and truncated to the shorter
sequence (the reference's `strict=False` semantics — load-bearing for
systems that drop/add items; ported verbatim). OOV variants
(`wor_oov`/`voc_oov`) are NOT ported: they need the majority vocabulary
over the Nakdimon training corpus (`hebrew_diacritized/modern`), which
is not redistributed here.

Gold pin: `tests/new/expected` — 11 sources × 10 documents — from the
MIT-licensed Nakdimon repository at the commit above. Download+
verification: `fetch_gold()` checks the pinned tarball sha256 and the
110-file manifest sha256; supply a local checkout with `--gold-dir`.
"""

from __future__ import annotations

import hashlib
import io
import re
import tarfile
import unicodedata
import urllib.request
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

NAKDIMON_COMMIT = "66ec5b615b448f442565bf8b13320ae8565f9c4b"
NAKDIMON_REPO = "https://github.com/elazarg/nakdimon"
NAKDIMON_TARBALL_URL = f"https://github.com/elazarg/nakdimon/archive/{NAKDIMON_COMMIT}.tar.gz"
NAKDIMON_TARBALL_SHA256 = "f4927de3a9ad31ba9eec624dd39b54fc24854bbb0f9c3d717150e19a546e9de4"
NAKDIMON_LICENSE = "MIT (Copyright 2022, Elazar Gershuni)"
GOLD_TREE = "tests/new/expected"
GOLD_MANIFEST_SHA256 = "b22197032471054e31923e359eb2f3a5a7406ab851a5a2f19e5e0ab68a1f61d9"
GOLD_DOCS = 110
GOLD_SOURCES = 11
REFERENCE_GOLDEN = "spec/golden/metrics_v2.json"

# --- Hebrew text layer (port of nakdimon.hebrew on spec/hebrew.json 2.0.0) ---

RAFE = "\u05bf"
DAGESH = "\u05bc"
SHIN_YEMANIT = "\u05c1"
SHIN_SMALIT = "\u05c2"

HEBREW_LO, HEBREW_HI = 0x05D0, 0x05EA
NIQQUD_LO, NIQQUD_HI = 0x05B0, 0x05BB

SHVA = "\u05b0"
REDUCED_SEGOL = "\u05b1"
REDUCED_PATAKH = "\u05b2"
REDUCED_KAMATZ = "\u05b3"
HIRIK = "\u05b4"
TZEIRE = "\u05b5"
SEGOL = "\u05b6"
PATAKH = "\u05b7"
KAMATZ = "\u05b8"
HOLAM = "\u05b9"
HOLAM_HASER = "\u05ba"
KUBUTZ = "\u05bb"
SHURUK = "\u05bc"
QAMATS_QATAN = "\u05c7"

HEBREW_LETTERS = frozenset(chr(c) for c in range(HEBREW_LO, HEBREW_HI + 1))

# spec/hebrew.json "decomposition": which channel applies to which letter
CAN_DAGESH = frozenset(
    "\u05d1\u05d2\u05d3\u05d4\u05d5\u05d6\u05d8\u05d9\u05db\u05dc"
    "\u05de\u05e0\u05e1\u05e4\u05e6\u05e7\u05e9\u05ea\u05da\u05e3"
)
CAN_SIN = frozenset("\u05e9")
CAN_NIQQUD = frozenset(
    "\u05d0\u05d1\u05d2\u05d3\u05d4\u05d5\u05d6\u05d7\u05d8\u05d9\u05db"
    "\u05dc\u05de\u05e0\u05e1\u05e2\u05e4\u05e6\u05e7\u05e8\u05e9\u05ea"
    "\u05da\u05df"
)

# tokens._DAGESH_LETTERS: beged-kefet subset that survives VOC collapsing
_VOC_DAGESH_LETTERS = frozenset("\u05d1\u05db\u05e4")

# The house Hebrew mark set (interscript-train rababa.evaluate._NIQQUD_MARKS
# / nikud_planes): the marks stripped to derive the undotted model input.
NIQQUD_MARKS = frozenset(
    "\u05b0\u05b1\u05b2\u05b3\u05b4\u05b5\u05b6\u05b7\u05b8\u05b9"
    "\u05ba\u05bb\u05bc\u05bf\u05c1\u05c2\u05bd\u05be"
)

# spec/hebrew.json "normalization"
_PASS_THROUGH = frozenset(
    " !\"'(),-.:;?"
    "\u05d0\u05d1\u05d2\u05d3\u05d4\u05d5\u05d6\u05d7\u05d8\u05d9"
    "\u05da\u05db\u05dc\u05dd\u05de\u05df\u05e0\u05e1\u05e2\u05e3"
    "\u05e4\u05e5\u05e6\u05e7\u05e8\u05e9\u05ea"
)
_NORMALIZE_MAP = {
    "\n": " ", "\t": " ", "\u05be": "-", "\u2012": "-", "\u2013": "-",
    "\u2014": "-", "\u2015": "-", "\u2212": "-", "[": "(", "]": ")",
    "\u00b4": "'", "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
    "\u05f4": '"', "\u2026": ",", "\u05f2": "H", "\u05f0": "H", "\u05f1": "H",
}
_FOLD_NIQQUD = {QAMATS_QATAN: KAMATZ, HOLAM_HASER: HOLAM}


@dataclass(frozen=True)
class HebrewItem:
    letter: str
    normalized: str
    dagesh: str
    sin: str
    niqqud: str


def normalize_char(c: str) -> str:
    """Port of nakdimon.hebrew.normalize_char."""
    if c in _PASS_THROUGH:
        return c
    if c in _NORMALIZE_MAP:
        return _NORMALIZE_MAP[c]
    if unicodedata.category(c) == "Nd":
        return "5"
    return "O"


def decompose(dotted: str, *, fold: bool = True) -> list[HebrewItem]:
    """Order-tolerant dotted-text decomposition (nakdimon.hebrew.decompose).

    Combining marks immediately following a Hebrew base letter are consumed
    in ANY order, last-wins per channel; default per channel is RAFE when the
    channel applies to the letter (U+05BF = "applies but deliberately absent")
    and "" when it does not. `fold` collapses qamats qatan -> qamats and
    holam haser for vav -> holam (the reference Document default).
    """
    items: list[HebrewItem] = []
    n = len(dotted)
    i = 0
    while i < n:
        letter = dotted[i]
        i += 1

        dagesh = RAFE if letter in CAN_DAGESH else ""
        sin = RAFE if letter in CAN_SIN else ""
        niqqud = RAFE if letter in CAN_NIQQUD else ""
        normalized = normalize_char(letter)

        if HEBREW_LO <= ord(letter) <= HEBREW_HI:
            while i < n:
                mark = dotted[i]
                if mark == DAGESH:
                    dagesh = mark
                elif mark in (SHIN_YEMANIT, SHIN_SMALIT):
                    sin = mark
                elif mark == RAFE or NIQQUD_LO <= ord(mark) <= NIQQUD_HI:
                    niqqud = mark
                else:
                    break
                i += 1
            # A dagesh on vav with no explicit niqqud is really the shuruk vowel.
            if letter == "\u05d5" and dagesh == DAGESH and niqqud == RAFE:
                dagesh = RAFE
                niqqud = DAGESH

        if fold and niqqud in _FOLD_NIQQUD:
            niqqud = _FOLD_NIQQUD[niqqud]
        items.append(HebrewItem(letter, normalized, dagesh, sin, niqqud))
    return items


def is_hebrew_letter(c: str) -> bool:
    return HEBREW_LO <= ord(c) <= HEBREW_HI


@dataclass(frozen=True)
class Token:
    """A run of items between whitespace or ASCII-hyphen boundaries."""

    items: tuple[HebrewItem, ...]

    def is_hebrew(self) -> bool:
        """True iff the token has more than one Hebrew letter (reference law:
        single letters and punctuation are not scored at word level)."""
        return sum(1 for item in self.items if item.letter in HEBREW_LETTERS) > 1


def tokenize(items: Iterable[HebrewItem]) -> list[Token]:
    """Split on whitespace or ASCII '-' (nakdimon_train.tokens.tokenize)."""
    result: list[Token] = []
    current: list[HebrewItem] = []
    for item in items:
        if item.letter.isspace() or item.letter == "-":
            if current:
                result.append(Token(tuple(current)))
            current = []
        else:
            current.append(item)
    if current:
        result.append(Token(tuple(current)))
    return result


def _vocalize_niqqud(c: str) -> str:
    if c in (KAMATZ, PATAKH, REDUCED_PATAKH):
        return PATAKH
    if c in (HOLAM, REDUCED_KAMATZ):
        return HOLAM
    if c in (SHURUK, KUBUTZ):
        return KUBUTZ
    if c in (TZEIRE, SEGOL, REDUCED_SEGOL):
        return SEGOL
    if c == SHVA:
        return ""
    return c.replace(RAFE, "")


def _vocalize_dagesh(letter: str, dagesh: str) -> str:
    if letter not in _VOC_DAGESH_LETTERS:
        return ""
    return dagesh.replace(RAFE, "")


def _vocalize_item(item: HebrewItem) -> HebrewItem:
    return HebrewItem(
        item.letter,
        item.normalized,
        _vocalize_dagesh(item.letter, item.dagesh),
        item.sin.replace(RAFE, ""),
        _vocalize_niqqud(item.niqqud),
    )


def vocalize(token: Token) -> Token:
    return Token(tuple(_vocalize_item(item) for item in token.items))


def _mean_equal(*pair_iterables: Iterable[tuple]) -> float:
    total = 0
    acc = 0
    for pair_iterable in pair_iterables:
        pairs = list(pair_iterable)
        total += len(pairs)
        acc += sum(x == y for x, y in pairs)
    return acc / total if total else 0.0


def _collapse(text: str) -> str:
    """The reference's document read: strip + collapse all whitespace."""
    return " ".join(text.strip().split())


def score_texts(actual: str, expected: str) -> dict[str, float]:
    """Score one predicted document against its gold document.

    Returns fractions in [0, 1] for dec / cha / wor / voc, computed with the
    published definitions (see module docstring). Whitespace is collapsed on
    both sides first, as the reference's `read_document` does.
    """
    actual_items = decompose(_collapse(actual))
    expected_items = decompose(_collapse(expected))

    pairs = list(zip(actual_items, expected_items, strict=False))
    cha = _mean_equal(
        (x, y)
        for x, y in pairs
        if x.letter in CAN_DAGESH or x.letter in CAN_SIN or x.letter in CAN_NIQQUD
    )
    dec = _mean_equal(
        ((x.niqqud, y.niqqud) for x, y in pairs if x.letter in CAN_NIQQUD),
        ((x.dagesh, y.dagesh) for x, y in pairs if x.letter in CAN_DAGESH),
        ((x.sin, y.sin) for x, y in pairs if x.letter in CAN_SIN),
    )

    actual_tokens = tokenize(actual_items)
    expected_tokens = tokenize(expected_items)
    wor = _mean_equal(
        (x, y) for x, y in zip(actual_tokens, expected_tokens, strict=False) if x.is_hebrew()
    )

    actual_voc = [vocalize(t) for t in actual_tokens]
    expected_voc = [vocalize(t) for t in expected_tokens]
    voc = _mean_equal(
        (x, y) for x, y in zip(actual_voc, expected_voc, strict=False) if x.is_hebrew()
    )
    return {"dec": dec, "cha": cha, "wor": wor, "voc": voc}


@dataclass(frozen=True)
class GoldDoc:
    source: str
    name: str
    text: str


def load_gold(gold_dir: Path | str) -> list[GoldDoc]:
    """Read the 110-document gold tree (`<source>/<n>.txt`, sorted)."""
    root = Path(gold_dir)
    docs: list[GoldDoc] = []
    for source_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        for path in sorted(source_dir.iterdir()):
            if path.is_file() and path.suffix == ".txt":
                docs.append(GoldDoc(source_dir.name, path.name, path.read_text(encoding="utf-8")))
    return docs


def manifest_digest(gold_dir: Path | str) -> str:
    """sha256 of the sorted `<source>/<file> <sha256(text)>\\n` listing."""
    root = Path(gold_dir)
    lines = []
    for path in sorted(p for p in root.rglob("*.txt") if p.is_file()):
        rel = path.relative_to(root).as_posix()
        lines.append(f"{rel} {hashlib.sha256(path.read_bytes()).hexdigest()}\n")
    return hashlib.sha256("".join(lines).encode("utf-8")).hexdigest()


def verify_gold_manifest(gold_dir: Path | str) -> None:
    root = Path(gold_dir)
    docs = load_gold(root)
    if len(docs) != GOLD_DOCS or len({d.source for d in docs}) != GOLD_SOURCES:
        raise ValueError(
            f"gold tree shape: {len(docs)} docs / {len({d.source for d in docs})} sources, "
            f"expected {GOLD_DOCS} / {GOLD_SOURCES}"
        )
    got = manifest_digest(root)
    if got != GOLD_MANIFEST_SHA256:
        raise ValueError(f"gold manifest sha256 mismatch: {got} != {GOLD_MANIFEST_SHA256}")


def fetch_gold(dest_dir: Path | str) -> Path:
    """Download the pinned Nakdimon tarball and extract `tests/new/expected`.

    The tarball sha256 and the extracted 110-file manifest sha256 are both
    checked. An existing verified tree at `dest_dir` is reused.
    """
    dest = Path(dest_dir)
    marker = dest / ".gold-verified"
    if marker.exists():
        verify_gold_manifest(dest)
        return dest
    with urllib.request.urlopen(NAKDIMON_TARBALL_URL) as response:
        blob = response.read()
    got = hashlib.sha256(blob).hexdigest()
    if got != NAKDIMON_TARBALL_SHA256:
        raise ValueError(f"nakdimon tarball sha256 mismatch: {got}")
    prefix = f"nakdimon-{NAKDIMON_COMMIT}/{GOLD_TREE}/"
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tf:
        for member in tf.getmembers():
            if not member.isfile() or not member.name.startswith(prefix):
                continue
            rel = member.name[len(prefix):]
            parts = Path(rel).parts
            if not rel or rel.startswith("/") or ".." in parts:
                continue
            out = dest / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            extracted = tf.extractfile(member)
            if extracted is None:
                continue
            out.write_bytes(extracted.read())
    verify_gold_manifest(dest)
    marker.write_text(
        f"nakdimon {NAKDIMON_COMMIT}\n{NAKDIMON_TARBALL_SHA256}\n{GOLD_MANIFEST_SHA256}\n",
        encoding="utf-8",
    )
    return dest


def strip_marks(text: str) -> str:
    """Undotted skeleton: remove the house Hebrew mark set (NIQQUD_MARKS)."""
    return "".join(c for c in text if c not in NIQQUD_MARKS)


def split_windows(text: str, budget: int) -> list[str]:
    """Split at word boundaries so no window exceeds the utf-8 byte budget."""
    if len(text.encode("utf-8")) <= budget:
        return [text]
    windows: list[str] = []
    current: list[str] = []
    used = 0
    for word in text.split():
        cost = len(word.encode("utf-8")) + 1
        if current and used + cost > budget:
            windows.append(" ".join(current))
            current, used = [], 0
        current.append(word)
        used += cost
    if current:
        windows.append(" ".join(current))
    return windows


def stitch_windows(window_preds: Iterable[str], gold_text: str) -> str:
    """Rejoin predicted windows with the ORIGINAL separators (crown protocol).

    Each predicted word takes the whitespace separator that preceded the
    same-index gold word; extra predicted words default to a single space.
    """
    words = gold_text.split()
    seps = re.findall(r"\s+", gold_text)
    sep_for = {i: (seps[i] if i < len(seps) else "") for i in range(len(words))}
    rebuilt: list[str] = []
    for pred in window_preds:
        for word in pred.split():
            wi = sum(len(part.split()) for part in rebuilt)
            rebuilt.append(word + sep_for.get(wi, " "))
    return "".join(rebuilt)


def macro_average(scored: Iterable[tuple[str, dict[str, float]]]) -> dict[str, float]:
    """Document-level macro %-scale fractions.

    `scored` yields (source, per-doc metric dict). Mean within each source,
    then mean over sources (the paper's Table 3 aggregation).
    """
    by_source: dict[str, list[dict[str, float]]] = defaultdict(list)
    for source, metrics in scored:
        by_source[source].append(metrics)
    keys = ("dec", "cha", "wor", "voc")
    per_source = [
        {k: float(np.mean([d[k] for d in docs])) for k in keys}
        for _source, docs in sorted(by_source.items())
    ]
    return {k: float(np.mean([s[k] for s in per_source])) for k in keys}
