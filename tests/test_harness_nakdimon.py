"""Unit tests for the Nakdimon Hebrew protocol harness (`src/harness/nakdimon.py`).

All Hebrew strings here are hand-built dummy forms (generic letters plus
niqqud marks); no corpus text is used. The optional golden test at the
bottom asserts exact reproduction of Nakdimon's pinned
`spec/golden/metrics_v2.json` values on the repository's own system
predictions — it runs only when `NAKDIMON_CHECKOUT` points at a nakdimon
checkout at the pinned commit (offline-safe otherwise).
"""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import harness.nakdimon as N  # noqa: E402

SHIN = "\u05e9"
LAMED = "\u05dc"
VAV = "\u05d5"
FINAL_MEM = "\u05dd"
BET = "\u05d1"
GIMEL = "\u05d2"
ALEF = "\u05d0"

WORD_SHALOM = SHIN + "\u05c1\u05b8" + LAMED + VAV + "\u05b9" + FINAL_MEM  # שָׁלוֹם


def _item(letter: str, *, niqqud: str = "", dagesh: str = "", sin: str = "") -> N.HebrewItem:
    return N.HebrewItem(
        letter=letter, normalized=letter, dagesh=dagesh, sin=sin, niqqud=niqqud
    )


# --- decomposition -----------------------------------------------------------


def test_decompose_is_order_tolerant() -> None:
    # NFC order (niqqud then dagesh) vs legacy order (dagesh then niqqud).
    nfc = BET + "\u05b0\u05bc"
    legacy = BET + "\u05bc\u05b0"
    assert N.decompose(nfc) == N.decompose(legacy)
    assert N.decompose(nfc) == [N.HebrewItem(BET, BET, "\u05bc", "", "\u05b0")]


def test_decompose_assigns_each_channel() -> None:
    item = N.decompose(SHIN + "\u05c1\u05b8")[0]
    assert item == N.HebrewItem(SHIN, SHIN, N.RAFE, "\u05c1", "\u05b8")


def test_decompose_defaults_rafe_only_where_channel_applies() -> None:
    # bet: dagesh + niqqud channels apply; shin/sin does not.
    bet = N.decompose(BET)[0]
    assert bet.dagesh == N.RAFE and bet.niqqud == N.RAFE and bet.sin == ""
    # final mem: no channel applies in the reference spec.
    mem = N.decompose(FINAL_MEM)[0]
    assert mem.dagesh == "" and mem.niqqud == "" and mem.sin == ""


def test_decompose_vav_shuruk_reassignment() -> None:
    # vav + dagesh with no other niqqud is the shuruk vowel.
    item = N.decompose(VAV + "\u05bc")[0]
    assert item.dagesh == N.RAFE and item.niqqud == N.DAGESH
    # vav + dagesh + explicit holam keeps the dagesh channel.
    item = N.decompose(VAV + "\u05bc\u05b9")[0]
    assert item.dagesh == N.DAGESH and item.niqqud == N.HOLAM


def test_decompose_folds_holam_haser_and_keeps_reference_qamats_qatan_semantics() -> None:
    # U+05BA (holam haser for vav) is inside the reference niqqud range
    # (05B0..05BB) and folds to holam.
    assert N.decompose(ALEF + "\u05ba")[0].niqqud == N.HOLAM
    assert N.decompose(ALEF + "\u05ba", fold=False)[0].niqqud == "\u05ba"
    # U+05C7 (qamats qatan) is outside that range: the reference parser
    # leaves it as its own item rather than a niqqud mark. Ported verbatim
    # (the Nakdimon test gold contains no U+05C7).
    items = N.decompose(ALEF + "\u05c7")
    assert len(items) == 2 and items[1].letter == "\u05c7"
    assert items[0].niqqud == N.RAFE


# --- tokens and vocalization -------------------------------------------------


def test_token_is_hebrew_needs_more_than_one_letter() -> None:
    assert not N.Token((_item(ALEF),)).is_hebrew()
    assert N.Token((_item(ALEF), _item(BET))).is_hebrew()


