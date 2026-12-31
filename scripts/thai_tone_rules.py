#!/usr/bin/env python3
"""Deterministic Thai tone-rule evaluator (WO82).

Implements the standard Thai tone rules — consonant class (mid /
high / low) x syllable type (live / dead; dead short vs dead long)
x tone mark (none / mai ek / mai tho / mai tri / mai chattawa) ->
tone (mid / low / falling / high / rising) — plus the parsing helpers
needed to apply the rule to an (orthographic syllable, phonemic
syllable) pair.

Pure Python, no dependencies, no corpus data.

Conventions
-----------
- A PURE TONE token is a whitespace-split phonemic token whose
  codepoints are all Chao tone letters U+02E5..U+02E9 (the convention
  of scripts/eval_thai_tone.py). The five canonical Thai tone tokens
  map to tone names: mid ˧ (U+02E7), low ˨˩ (U+02E8 U+02E9),
  falling ˥˩ (U+02E5 U+02E9), high ˦˥ (U+02E6 U+02E5), rising
  ˩˩˦ (U+02E9 U+02E9 U+02E6).
- Phonemic syllables are dot-separated segments of the phonemic
  string; each segment's tone group is its pure-tone tokens, and its
  body is every other token.
- Syllable type and vowel length come from the GOLD PHONEMIC syllable
  body (what the pronunciation actually is): open long vowel (incl.
  a diphthong written with the non-syllabic glide a̯) or a sonorant
  coda (n ŋ m j w) is LIVE; a stop coda (t̚ k̚ p̚), a glottal coda
  (ʔ), or an open short vowel is DEAD. A glide diphthong counts as
  long unless it closes with a glottal stop.
- Consonant class and tone mark — the two facts a phonemic
  transcription does not carry — come from the ORTHOGRAPHIC syllable:
  the class of the first Thai consonant in it (so leading ห resolves
  as high class and leading อ as mid class), and the tone mark
  present in it.
- Standard table: no mark: live mid/high/low -> mid/rising/mid;
  dead long -> low/low/falling; dead short -> low/low/high.
  mai ek -> low/low/falling; mai tho -> falling/falling/high;
  mai tri -> high (all classes); mai chattawa -> rising (all classes).
  Low-class + mai tri / mai chattawa does not occur in native words;
  loanword spellings follow the mark (high / rising).
"""

from __future__ import annotations

from typing import NamedTuple

TONE_LO = 0x02E5
TONE_HI = 0x02E9

TONE_NAMES = ("mid", "low", "falling", "high", "rising")
TONE_CHAO = {
    "mid": "\u02e7",
    "low": "\u02e8\u02e9",
    "falling": "\u02e5\u02e9",
    "high": "\u02e6\u02e5",
    "rising": "\u02e9\u02e9\u02e6",
}
CHAO_TONE = {chao: name for name, chao in TONE_CHAO.items()}

MID_CONSONANTS = "กจฎฏดตบปอ"
HIGH_CONSONANTS = "ขฃฉฐถผฝศษสห"
LOW_CONSONANTS = "คฅฆงชซฌญฑฒณทธนพฟภมยรลวฬฮ"

CONSONANT_CLASS: dict[str, str] = (
    dict.fromkeys(MID_CONSONANTS, "mid")
    | dict.fromkeys(HIGH_CONSONANTS, "high")
    | dict.fromkeys(LOW_CONSONANTS, "low")
)
assert len(MID_CONSONANTS) == 9 and len(HIGH_CONSONANTS) == 11
assert len(LOW_CONSONANTS) == 24 and len(CONSONANT_CLASS) == 44

