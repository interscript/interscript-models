"""Canonical artifact naming: the index entry and release asset name
come from the zip's metadata, never the local staging path."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

pytest.importorskip("yaml")

from publish_model import canonical_filename, entry_block, release_notes  # noqa: E402


def test_filename_from_metadata() -> None:
    meta = {"id": "ara-vocalized-layerdrop-1.0", "precision": "int4"}
    assert canonical_filename(meta) == "ara-vocalized-layerdrop-1.0-int4.zip"


def test_staging_path_cannot_leak() -> None:
    # a /tmp staging name like ld-int4.zip must never become the
    # published filename — the runtime resolver matches volume files
    # by the canonical pattern
    meta = {"id": "ara-vocalized-layerdrop-1.0", "precision": "fp32"}
    assert canonical_filename(meta) != "ld-fp32.zip"


def _meta(parity: dict) -> dict:
    return {"task": "diacritization", "source_script": "Hebr", "target": "Hebr",
            "precision": "int8", "metrics": [], "parity": parity, "license": "BSD-3-Clause"}


def test_index_entry_echoes_recorded_parity_limit() -> None:
    # the he fold's gate v2 recorded a 3.5pp limit; the index entry must
    # carry it, or its 2.96pp delta reads as a breach of the 2.0pp default
    import yaml  # noqa: PLC0415

    meta = _meta({"samples": 600, "cer_delta": 2.9621, "cer_delta_limit_pp": 3.5})
    block = entry_block("multi-vocalized-base-1.0", meta, "x.zip", "ab" * 32, 1,
                        [Path("x.zip")], "interscript/interscript-models",
                        "multi-vocalized-base-1.0")
    assert yaml.safe_load(block)["multi-vocalized-base-1.0"]["parity"] == {
        "samples": 600, "cer_delta": 2.9621, "cer_delta_limit_pp": 3.5}


def test_index_entry_omits_absent_parity_limit() -> None:
    import yaml  # noqa: PLC0415

    meta = _meta({"samples": 600, "cer_delta": 0.0348})
    block = entry_block("m-1.0", meta, "x.zip", "ab" * 32, 1,
                        [Path("x.zip")], "interscript/interscript-models", "m-1.0")
    assert "cer_delta_limit_pp" not in block
    assert yaml.safe_load(block)["m-1.0"]["parity"] == {"samples": 600, "cer_delta": 0.0348}


def _full_meta(parity: dict) -> dict:
    return {"id": "m-1.0", "task": "diacritization", "source_script": "Arab", "target": "Arab",
            "tokenizer": "bytes", "opset": 14, "decoder": "kv", "precision": "int8",
            "license": "BSD-3-Clause", "trained_from": "google/byt5-small", "metrics": [],
            "parity": parity}


def test_release_notes_carry_the_attribution_block() -> None:
    # a licensed-lineage model must keep its Schedule D block across a
    # republish: the notes are regenerated from this template every time
    meta = _full_meta({"samples": 600, "cer_delta": 0.0348})
    block = "## Attribution (Schedule D)\n\nLinguistic resources provided by CLE.\n"
    notes = release_notes("m-1.0", meta, "m-1.0-int8.zip", 10, "ab" * 32,
                          [Path("m-1.0-int8.zip")], attribution=block)
    assert notes.rstrip().endswith("Linguistic resources provided by CLE.")
    plain = release_notes("m-1.0", meta, "m-1.0-int8.zip", 10, "ab" * 32, [Path("m-1.0-int8.zip")])
    assert "Schedule D" not in plain
    assert "from secryst import" not in plain  # dead brand name in the usage snippet