def test_tokenize_splits_on_whitespace_and_hyphen() -> None:
    tokens = N.tokenize(N.decompose(f"{ALEF}{BET}-{ALEF}{GIMEL} {ALEF}{BET}"))
    assert [len(t.items) for t in tokens] == [2, 2, 2]
    assert tokens[0].items[0].letter == ALEF and tokens[0].items[1].letter == BET
    assert tokens[1].items[0].letter == ALEF and tokens[1].items[1].letter == GIMEL


@pytest.mark.parametrize(
    ("niqqud_in", "niqqud_out"),
    [
        ("\u05b8", "\u05b7"),  # qamats -> patah
        ("\u05b7", "\u05b7"),  # patah -> patah
        ("\u05b2", "\u05b7"),  # hataf-patah -> patah
        ("\u05b9", "\u05b9"),  # holam -> holam
        ("\u05b3", "\u05b9"),  # hataf-qamats -> holam
        ("\u05bc", "\u05bb"),  # shuruk -> kubutz
        ("\u05bb", "\u05bb"),  # kubutz -> kubutz
        ("\u05b5", "\u05b6"),  # tsere -> segol
        ("\u05b6", "\u05b6"),  # segol -> segol
        ("\u05b1", "\u05b6"),  # hataf-segol -> segol
        ("\u05b0", ""),        # shva -> ''
        ("\u05bf", ""),        # rafe -> ''
    ],
)
def test_vocalize_niqqud_collapse_table(niqqud_in: str, niqqud_out: str) -> None:
    token = N.Token((_item(ALEF, niqqud=niqqud_in),))
    assert N.vocalize(token).items[0].niqqud == niqqud_out


def test_vocalize_dagesh_only_survives_on_beged_kefet() -> None:
    kept = N.Token((_item(BET, dagesh=N.DAGESH),))
    assert N.vocalize(kept).items[0].dagesh == N.DAGESH
    dropped = N.Token((_item(GIMEL, dagesh=N.DAGESH),))
    assert N.vocalize(dropped).items[0].dagesh == ""


def test_vocalize_keeps_sin_dot() -> None:
    token = N.Token((_item(SHIN, sin="\u05c2"),))
    assert N.vocalize(token).items[0].sin == "\u05c2"


# --- scoring -----------------------------------------------------------------


def test_score_texts_perfect_is_one() -> None:
    gold = f"{WORD_SHALOM} {WORD_SHALOM}"
    assert N.score_texts(gold, gold) == {"dec": 1.0, "cha": 1.0, "wor": 1.0, "voc": 1.0}


def test_score_texts_vowel_class_equivalence_is_voc_only() -> None:
    # gold שָׁלוֹם vs pred שַׁלוֹם (qamats -> patah on the shin).
    gold = WORD_SHALOM
    pred = SHIN + "\u05c1\u05b7" + LAMED + VAV + "\u05b9" + FINAL_MEM
    got = N.score_texts(pred, gold)
    assert got["cha"] == pytest.approx(2 / 3)  # ש differs; ל, ו equal; ם unscored
    assert got["dec"] == pytest.approx(6 / 7)  # niqqud 2/3, dagesh 3/3, sin 1/1
    assert got["wor"] == 0.0
    assert got["voc"] == 1.0  # patah and qamats share the vowel class


def test_score_texts_truncates_to_shorter_sequence() -> None:
    # an extra trailing prediction token does not change the paired prefix
    got = N.score_texts(f"{WORD_SHALOM} {WORD_SHALOM}", WORD_SHALOM)
    assert got == {"dec": 1.0, "cha": 1.0, "wor": 1.0, "voc": 1.0}
    # an empty prediction scores zero, never an error
    assert N.score_texts("", WORD_SHALOM) == {"dec": 0.0, "cha": 0.0, "wor": 0.0, "voc": 0.0}


def test_score_texts_stripped_prediction_scores_badly() -> None:
    got = N.score_texts(N.strip_marks(WORD_SHALOM), WORD_SHALOM)
    assert got["wor"] == 0.0 and got["voc"] == 0.0
    assert got["dec"] < 1.0 and got["cha"] < 1.0


