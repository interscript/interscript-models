"""Persian two-model router prototype — synthetic rows only (no corpus text).

Covers the frozen router (`scripts/fas_router.py`) and the pure helpers
of the WO585 fit/evaluation script (`scripts/wo585_fas_router_analyze_hf.py`).
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import fas_router as fr  # noqa: E402
import wo585_fas_router_analyze_hf as an  # noqa: E402


def _sigmoid(z: float) -> float:
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    ez = math.exp(z)
    return ez / (1.0 + ez)


def _feats(text: str, poetry_cues: frozenset[str] = frozenset(),
           docs_cues: frozenset[str] = frozenset(),
           logodds: dict[str, float] | None = None) -> dict[str, float]:
    values = an.extract_all(text, poetry_cues, docs_cues, logodds)
    return dict(zip(an.ALL_FEATURES, values, strict=True))


# ---------------------------------------------------------------------------
# Frozen router module
# ---------------------------------------------------------------------------


def test_router_model_shape() -> None:
    assert fr.FEATURE_NAMES[0] == "bias"
    assert len(fr.WEIGHTS) == len(fr.FEATURE_NAMES)
    assert len(fr.MEAN) == len(fr.SCALE) == len(fr.FEATURE_NAMES) - 1
    assert all(s > 0 for s in fr.SCALE)
    assert 0.0 < fr.THRESHOLD < 1.0
    assert fr.VARIANT in an.VARIANTS
    assert an.VARIANTS[fr.VARIANT] == fr.FEATURE_NAMES


def test_router_score_matches_manual_formula() -> None:
    samples = [
        "یک جمله آزمایشی کوتاه",
        "این یک جمله خبری آزمایشی با نقطه است.",
        "",
        "   ",
        "خط اول\nخط دوم",
        "متن آزمایشی، با ویرگول و «نقل قول»!",
        "abc 123",
    ]
    for text in samples:
        x = fr.extract_features(text)
        assert len(x) == len(fr.FEATURE_NAMES)
        assert x[0] == 1.0
        z = fr.WEIGHTS[0]
        for j in range(1, len(fr.FEATURE_NAMES)):
            z += fr.WEIGHTS[j] * (x[j] - fr.MEAN[j - 1]) / fr.SCALE[j - 1]
        expected = _sigmoid(z)
        got = fr.score(text)
        assert abs(got - expected) < 1e-12
        assert 0.0 <= got <= 1.0
        # default route = owner-approved default-crown policy (t=0.98)
        assert fr.route(text) == (
            "poetry" if expected >= fr.POLICIES["default-crown"].threshold
            else "crown"
        )
        # recorded alternative = original prototype threshold (t=0.5)
        assert fr.route(text, policy="pooled-optimal") == (
            "poetry" if expected >= fr.THRESHOLD else "crown"
        )


def test_router_deterministic_and_repeatable() -> None:
    text = "دل من در هوای توست"
    assert fr.route(text) == fr.route(text)
    assert fr.score(text) == fr.score(text)
    assert fr.route("  " + text + "  ") == fr.route(text)
    assert fr.route(text) == fr.route(text, policy="default-crown")
    assert fr.route(text) == fr.route(text, policy=fr.POLICIES["default-crown"])


def test_router_handles_empty_and_whitespace() -> None:
    for text in ("", "   ", "\n", "\t  \n"):
        assert 0.0 <= fr.score(text) <= 1.0
        assert fr.route(text) in ("crown", "poetry")
        assert fr.route(text, policy="pooled-optimal") in ("crown", "poetry")


def test_router_validate_threshold_edge() -> None:
    assert fr.route("نمونه") == (
        "poetry"
        if fr.score("نمونه") >= fr.POLICIES["default-crown"].threshold
        else "crown"
    )
    assert fr.route("نمونه", policy="pooled-optimal") == (
        "poetry" if fr.score("نمونه") >= fr.THRESHOLD else "crown"
    )


# ---------------------------------------------------------------------------
# Owner-approved routing policy (issue #585, 2027-01-01)
# ---------------------------------------------------------------------------


def test_policy_registry_and_owner_decision() -> None:
    assert fr.DEFAULT_POLICY == "default-crown"
    assert set(fr.POLICIES) == {"default-crown", "pooled-optimal"}
    default = fr.get_policy()
    assert default is fr.POLICIES["default-crown"]
    assert default.name == "default-crown"
    assert default.threshold == 0.98
    pooled = fr.get_policy("pooled-optimal")
    assert pooled.threshold == 0.5
    # legacy THRESHOLD constant is the pooled-optimal operating point
    assert fr.THRESHOLD == pooled.threshold == 0.5
    assert default.threshold > pooled.threshold
    # owner decision recorded, prototype status (no release/version)
    assert fr.POLICY_RECORD["issue"] == "585"
    assert fr.POLICY_RECORD["default_policy"] == "default-crown"
    assert fr.POLICY_RECORD["owner_decision"]["date"] == "2027-01-01"
    assert "PROTOTYPE" in fr.POLICY_RECORD["status"]
    assert "no release" in fr.POLICY_RECORD["status"]
    assert fr.POLICY_RECORD["owner_decision"]["alternative_recorded"] == (
        "pooled-optimal"
    )
    with pytest.raises(KeyError):
        fr.get_policy("nonexistent")
    with pytest.raises(KeyError):
        fr.route("نمونه", policy="nonexistent")


def test_policy_operating_point_numbers() -> None:
    """The recorded operating points are the WO585 sweep numbers of record."""
    default = fr.POLICIES["default-crown"].evidence
    assert default["poetry"]["rows"] == 3497
    assert default["poetry"]["cer_row_mean"] == 0.19501
    assert default["poetry"]["routed_to_poetry_rows"] == 2447
    assert default["poetry"]["routed_to_poetry_rate"] == 0.699743
    assert default["docs_clean"]["rows"] == 7621
    assert default["docs_clean"]["cer_row_mean"] == 0.006841
    assert default["docs_clean"]["routed_to_poetry_rows"] == 11
    assert default["docs_clean"]["routed_to_poetry_rate"] == 0.001443
    pooled_pt = default["pooled_poetry_plus_docs_clean"]
    assert pooled_pt["rows"] == 11118
    assert pooled_pt["cer_row_mean"] == 0.066027
    assert pooled_pt["oracle_gain_captured"] == 0.670134
    assert round(pooled_pt["oracle_gain_captured"] * 100, 1) == 67.0

    pooled = fr.POLICIES["pooled-optimal"].evidence
    assert pooled["poetry"]["rows"] == 3497
    assert pooled["poetry"]["cer_row_mean"] == 0.156969
    assert pooled["poetry"]["routed_to_poetry_rows"] == 3309
    assert pooled["poetry"]["routed_to_poetry_rate"] == 0.94624
    assert pooled["docs_clean"]["rows"] == 7621
    assert pooled["docs_clean"]["cer_row_mean"] == 0.011038
    assert pooled["docs_clean"]["routed_to_poetry_rows"] == 177
    assert pooled["docs_clean"]["routed_to_poetry_rate"] == 0.023225
    pooled_all = pooled["pooled_poetry_plus_docs_clean"]
    assert pooled_all["rows"] == 11118
    assert pooled_all["cer_row_mean"] == 0.056938
    assert pooled_all["oracle_gain_captured"] == 0.860749
    assert round(pooled_all["oracle_gain_captured"] * 100, 1) == 86.1

    # the asymmetric policy's point: docs clean held near the crown floor
    # (crown-only 0.6527%) while the pooled-optimal threshold doubles it
    assert default["docs_clean"]["cer_row_mean"] < 0.007
    assert pooled["docs_clean"]["cer_row_mean"] > (
        default["docs_clean"]["cer_row_mean"] * 1.5
    )
    # and the cost: poetry/ pooled capture lower than pooled-optimal
    assert default["poetry"]["cer_row_mean"] > pooled["poetry"]["cer_row_mean"]
    assert pool_capture(default) < pool_capture(pooled)


def pool_capture(evidence: dict) -> float:
    return evidence["pooled_poetry_plus_docs_clean"]["oracle_gain_captured"]


def test_policy_routing_synthetic_decisions() -> None:
    # synthetic phrases only (no corpus text); scores are frozen by the
    # committed router model + lexicon.
    high = "دل من در هوای توست"        # score 0.991636 >= 0.98
    mid = "دل من در هوای تو است"       # score 0.973620 in [0.5, 0.98)
    low = "دلم در هوای خانه است"       # score 0.207605 < 0.5

    s_high, s_mid, s_low = fr.score(high), fr.score(mid), fr.score(low)
    assert s_high >= 0.98
    assert 0.5 <= s_mid < 0.98
    assert s_low < 0.5

    # default policy (default-crown, t=0.98)
    assert fr.route(high) == "poetry"
    assert fr.route(mid) == "crown"
    assert fr.route(low) == "crown"
    # recorded alternative (pooled-optimal, t=0.5)
    assert fr.route(high, policy="pooled-optimal") == "poetry"
    assert fr.route(mid, policy="pooled-optimal") == "poetry"
    assert fr.route(low, policy="pooled-optimal") == "crown"
    # batch routing agrees with single-text routing
    texts = [high, mid, low]
    assert fr.route_batch(texts) == [fr.route(t) for t in texts]
    assert fr.route_batch(texts, "pooled-optimal") == [
        fr.route(t, "pooled-optimal") for t in texts
    ]


def test_policy_custom_threshold_boundary() -> None:
    text = "دل من در هوای تو است"
    s = fr.score(text)
    # route() requires a named policy or RouterPolicy, not a bare float
    with pytest.raises(KeyError):
        fr.route(text, policy=s)
    just_below = fr.RouterPolicy(
        name="custom", threshold=s + 1e-9, kind="test", summary="", why="",
        evidence={},
    )
    just_above_eq = fr.RouterPolicy(
        name="custom", threshold=s, kind="test", summary="", why="",
        evidence={},
    )
    assert fr.route(text, policy=just_below) == "crown"
    assert fr.route(text, policy=just_above_eq) == "poetry"  # score >= threshold
    decision = fr.evaluate_decision(text, "default-crown")
    assert decision == {
        "policy": "default-crown", "threshold": 0.98,
        "score": round(s, 6), "route": "crown",
    }
    decision_alt = fr.evaluate_decision(text, "pooled-optimal")
    assert decision_alt["policy"] == "pooled-optimal"
    assert decision_alt["threshold"] == 0.5
    assert decision_alt["route"] == "poetry"


def test_policy_cli_decisions_and_list(capsys) -> None:
    rc = fr.main(["دل من در هوای توست", "دل من در هوای تو است"])
    assert rc == 0
    lines = [json.loads(x) for x in capsys.readouterr().out.splitlines()]
    assert [ln["route"] for ln in lines] == ["poetry", "crown"]
    assert all(ln["policy"] == "default-crown" for ln in lines)
    assert all(ln["threshold"] == 0.98 for ln in lines)

    rc = fr.main(["--policy", "pooled-optimal", "دل من در هوای تو است"])
    assert rc == 0
    lines = [json.loads(x) for x in capsys.readouterr().out.splitlines()]
    assert lines[0]["route"] == "poetry"
    assert lines[0]["policy"] == "pooled-optimal"

    rc = fr.main(["--list-policies"])
    assert rc == 0
    listed = json.loads(capsys.readouterr().out)
    assert {p["name"] for p in listed} == {"default-crown", "pooled-optimal"}
    assert [p["threshold"] for p in listed if p["name"] == "default-crown"] == [0.98]


# ---------------------------------------------------------------------------
# Feature extraction and lexicon
# ---------------------------------------------------------------------------


def test_extract_all_structural_features() -> None:
    vals = _feats("الف، ب")
    assert vals["bias"] == 1.0
    assert vals["ends_dot"] == 0.0
    assert vals["has_dot"] == 0.0
    assert vals["ends_terminal"] == 0.0
    assert vals["has_comma"] == 1.0
    assert vals["has_question"] == 0.0
    assert vals["has_exclaim"] == 0.0
    assert vals["has_quote"] == 0.0
    assert vals["has_newline"] == 0.0
    assert vals["len_le_25"] == 1.0
    assert vals["len_le_90"] == 1.0
    assert vals["words_le_5"] == 1.0

    vals = _feats("سلام!")
    assert vals["has_exclaim"] == 1.0
    assert vals["ends_terminal"] == 1.0

    vals = _feats("پایان.")
    assert vals["ends_dot"] == 1.0
    assert vals["has_dot"] == 1.0
    assert vals["ends_terminal"] == 1.0

    vals = _feats("سطر\nبعد")
    assert vals["has_newline"] == 1.0

    vals = _feats("«نقل»")
    assert vals["has_quote"] == 1.0

    vals = _feats("چرا؟")
    assert vals["has_question"] == 1.0

    long_text = " ".join(["کلمه"] * 20)
    vals = _feats(long_text)
    assert vals["len_le_25"] == 0.0
    assert vals["len_le_60"] == 0.0
    assert vals["len_le_90"] == 0.0
    assert vals["words_le_12"] == 0.0


def test_extract_all_ortho_features() -> None:
    vals = _feats("مدرسةأجمل")
    assert vals["has_teh_marbuta"] == 1.0
    assert vals["has_alef_hamza"] == 1.0
    assert vals["has_yeh_arabic"] == 0.0
    assert vals["has_keheh_arabic"] == 0.0
    vals = _feats("می\u200cرود")
    assert vals["has_zwnj"] == 1.0
    vals = _feats("كتاب")
    assert vals["has_keheh_arabic"] == 1.0
    vals = _feats("ھ")
    assert vals["has_heh_doachashmee"] == 1.0


def test_extract_all_lexicon_fractions() -> None:
    poetry_cues = frozenset({"آلفا"})
    docs_cues = frozenset({"بتا"})
    vals = _feats("آلفا بتا گاما", poetry_cues, docs_cues)
    assert abs(vals["cue_poetry_frac"] - 1 / 3) < 1e-12
    assert abs(vals["cue_docs_frac"] - 1 / 3) < 1e-12
    assert abs(vals["cue_diff"]) < 1e-12
    vals = _feats("", poetry_cues, docs_cues)
    assert vals["cue_poetry_frac"] == 0.0
    assert vals["cue_docs_frac"] == 0.0


def test_build_logodds_lexicon_synthetic() -> None:
    docs = ["alpha alpha beta"] * 100
    poetry = ["gamma gamma delta"] * 100
    weights, poetry_cues, docs_cues = an.build_logodds_lexicon(docs, poetry)
    assert weights["gamma"] > 0
    assert weights["delta"] > 0
    assert weights["alpha"] < 0
    assert weights["beta"] < 0
    assert all(-4.0 <= w <= 4.0 for w in weights.values())
    # cue lists use count >= 200: alpha (200) / gamma (200) only
    assert poetry_cues == ["gamma"]
    assert docs_cues == ["alpha"]
    # deterministic
    assert an.build_logodds_lexicon(docs, poetry) == (
        weights, poetry_cues, docs_cues)


def test_nb_feature_values() -> None:
    logodds = {"a": 3.0, "b": -3.0, "c": 0.4}
    vals = an.nb_feature_values(["a", "b", "c"], logodds)
    assert len(vals) == len(an.NB_FEATURES)
    assert abs(vals[0] - 0.4 / math.sqrt(3)) < 1e-12  # nb_sum_norm
    assert abs(vals[1] - 0.4 / 3) < 1e-12             # nb_mean
    assert vals[2] == 1 / 3                            # pos > 0.5
    assert vals[3] == 1 / 3                            # neg < -0.5
    assert vals[4] == -3.0                             # min
    assert vals[5] == 3.0                              # max
    assert vals[6] == 0.0                              # strong diff
    assert an.nb_feature_values([], logodds) == [0.0] * len(an.NB_FEATURES)
    assert an.nb_feature_values(["unknown"], logodds) == [
        0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    vals = _feats("a b c", logodds=logodds)
    assert abs(vals["nb_mean"] - 0.4 / 3) < 1e-12
    assert vals["nb_max"] == 3.0


def test_router_lexicon_artifact() -> None:
    assert fr.VARIANT == "nb_full"
    assert len(fr.LEXICON_WEIGHTS) == 14045
    assert all(-4.0 <= w <= 4.0 for w in fr.LEXICON_WEIGHTS.values())
    assert len(fr.POETRY_CUES) == 64
    assert len(fr.DOCS_CUES) == 64
    # spot checks: a classical cue is poetry-positive, a modern cue negative
    assert fr.LEXICON_WEIGHTS["الله"] > 0
    assert fr.LEXICON_WEIGHTS["استفاده"] < 0


def test_router_predict_synthetic_model() -> None:
    zero_model = {
        "features": ["bias", "ends_dot"],
        "standardization": {"mean": [0.0], "scale": [1.0]},
        "weights": [0.0, 0.0],
        "threshold": 0.5,
    }
    # sigmoid(0) == 0.5 >= threshold -> poetry for every row
    rules = an.router_predict(zero_model, ["الف", "ب."], frozenset(), frozenset())
    assert rules == [True, True]

    pos_model = {
        "features": ["bias", "ends_dot"],
        "standardization": {"mean": [0.0], "scale": [1.0]},
        "weights": [-5.0, 5.0],
        "threshold": 0.5,
    }
    rules = an.router_predict(pos_model, ["الف", "ب."], frozenset(), frozenset())
    assert rules == [False, True]


# ---------------------------------------------------------------------------
# Audit normalization / overlap helpers
# ---------------------------------------------------------------------------


def test_normalize_row_strips_fas_marks_and_nfc() -> None:
    key, letter = an.normalize_row("کِتَاب  اُستاد")
    assert key == "کتاب استاد"
    assert letter == "کتاب استاد"
    # hamza/maddah carriers U+0653-U+0655 are kept (eval src retains them)
    assert "أ" in an.normalize_row("أحمد")[0]
    assert "\u0654" in an.normalize_row("مُؤ\u0654")[0]
    # NFC composition
    assert an.normalize_row("cafe\u0301")[0] == "café"
    # non-letter/digit runs collapse to one space in the letter stream
    key, letter = an.normalize_row("ab!!!cd 42")
    assert key == "ab!!!cd 42"
    assert letter == "ab cd"


def test_windows_of() -> None:
    assert an.windows_of("x" * 39) == ()
    assert set(an.windows_of("x" * 40)) == {"x" * 40}
    text = "".join(chr(ord("a") + i % 26) for i in range(80))
    assert set(an.windows_of(text)) == {text[0:40], text[20:60], text[40:80]}
    letter = an.normalize_row("a" * 20 + "!" * 20 + "b" * 20)[1]
    assert set(an.windows_of(letter)) == {"a" * 20 + " " + "b" * 19}


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
        encoding="utf-8",
    )


def test_overlap_subset_counts_and_indices(tmp_path: Path) -> None:
    w40 = "w" * 40
    eval_rows = [
        ("hello world", "t"),
        (w40 + "X", "t"),
        ("free distinct", "t"),
        ("hello world", "t"),
    ]
    train = tmp_path / "train.jsonl"
    _write_jsonl(train, [
        {"src": "hello world", "tgt": "x"},
        {"src": w40, "tgt": "x"},
        {"src": "unrelated train row", "tgt": "x"},
    ])
    res = an.overlap_subset(eval_rows, [train], 3)
    assert res["rows"] == 4
    assert res["train_rows"] == 3
    assert res["exact_hit_rows"] == 2
    assert res["exact_hit_indices"] == [0, 3]
    assert res["window_hit_rows"] == 1
    assert res["window_hit_indices"] == [1]
    assert res["overlap_free_rows"] == 1
    assert res["overlap_free_indices"] == [2]

    with pytest.raises(SystemExit):
        an.overlap_subset(eval_rows, [train], 4)


# ---------------------------------------------------------------------------
# Selection metrics
# ---------------------------------------------------------------------------


def _synthetic_metrics() -> dict[str, list[float]]:
    return {
        "cer_crown": [0.2, 0.4, 0.1],
        "cer_poetry": [0.1, 0.5, 0.1],
        "exact_crown": [0.0, 0.0, 1.0],
        "exact_poetry": [0.0, 0.0, 1.0],
    }


def test_evaluate_selection_oracle_and_router() -> None:
    m = _synthetic_metrics()
    res = an.evaluate_selection(m, [0, 1, 2], [True, False, True])
    assert res["rows"] == 3
    assert res["crown_only"]["cer_row_mean"] == round((0.2 + 0.4 + 0.1) / 3, 6)
    assert res["poetry_only"]["cer_row_mean"] == round((0.1 + 0.5 + 0.1) / 3, 6)
    # oracle: min per row = 0.1, 0.4, 0.1
    assert res["oracle_row_best"]["cer_row_mean"] == round(0.6 / 3, 6)
    assert res["oracle_row_best"]["poetry_better_rows"] == 1
    assert res["oracle_row_best"]["crown_better_rows"] == 1
    assert res["oracle_row_best"]["ties"] == 1
    # router chosen [poetry, crown, poetry] -> 0.1, 0.4, 0.1
    assert res["router"]["cer_row_mean"] == round(0.6 / 3, 6)
    assert res["router"]["routed_to_poetry_rows"] == 2
    assert res["router"]["best_model_match_rate"] == 1.0
    assert res["router"]["confusion_vs_oracle"] == {
        "poetry_chosen_poetry_better": 1,
        "poetry_chosen_crown_better": 0,
        "crown_chosen_crown_better": 1,
        "crown_chosen_poetry_better": 0,
        "tie_rows_excluded": 1,
    }


def test_evaluate_selection_misroutes_and_capture() -> None:
    m = _synthetic_metrics()
    # router chooses crown everywhere: row0 wrong (0.2 vs 0.1), row1 right (0.4),
    # row2 tie right (0.1)
    res = an.evaluate_selection(m, [0, 1, 2], [False, False, False])
    assert res["router"]["cer_row_mean"] == round(0.7 / 3, 6)
    assert res["router"]["routed_to_poetry_rows"] == 0
    assert res["router"]["confusion_vs_oracle"] == {
        "poetry_chosen_poetry_better": 0,
        "poetry_chosen_crown_better": 0,
        "crown_chosen_crown_better": 1,
        "crown_chosen_poetry_better": 1,
        "tie_rows_excluded": 1,
    }
    gain = res["router"]["oracle_gain_cer"]
    assert gain == round((0.7 - 0.6) / 3, 6)
    # routing no better than crown-only -> zero gain captured
    assert res["router"]["gain_vs_crown_cer"] == 0.0
    assert res["router"]["oracle_gain_captured"] == 0.0


def test_fit_variant_deterministic_and_learns_sign() -> None:
    names = ["bias", "ends_dot"]
    docs = [[1.0, 0.0]] * 20
    poetry = [[1.0, 1.0]] * 20
    m1 = an.fit_variant(names, docs, poetry)
    m2 = an.fit_variant(names, docs, poetry)
    assert m1 == m2
    assert m1["weights"][1] > 0  # ends_dot pushes toward poetry
    assert m1["fit"]["heldout_rows"] == 4
    assert m1["fit"]["heldout_acc"] == 1.0