# Standard Thai consonant -> onset phoneme (pythainlp thai-g2p / IPA
# convention: ʔ is the glottal onset of อ). Used only to verify that an
# orthographic syllable and a phonemic syllable are the same syllable.
CONSONANT_IPA: dict[str, str] = {
    "ก": "k", "ข": "kʰ", "ฃ": "kʰ", "ค": "kʰ", "ฅ": "kʰ", "ฆ": "kʰ",
    "ง": "ŋ", "จ": "tɕ", "ฉ": "tɕʰ", "ช": "tɕʰ", "ซ": "s", "ฌ": "tɕʰ",
    "ญ": "j", "ฎ": "d", "ฏ": "t", "ฐ": "tʰ", "ฑ": "tʰ", "ฒ": "tʰ",
    "ณ": "n", "ด": "d", "ต": "t", "ถ": "tʰ", "ท": "tʰ", "ธ": "tʰ",
    "น": "n", "บ": "b", "ป": "p", "ผ": "pʰ", "ฝ": "f", "พ": "pʰ",
    "ฟ": "f", "ภ": "pʰ", "ม": "m", "ย": "j", "ร": "r", "ล": "l",
    "ว": "w", "ศ": "s", "ษ": "s", "ส": "s", "ห": "h", "ฬ": "l",
    "อ": "ʔ", "ฮ": "h",
}
LOW_SONORANTS = frozenset("งญนยณมรลวฬ")
LOW_SONORANT_IPA = {c: CONSONANT_IPA[c] for c in LOW_SONORANTS}
CLUSTER_SECOND = frozenset("รลว")
PHINTHU = "\u0e3a"

TONE_MARKS: dict[str, str] = {
    "\u0e48": "ek",
    "\u0e49": "tho",
    "\u0e4a": "tri",
    "\u0e4b": "chattawa",
}

MARK_RULES: dict[str, dict[str, str]] = {
    "ek": {"mid": "low", "high": "low", "low": "falling"},
    "tho": {"mid": "falling", "high": "falling", "low": "high"},
    "tri": {"mid": "high", "high": "high", "low": "high"},
    "chattawa": {"mid": "rising", "high": "rising", "low": "rising"},
}
LIVE_NO_MARK = {"mid": "mid", "high": "rising", "low": "mid"}
DEAD_LONG_NO_MARK = {"mid": "low", "high": "low", "low": "falling"}
DEAD_SHORT_NO_MARK = {"mid": "low", "high": "low", "low": "high"}

SHORT_VOWELS = frozenset("aiɯueɛoɔɤ")
LONG_VOWELS = frozenset(v + "\u02d0" for v in SHORT_VOWELS)
GLIDE_VOWEL = "a\u032f"  # non-syllabic a (diphthong off-glide)
SONORANT_CODAS = frozenset("nŋmjw")
STOP_CODAS = frozenset({"t\u031a", "k\u031a", "p\u031a"})
GLOTTAL = frozenset("ʔ")


class PhonemicShape(NamedTuple):
    onset: str
    live: bool
    vowel_length: str  # "short" | "long"
    coda_type: str  # "open" | "sonorant" | "stop" | "glottal"


class OrthographicShape(NamedTuple):
    consonant_class: str
    tone_mark: str | None
    expected_onset: str


def is_tone_codepoint(ch: str) -> bool:
    return TONE_LO <= ord(ch) <= TONE_HI


def is_pure_tone_token(token: str) -> bool:
    return bool(token) and all(is_tone_codepoint(c) for c in token)


def compute_tone(
    consonant_class: str,
    tone_mark: str | None,
    live: bool,
    vowel_length: str,
) -> str:
    """Standard Thai tone rule: class x mark x syllable type -> tone."""
    if consonant_class not in ("mid", "high", "low"):
        raise ValueError(f"unknown consonant class: {consonant_class!r}")
    if tone_mark not in (None, *MARK_RULES):
        raise ValueError(f"unknown tone mark: {tone_mark!r}")
    if vowel_length not in ("short", "long"):
        raise ValueError(f"unknown vowel length: {vowel_length!r}")
    if tone_mark is not None:
        return MARK_RULES[tone_mark][consonant_class]
    if live:
        return LIVE_NO_MARK[consonant_class]
    if vowel_length == "long":
        return DEAD_LONG_NO_MARK[consonant_class]
    return DEAD_SHORT_NO_MARK[consonant_class]


