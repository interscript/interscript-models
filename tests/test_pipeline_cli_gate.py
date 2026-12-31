"""B8 dry-run gaps (#591): `isxml gate` forwards conformance vectors and a
registry baseline to the gate registry, so the verb can pass on a complete
recipe and the regression gate actually compares against best-known numbers.

The shipped `fas-dia` + `fas-diac` pair is the worked example from
docs/contributing-language.md; the metrics/parity inputs below are
schema-shape fixtures, not measurements.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pipeline.cli import main
from pipeline.gates import load_registry_baseline

REPO = Path(__file__).parent.parent
RECIPES = REPO / "recipes"
CORPORA = REPO / "corpora"
VECTORS = REPO / "conformance" / "fas-diac-base-vectors.json"


def _inputs(tmp_path: Path, cer: float = 0.0052) -> tuple[Path, Path]:
    metrics = tmp_path / "metrics.json"
    parity = tmp_path / "parity.json"
    metrics.write_text(json.dumps({"cer": cer}), encoding="utf-8")
    parity.write_text(
        json.dumps(
            {
                "ort_single_cer": 0.0052,
                "single_vs_batched_agree": 1.0,
                "agree_bf16_ort": 1.0,
            }
        ),
        encoding="utf-8",
    )
    return metrics, parity


def _gate(metrics: Path, parity: Path, *extra: str) -> list[str]:
    return [
        "gate",
        "fas-diac",
        "--metrics",
        str(metrics),
        "--parity",
        str(parity),
        "--recipes",
        str(RECIPES),
        "--corpora",
        str(CORPORA),
        *extra,
    ]


def test_gate_with_conformance_vectors_passes(tmp_path: Path, capsys) -> None:
    metrics, parity = _inputs(tmp_path)
    rc = main(_gate(metrics, parity, "--conformance", str(VECTORS)))
    out = capsys.readouterr().out
    assert rc == 0
    assert "PASS conformance: 11 vectors, single-row-greedy" in out


def test_gate_without_conformance_still_fails_loudly(
    tmp_path: Path, capsys
) -> None:
    metrics, parity = _inputs(tmp_path)
    rc = main(_gate(metrics, parity))
    out = capsys.readouterr().out
    assert rc == 1
    assert "FAIL conformance: no conformance vectors file" in out


def test_gate_missing_conformance_file_fails(tmp_path: Path, capsys) -> None:
    metrics, parity = _inputs(tmp_path)
    rc = main(
        _gate(metrics, parity, "--conformance", str(tmp_path / "absent.json"))
    )
    out = capsys.readouterr().out
    assert rc == 1
    assert "FAIL conformance: vectors file missing" in out


def test_gate_invalid_conformance_vectors_fail(tmp_path: Path, capsys) -> None:
    metrics, parity = _inputs(tmp_path)
    bad = tmp_path / "bad-vectors.json"
    bad.write_text(
        json.dumps({"model": "fas-diac-base-1.0", "vectors": []}),
        encoding="utf-8",
    )
    rc = main(_gate(metrics, parity, "--conformance", str(bad)))
    out = capsys.readouterr().out
    assert rc == 1
    assert "FAIL conformance:" in out and "single-row-greedy" in out


def test_gate_registry_baseline_map_flags_regression(
    tmp_path: Path, capsys
) -> None:
    metrics, parity = _inputs(tmp_path, cer=0.0052)
    registry = tmp_path / "baseline.yaml"
    registry.write_text(
        "fas-diac:\n  best:\n    cer: 0.001\n", encoding="utf-8"
    )
    rc = main(
        _gate(
            metrics,
            parity,
            "--conformance",
            str(VECTORS),
            "--registry",
            str(registry),
        )
    )
    out = capsys.readouterr().out
    assert rc == 0
    assert "PASS regression: FLAG (owner waives): cer 0.0052 > best-known 0.001" in out


def test_gate_registry_baseline_improvement(tmp_path: Path, capsys) -> None:
    metrics, parity = _inputs(tmp_path, cer=0.0052)
    registry = tmp_path / "baseline.yaml"
    registry.write_text(
        "fas-diac:\n  best:\n    cer: 0.05\n", encoding="utf-8"
    )
    main(_gate(metrics, parity, "--registry", str(registry)))
    out = capsys.readouterr().out
    assert "PASS regression: improves: cer 0.0052 < best-known 0.05" in out


def test_gate_registry_models_index_with_recipe_link(
    tmp_path: Path, capsys
) -> None:
    metrics, parity = _inputs(tmp_path, cer=0.0052)
    registry = tmp_path / "models.yaml"
    registry.write_text(
        "version: 1\n"
        "models:\n"
        "  fas-vocalized-base-1.0:\n"
        "    recipe: fas-diac\n"
        "    metrics:\n"
        "      - {name: cer, value: 0.001}\n",
        encoding="utf-8",
    )
    main(_gate(metrics, parity, "--registry", str(registry)))
    out = capsys.readouterr().out
    assert "FLAG (owner waives): cer 0.0052 > best-known 0.001" in out


def test_gate_bad_registry_is_a_cli_error(tmp_path: Path) -> None:
    metrics, parity = _inputs(tmp_path)
    registry = tmp_path / "bad.yaml"
    registry.write_text("- not a mapping\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="registry:"):
        main(_gate(metrics, parity, "--registry", str(registry)))


def test_load_registry_baseline_shapes() -> None:
    baseline = load_registry_baseline(REPO / "models.yaml")
    assert baseline["khm-phonemic-1.0"]["best"]["cer"] == 24.5
    assert baseline["tha-phonemic-1.0"]["best"]["per"] == 19.29


def test_load_registry_baseline_flat_map(tmp_path: Path) -> None:
    p = tmp_path / "flat.yaml"
    p.write_text("xx-test:\n  cer: 0.01\n  note: ignored\n", encoding="utf-8")
    assert load_registry_baseline(p) == {"xx-test": {"best": {"cer": 0.01}}}


def test_load_registry_baseline_rejects_non_mapping(tmp_path: Path) -> None:
    p = tmp_path / "bad.yaml"
    p.write_text("xx-test: 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="must be a mapping"):
        load_registry_baseline(p)