def test_macro_average_is_mean_within_source_then_over_sources() -> None:
    def m(v: float) -> dict[str, float]:
        return {"dec": v, "cha": v, "wor": v, "voc": v}

    got = N.macro_average(
        [
            ("a", m(1.0)),
            ("a", m(0.0)),
            ("b", m(0.5)),
            ("b", m(0.5)),
        ]
    )
    assert got == {"dec": 0.5, "cha": 0.5, "wor": 0.5, "voc": 0.5}
    # a source with two docs at 1.0 outweighs a source with one doc at 0.0
    got = N.macro_average([("a", m(1.0)), ("a", m(1.0)), ("b", m(0.0))])
    assert got["wor"] == pytest.approx(0.5)


# --- skeleton, windows, stitching, gold tree ---------------------------------


def test_strip_marks_removes_the_house_mark_set() -> None:
    assert N.strip_marks(WORD_SHALOM) == f"{SHIN}{LAMED}{VAV}{FINAL_MEM}"
    # maqaf and meteg are in the house mark set too
    assert N.strip_marks(f"{ALEF}\u05bd\u05be{BET}") == f"{ALEF}{BET}"


def test_split_windows_respects_byte_budget_and_drops_nothing() -> None:
    text = " ".join([WORD_SHALOM] * 8)
    windows = N.split_windows(text, 30)
    assert len(windows) > 1
    for window in windows:
        assert len(window.encode("utf-8")) <= 30
    assert " ".join(windows).split() == text.split()


def test_stitch_windows_rebuilds_original_separators() -> None:
    gold = f"{WORD_SHALOM}  {WORD_SHALOM}\n{WORD_SHALOM}"
    preds = [f"{WORD_SHALOM}  {WORD_SHALOM}", WORD_SHALOM]
    assert N.stitch_windows(preds, gold) == gold


def test_manifest_digest_is_sha256_of_sorted_listing(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    (tmp_path / "a" / "1.txt").write_text("אב", encoding="utf-8")
    (tmp_path / "b" / "1.txt").write_text("גד", encoding="utf-8")
    h1 = hashlib.sha256("אב".encode()).hexdigest()
    h2 = hashlib.sha256("גד".encode()).hexdigest()
    expect = hashlib.sha256(f"a/1.txt {h1}\nb/1.txt {h2}\n".encode()).hexdigest()
    assert N.manifest_digest(tmp_path) == expect
    docs = N.load_gold(tmp_path)
    assert [(d.source, d.name) for d in docs] == [("a", "1.txt"), ("b", "1.txt")]


# --- optional golden reproduction against the pinned Nakdimon golden ---------

NAKDIMON_GOLDEN = {
    "Nakdimon": {
        "dec": 0.9790628342899595,
        "cha": 0.9636746316145768,
        "wor": 0.8974731741913072,
        "voc": 0.9164495430623575,
    },
    "Dicta": {
        "dec": 0.9795193786524674,
        "cha": 0.9677044941748085,
        "wor": 0.9410953945185913,
        "voc": 0.949218202145259,
    },
}


@pytest.mark.skipif(
    not os.environ.get("NAKDIMON_CHECKOUT"),
    reason="set NAKDIMON_CHECKOUT to a nakdimon checkout at the pinned commit",
)
def test_reproduces_nakdimon_golden_metrics() -> None:
    """Our port must reproduce Nakdimon's pinned metrics_v2.json on the
    repository's own system predictions (exact to 1e-9)."""
    root = Path(os.environ["NAKDIMON_CHECKOUT"]) / "tests" / "new" / "expected"
    assert N.manifest_digest(root) == N.GOLD_MANIFEST_SHA256
    for system, expected in NAKDIMON_GOLDEN.items():
        scored = []
        for doc in N.load_gold(root):
            pred = (root.parent / system / doc.source / doc.name).read_text(encoding="utf-8")
            scored.append((doc.source, N.score_texts(pred, doc.text)))
        got = N.macro_average(scored)
        for key, value in expected.items():
            assert got[key] == pytest.approx(value, abs=1e-9), (system, key, got[key])