def analyze_phonemic_body(body: list[str]) -> tuple[PhonemicShape | None, str | None]:
    """Classify a phonemic syllable body (non-tone tokens).

    Returns (shape, None) or (None, error) with error one of
    "mixed_tone_token", "no_vowel", "multi_nucleus", "multi_long_vowel",
    "unknown_coda".
    """
    if any(is_tone_codepoint(c) for token in body for c in token):
        return None, "mixed_tone_token"
    vowel_indexes = [
        i for i, token in enumerate(body)
        if token in SHORT_VOWELS or token in LONG_VOWELS
    ]
    if not vowel_indexes:
        return None, "no_vowel"
    first = vowel_indexes[0]
    onset = "".join(body[:first])
    i = first
    nucleus: list[str] = []
    while i < len(body) and (
        body[i] in SHORT_VOWELS
        or body[i] in LONG_VOWELS
        or body[i] == GLIDE_VOWEL
    ):
        nucleus.append(body[i])
        i += 1
    coda = body[i:]
    if any(token in SHORT_VOWELS or token in LONG_VOWELS for token in coda):
        return None, "multi_nucleus"
    if not coda:
        coda_type = "open"
    elif all(token in GLOTTAL for token in coda):
        coda_type = "glottal"
    elif all(token in SONORANT_CODAS for token in coda):
        coda_type = "sonorant"
    elif all(token in STOP_CODAS for token in coda):
        coda_type = "stop"
    else:
        return None, "unknown_coda"
    long_count = sum(1 for token in nucleus if token in LONG_VOWELS)
    if long_count > 1:
        return None, "multi_long_vowel"
    has_glide = GLIDE_VOWEL in nucleus
    if coda_type == "glottal":
        vowel_length, live = "short", False
    elif coda_type == "stop":
        vowel_length = "long" if (long_count or has_glide) else "short"
        live = False
    elif coda_type == "sonorant":
        vowel_length = "long" if (long_count or has_glide) else "short"
        live = True
    else:  # open
        if long_count or has_glide:
            vowel_length, live = "long", True
        else:
            vowel_length, live = "short", False
    return PhonemicShape(onset, live, vowel_length, coda_type), None


def analyze_orthographic_syllable(
    syllable: str,
) -> tuple[OrthographicShape | None, str | None]:
    """Read consonant class, tone mark, and expected onset phoneme from
    a Thai orthographic syllable (original spelling or a pronunciation
    spelling such as pythainlp's w2p output with หฺ cluster marks).

    Returns (shape, None) or (None, error) with error one of
    "no_consonant_class", "multi_mark".
    """
    consonants = [ch for ch in syllable if ch in CONSONANT_CLASS]
    if not consonants:
        return None, "no_consonant_class"
    marks = [TONE_MARKS[ch] for ch in syllable if ch in TONE_MARKS]
    if len(marks) > 1:
        return None, "multi_mark"
    first = consonants[0]
    second = consonants[1] if len(consonants) > 1 else None
    if second is not None and first in ("ห", "อ") and second in LOW_SONORANTS:
        # อักษรนำ: leading ห / อ is silent; the low sonorant is the
        # onset, but the class is the leading consonant's (high / mid).
        expected = LOW_SONORANT_IPA[second]
    elif second is not None and (PHINTHU in syllable or second in CLUSTER_SECOND):
        expected = CONSONANT_IPA[first] + CONSONANT_IPA[second]
    else:
        expected = CONSONANT_IPA[first]
    return OrthographicShape(CONSONANT_CLASS[first], marks[0] if marks else None,
                             expected), None


def onset_compatible(expected: str, actual: str) -> bool:
    """True iff the phonemic onset string can be the orthographic initial."""
    if expected == "ʔ":
        return actual in ("ʔ", "")
    return expected == actual


def parse_phonemic_syllables(
    phonemic: str,
) -> list[tuple[list[str], list[str], str | None]]:
    """Split a phonemic string into (body, tones, anomaly) per
    dot-separated syllable. A trailing dot does not create a syllable;
    anomaly is "empty" (segment with no body tokens), "leading_tone"
    (a pure-tone token before any body token in its segment), or None."""
    segments: list[list[str]] = [[]]
    for token in phonemic.split():
        if token == ".":
            segments.append([])
        else:
            segments[-1].append(token)
    if segments and not segments[-1]:
        segments = segments[:-1]
    out: list[tuple[list[str], list[str], str | None]] = []
    for segment in segments:
        body: list[str] = []
        tones: list[str] = []
        seen_body = False
        anomaly: str | None = None
        for token in segment:
            if is_pure_tone_token(token):
                tones.append(token)
                if not seen_body:
                    anomaly = "leading_tone"
            else:
                seen_body = True
                body.append(token)
        if not body:
            anomaly = "empty"
        out.append((body, tones, anomaly))
    return out
