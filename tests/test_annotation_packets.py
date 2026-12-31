"""Tests for the annotation packet generator / merge tooling (WO96, WO98).

All fixtures are synthetic dummy rows -- no real seed corpus text is read
or embedded here.  Merged fixtures are validated with the committed
``scripts/validate_ota_eval_slice.py`` / ``validate_pashto_eval_slice.py``
validators to prove the merge emits the exact gold-slice schema they accept.
"""

from __future__ import annotations

import csv
import hashlib
import importlib
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"

LETTERS = "ابتثجحخدذرزسشصضطظعغفقكلمنهوي"
FATHA = "\u064e"
KASRA = "\u0650"
DAMMA = "\u064f"

DEFAULT_META = {
    "ota": {"era": "late_ottoman", "register": "news"},
    "pashto": {"dialect": "south", "register": "news"},
}

OTA_COLUMNS = [
    "id",
    "src",
    "tgt",
    "era",
    "register",
    "aid_latin_reference",
    "qc_double",
    "reject",
    "notes",
]
PASHTO_COLUMNS = [
    "id",
    "src",
    "tgt",
    "dialect",
    "register",
    "qc_double",
    "reject",
    "notes",
]
OTA_ADJUDICATION_COLUMNS = [
    "id",
    "src",
    "annotator_1",
    "reject_1",
    "tgt_1",
    "era_1",
    "register_1",
    "annotator_2",
    "reject_2",
    "tgt_2",
    "era_2",
    "register_2",
    "reject",
    "tgt",
    "era",
    "register",
    "adjudicator",
    "notes",
]


@pytest.fixture(scope="module")
def kit() -> SimpleNamespace:
    """Import the two tool scripts and the two committed validators."""
    sys.path.insert(0, str(SCRIPTS))
    try:
        core = importlib.import_module("annotation_packets")
        make = importlib.import_module("make_annotation_packets")
        merge = importlib.import_module("merge_annotation_packets")
        ota_validator = importlib.import_module("validate_ota_eval_slice")
        pashto_validator = importlib.import_module("validate_pashto_eval_slice")
    finally:
        sys.path.remove(str(SCRIPTS))
    return SimpleNamespace(
        core=core,
        make=make,
        merge=merge,
        ota_validator=ota_validator,
        pashto_validator=pashto_validator,
    )


# ---------------------------------------------------------------------------
# Synthetic fixtures
# ---------------------------------------------------------------------------


def _synthetic_text(seed: int, length: int) -> str:
    return "".join(LETTERS[(seed + offset) % len(LETTERS)] for offset in range(length))


def _vocalize(src: str, mark: str = FATHA) -> str:
    return "".join(ch + mark if "\u0600" <= ch <= "\u06ff" else ch for ch in src)


def _seed_rows(
    corpus: str,
    lengths: list[int],
    *,
    train_ids: set[str] | None = None,
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for index, length in enumerate(lengths, 1):
        src = _synthetic_text(index, length)
        if corpus == "ota":
            rid = f"ota-{index:04d}"
            split = "train" if train_ids and rid in train_ids else "test"
            rows.append(
                {
                    "id": rid,
                    "src": src,
                    "source": f"UD_Ottoman_Turkish-BOUN {split} syn_{index:04d} (CC BY-SA 4.0)",
                    "ud_sent_id": f"syn_{index:04d}",
                    "latin_reference": f"aid-latin-{index:04d}",
                }
            )
        else:
            rid = f"pus-cv-{index:04d}"
            rows.append(
                {
                    "id": rid,
                    "src": src,
                    "source": "common-voice-pashto (CC0, synthetic fixture)",
                    "cv_sentence_id": f"cv-synthetic-{index:04d}",
                    "cv_up_votes": index % 4,
                }
            )
    return rows


def _write_jsonl(path: Path, rows: list[dict[str, object]]) -> Path:
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
    )
    return path


def _make_seed(
    tmp_path: Path,
    corpus: str,
    *,
    lengths: list[int] | None = None,
    train_ids: set[str] | None = None,
    name: str | None = None,
) -> tuple[Path, list[dict[str, object]]]:
    if lengths is None:
        lengths = [12 + index for index in range(6)]
    rows = _seed_rows(corpus, lengths, train_ids=train_ids)
    path = tmp_path / (name or f"{corpus}-seed.jsonl")
    return _write_jsonl(path, rows), rows


def _seed_by_id(rows: list[dict[str, object]]) -> dict[str, dict[str, object]]:
    return {str(row["id"]): row for row in rows}


def _run_make(
    kit: SimpleNamespace,
    seed_path: Path,
    out_dir: Path,
    corpus: str,
    *,
    annotators: tuple[str, ...] = ("A1", "A2"),
    seed: int = 3,
    qc_fraction: str = "0.1",
    extra: tuple[str, ...] = (),
) -> int:
    argv = [
        "--corpus",
        corpus,
        "--out",
        str(out_dir),
        "--annotators",
        *annotators,
        "--seed",
        str(seed),
        "--qc-fraction",
        qc_fraction,
        "--seed-file",
        str(seed_path),
        *extra,
    ]
    return int(kit.make.main(argv))


def _run_merge(
    kit: SimpleNamespace,
    manifest_dir: Path,
    out_path: Path,
    *,
    packets_dir: Path | None = None,
    adjudications: Path | None = None,
    adjudication_out: Path | None = None,
    report: Path | None = None,
) -> int:
    argv = [
        "--manifest",
        str(manifest_dir / "assignment-manifest.json"),
        "--out",
        str(out_path),
    ]
    if packets_dir is not None:
        argv += ["--packets-dir", str(packets_dir)]
    if adjudications is not None:
        argv += ["--adjudications", str(adjudications)]
    if adjudication_out is not None:
        argv += ["--adjudication-out", str(adjudication_out)]
    if report is not None:
        argv += ["--report", str(report)]
    return int(kit.merge.main(argv))


def _manifest(out_dir: Path) -> dict[str, object]:
    return json.loads((out_dir / "assignment-manifest.json").read_text(encoding="utf-8"))


def _read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        assert reader.fieldnames is not None
        return list(reader.fieldnames), list(reader)


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _complete_packet(
    path: Path,
    seed_by_id: dict[str, dict[str, object]],
    *,
    marker: str = FATHA,
    metadata: dict[str, str] | None = None,
    rejects: set[str] | None = None,
    tgt_overrides: dict[str, str] | None = None,
) -> None:
    fieldnames, rows = _read_csv(path)
    rejects = rejects or set()
    tgt_overrides = tgt_overrides or {}
    for row in rows:
        rid = row["id"]
        if rid in rejects:
            row["reject"] = "true"
            row["tgt"] = ""
            continue
        row["tgt"] = tgt_overrides.get(rid, _vocalize(str(seed_by_id[rid]["src"]), marker))
        for field, value in (metadata or {}).items():
            row[field] = value
    _write_csv(path, fieldnames, rows)


def _read_jsonl(path: Path) -> list[dict[str, object]]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def _make_disagreement_fixture(
    kit: SimpleNamespace, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> tuple[Path, Path, Path, list[str], list[dict[str, str]], dict[str, dict[str, object]]]:
    seed_path, seed_rows = _make_seed(tmp_path, "ota", lengths=[20] * 4)
    out = tmp_path / "packets"
    assert _run_make(kit, seed_path, out, "ota", seed=6, qc_fraction="0.5") == 0
    capsys.readouterr()
    manifest = _manifest(out)
    seed_by_id = _seed_by_id(seed_rows)
    disputed = manifest["qc_ids"][0]
    pair = next(p for p in manifest["qc_pairs"] if p["id"] == disputed)
    for packet in manifest["packets"]:
        overrides = (
            {disputed: _vocalize(str(seed_by_id[disputed]["src"]), DAMMA)}
            if packet["annotator"] == pair["annotator_2"]
            else {}
        )
        _complete_packet(
            out / packet["file"],
            seed_by_id,
            metadata=DEFAULT_META["ota"],
            tgt_overrides=overrides,
        )
    queue_path = tmp_path / "queue.csv"
    slice_path = tmp_path / "gold.jsonl"
    assert _run_merge(kit, out, slice_path, adjudication_out=queue_path) == 2
    capsys.readouterr()
    header, queue_rows = _read_csv(queue_path)
    return out, slice_path, queue_path, header, queue_rows, seed_by_id


# ---------------------------------------------------------------------------
# Generator tests
# ---------------------------------------------------------------------------


def test_generate_ota_packets_manifest_and_layout(kit, tmp_path, capsys):
    train_ids = {f"ota-{index:04d}" for index in range(15, 21)}
    seed_path, rows = _make_seed(tmp_path, "ota", lengths=[20] * 20, train_ids=train_ids)
    out = tmp_path / "packets"
    assert _run_make(kit, seed_path, out, "ota", seed=7) == 0
    capsys.readouterr()

    names = sorted(path.name for path in out.iterdir())
    assert names == [
        ".gitignore",
        "README.md",
        "adjudication-plan.md",
        "assignment-manifest.json",
        "ota-A1.csv",
        "ota-A2.csv",
    ]
    manifest = _manifest(out)
    assert manifest["schema"] == "interscript-annotation-packets/v1"
    assert manifest["corpus"] == "ota"
    assert manifest["seed_sha256"] == hashlib.sha256(seed_path.read_bytes()).hexdigest()
    assert manifest["guidelines_path"] == "docs/annotation/ota-eval-slice-guidelines.md"
    guidelines_path = REPO / manifest["guidelines_path"]
    assert manifest["guidelines_sha256"] == hashlib.sha256(guidelines_path.read_bytes()).hexdigest()
    assert manifest["annotators"] == ["A1", "A2"]
    assert manifest["packet_columns"] == OTA_COLUMNS

    assignment = manifest["assignment"]
    assert assignment["total_rows"] == 20
    assert assignment["qc_rows"] == 2
    assert assignment["random_seed"] == 7
    assert assignment["stratified_by"] == "UD source split (test/train)"
    assert assignment["strata"] == {
        "test": {"rows": 14, "qc_rows": 1},
        "train": {"rows": 6, "qc_rows": 1},
    }

    qc_ids = set(manifest["qc_ids"])
    assert len(qc_ids) == 2
    assert len(manifest["qc_pairs"]) == 2
    packet_ids = {packet["annotator"]: set(packet["row_ids"]) for packet in manifest["packets"]}
    for pair in manifest["qc_pairs"]:
        assert pair["id"] in qc_ids
        assert pair["annotator_1"] != pair["annotator_2"]
        assert pair["id"] in packet_ids[pair["annotator_1"]]
        assert pair["id"] in packet_ids[pair["annotator_2"]]

    coverage: Counter = Counter()
    for packet in manifest["packets"]:
        assert packet["rows"] == len(packet["row_ids"])
        assert packet["primary_rows"] + packet["secondary_rows"] == packet["rows"]
        assert packet["qc_rows"] == sum(1 for rid in packet["row_ids"] if rid in qc_ids)
        assert packet["sha256"] == hashlib.sha256((out / packet["file"]).read_bytes()).hexdigest()
        for rid in packet["row_ids"]:
            coverage[rid] += 1
    expected_ids = {str(row["id"]) for row in rows}
    assert set(coverage) == expected_ids
    for rid in expected_ids:
        assert coverage[rid] == (2 if rid in qc_ids else 1)

    seed_by_id = _seed_by_id(rows)
    for packet in manifest["packets"]:
        fieldnames, packet_rows = _read_csv(out / packet["file"])
        assert fieldnames == OTA_COLUMNS
        assert [row["id"] for row in packet_rows] == packet["row_ids"]
        for record in packet_rows:
            rid = record["id"]
            assert record["src"] == seed_by_id[rid]["src"]
            assert record["tgt"] == ""
            assert record["era"] == ""
            assert record["register"] == ""
            assert record["reject"] == ""
            assert record["notes"] == ""
            assert record["aid_latin_reference"] == seed_by_id[rid]["latin_reference"]
            assert record["qc_double"] == ("true" if rid in qc_ids else "false")

    readme = (out / "README.md").read_text(encoding="utf-8")
    guidelines_text = guidelines_path.read_text(encoding="utf-8")
    assert guidelines_text.rstrip("\n") in readme
    assert "aid_latin_reference" in readme
    assert "readiness-only" in readme.lower()
    plan = (out / "adjudication-plan.md").read_text(encoding="utf-8")
    for rid in qc_ids:
        assert rid in plan
    for pair in manifest["qc_pairs"]:
        assert pair["annotator_1"] in plan and pair["annotator_2"] in plan
    assert (out / ".gitignore").read_text(encoding="utf-8") == "*\n"

    manifest_text = (out / "assignment-manifest.json").read_text(encoding="utf-8")
    for row in rows:
        assert str(row["src"]) not in manifest_text
        assert str(row["latin_reference"]) not in manifest_text
        assert str(row["source"]) not in manifest_text


def test_generate_pashto_packets_layout(kit, tmp_path, capsys):
    lengths = [15 + (index % 20) for index in range(20)]
    seed_path, rows = _make_seed(tmp_path, "pashto", lengths=lengths)
    out = tmp_path / "packets"
    assert _run_make(kit, seed_path, out, "pashto", seed=5) == 0
    capsys.readouterr()

    manifest = _manifest(out)
    assert manifest["corpus"] == "pashto"
    assert manifest["packet_columns"] == PASHTO_COLUMNS
    assert manifest["metadata_fields"] == ["dialect", "register"]
    assert manifest["assignment"]["qc_rows"] == 2
    qc_ids = set(manifest["qc_ids"])
    seed_by_id = _seed_by_id(rows)
    for packet in manifest["packets"]:
        fieldnames, packet_rows = _read_csv(out / packet["file"])
        assert fieldnames == PASHTO_COLUMNS
        assert [row["id"] for row in packet_rows] == packet["row_ids"]
        for record in packet_rows:
            rid = record["id"]
            assert record["src"] == seed_by_id[rid]["src"]
            assert record["tgt"] == ""
            assert record["dialect"] == ""
            assert record["register"] == ""
            assert record["qc_double"] == ("true" if rid in qc_ids else "false")
            assert not any(column.startswith("aid_") for column in record)
    readme = (out / "README.md").read_text(encoding="utf-8")
    guidelines = (REPO / "docs/annotation/pashto-eval-slice-guidelines.md").read_text(
        encoding="utf-8"
    )
    assert guidelines.rstrip("\n") in readme
    assert "aid_" not in readme


def test_generation_is_deterministic_and_seed_changes_qc(kit, tmp_path, capsys):
    seed_path, _ = _make_seed(tmp_path, "ota", lengths=[20] * 20)
    out_a = tmp_path / "a"
    out_b = tmp_path / "b"
    out_c = tmp_path / "c"
    assert _run_make(kit, seed_path, out_a, "ota", seed=11) == 0
    assert _run_make(kit, seed_path, out_b, "ota", seed=11) == 0
    assert _run_make(kit, seed_path, out_c, "ota", seed=12) == 0
    capsys.readouterr()

    names_a = sorted(path.name for path in out_a.iterdir())
    names_b = sorted(path.name for path in out_b.iterdir())
    assert names_a == names_b
    for name in names_a:
        assert (out_a / name).read_bytes() == (out_b / name).read_bytes()
    assert set(_manifest(out_a)["qc_ids"]) != set(_manifest(out_c)["qc_ids"])


def test_qc_sampling_is_stratified(kit, tmp_path, capsys):
    train_ids = {f"ota-{index:04d}" for index in range(16, 21)}
    seed_path, rows = _make_seed(tmp_path, "ota", lengths=[20] * 20, train_ids=train_ids)
    out = tmp_path / "ota"
    assert _run_make(kit, seed_path, out, "ota", seed=1, qc_fraction="0.2") == 0
    capsys.readouterr()
    manifest = _manifest(out)
    assert manifest["assignment"]["strata"] == {
        "test": {"rows": 15, "qc_rows": 3},
        "train": {"rows": 5, "qc_rows": 1},
    }
    assert len(manifest["qc_ids"]) == 4
    seed_by_id = _seed_by_id(rows)
    by_stratum = Counter(
        "train" if " train " in str(seed_by_id[rid]["source"]) else "test"
        for rid in manifest["qc_ids"]
    )
    assert by_stratum == Counter({"test": 3, "train": 1})

    lengths = [20] * 10 + [40] * 6 + [60] * 4
    pus_seed, _ = _make_seed(tmp_path, "pashto", lengths=lengths, name="pus-seed.jsonl")
    pus_out = tmp_path / "pashto"
    assert _run_make(kit, pus_seed, pus_out, "pashto", seed=2, qc_fraction="0.3") == 0
    capsys.readouterr()
    pus_manifest = _manifest(pus_out)
    assert pus_manifest["assignment"]["strata"] == {
        "short": {"rows": 10, "qc_rows": 3},
        "medium": {"rows": 6, "qc_rows": 2},
        "long": {"rows": 4, "qc_rows": 1},
    }
    assert len(pus_manifest["qc_ids"]) == 6


def test_single_annotator_requires_zero_qc_fraction(kit, tmp_path, capsys):
    seed_path, _ = _make_seed(tmp_path, "ota", lengths=[20] * 6)
    out = tmp_path / "packets"
    assert _run_make(kit, seed_path, out, "ota", annotators=("A1",), seed=1) == 1
    captured = capsys.readouterr()
    assert "at least two annotators" in captured.err
    assert not out.exists()

    out_single = tmp_path / "packets-single"
    assert (
        _run_make(kit, seed_path, out_single, "ota", annotators=("A1",), seed=1, qc_fraction="0")
        == 0
    )
    capsys.readouterr()
    manifest = _manifest(out_single)
    assert manifest["annotators"] == ["A1"]
    assert manifest["assignment"]["qc_rows"] == 0
    assert manifest["qc_ids"] == []
    assert manifest["qc_pairs"] == []
    packet = manifest["packets"][0]
    assert packet["rows"] == 6
    assert packet["primary_rows"] == 6
    assert packet["secondary_rows"] == 0
    _fieldnames, packet_rows = _read_csv(out_single / packet["file"])
    assert all(row["qc_double"] == "false" for row in packet_rows)
    plan = (out_single / "adjudication-plan.md").read_text(encoding="utf-8")
    assert "No QC rows" in plan


def test_generator_refuses_nonempty_out_without_force(kit, tmp_path, capsys):
    seed_path, _ = _make_seed(tmp_path, "ota", lengths=[20] * 6)
    out = tmp_path / "packets"
    out.mkdir()
    keep = out / "keep.txt"
    keep.write_text("user file", encoding="utf-8")
    assert _run_make(kit, seed_path, out, "ota", seed=1, qc_fraction="0") == 1
    captured = capsys.readouterr()
    assert "not empty" in captured.err
    assert keep.read_text(encoding="utf-8") == "user file"
    assert not (out / "assignment-manifest.json").exists()

    assert _run_make(kit, seed_path, out, "ota", seed=1, qc_fraction="0", extra=("--force",)) == 0
    capsys.readouterr()
    assert keep.read_text(encoding="utf-8") == "user file"
    assert (out / "assignment-manifest.json").exists()


def _dup_id(rows: list[dict[str, object]]) -> None:
    rows[1]["id"] = rows[0]["id"]


def _dup_src(rows: list[dict[str, object]]) -> None:
    rows[1]["src"] = rows[0]["src"]


def _harakat_src(rows: list[dict[str, object]]) -> None:
    rows[0]["src"] = str(rows[0]["src"]) + FATHA


def _drop_source(rows: list[dict[str, object]]) -> None:
    rows[0].pop("source")


@pytest.mark.parametrize(
    ("mutate", "expected"),
    [
        (_dup_id, "duplicate seed id"),
        (_dup_src, "duplicate seed src"),
        (_harakat_src, "carries harakat"),
        (_drop_source, "missing/empty seed fields"),
    ],
)
def test_generator_rejects_invalid_seed(kit, tmp_path, capsys, mutate, expected):
    rows = _seed_rows("ota", [20] * 3)
    mutate(rows)
    seed_path = _write_jsonl(tmp_path / "seed.jsonl", rows)
    out = tmp_path / "packets"
    assert _run_make(kit, seed_path, out, "ota", seed=1) == 1
    captured = capsys.readouterr()
    assert expected in captured.err
    assert not out.exists()
    for row in rows:
        assert str(row.get("src", "")) not in captured.err


# ---------------------------------------------------------------------------
# Merge tests
# ---------------------------------------------------------------------------


def test_merge_ota_happy_path(kit, tmp_path, capsys):
    seed_path, seed_rows = _make_seed(tmp_path, "ota", lengths=[20] * 6, train_ids={"ota-0006"})
    out = tmp_path / "packets"
    assert _run_make(kit, seed_path, out, "ota", seed=3, qc_fraction="0.1") == 0
    capsys.readouterr()
    manifest = _manifest(out)
    assert manifest["assignment"]["qc_rows"] == 1
    seed_by_id = _seed_by_id(seed_rows)
    for packet in manifest["packets"]:
        _complete_packet(out / packet["file"], seed_by_id, metadata=DEFAULT_META["ota"])

    slice_path = tmp_path / "ota-gold.jsonl"
    report_path = tmp_path / "report.json"
    assert _run_merge(kit, out, slice_path, report=report_path) == 0
    capsys.readouterr()
    assert kit.ota_validator.validate(slice_path) == 0

    merged = _read_jsonl(slice_path)
    assert [row["id"] for row in merged] == [row["id"] for row in seed_rows]
    qc_id = manifest["qc_ids"][0]
    pair = manifest["qc_pairs"][0]
    for row in merged:
        rid = str(row["id"])
        assert row["src"] == seed_by_id[rid]["src"]
        assert row["tgt"] == _vocalize(str(seed_by_id[rid]["src"]))
        assert row["era"] == "late_ottoman"
        assert row["register"] == "news"
        assert row["source"] == seed_by_id[rid]["source"]
        assert row["latin_reference"] == seed_by_id[rid]["latin_reference"]
        assert row["notes"] == ""
        if rid == qc_id:
            assert row["annotator"] == f"{pair['annotator_1']}+{pair['annotator_2']}"
        else:
            assert row["annotator"] in {"A1", "A2"}

    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["status"] == "ok"
    assert report["qc"] == {
        "rows": 1,
        "agree": 1,
        "both_rejected": 0,
        "disagree": 0,
        "agreement_rate": 1.0,
        "agreement_metric": "(agree + both_rejected) / qc_rows",
    }
    assert report["adjudication"] == {
        "queue_rows": 0,
        "resolved": 0,
        "accepted": 0,
        "rejected": 0,
        "pending": 0,
    }
    assert report["rejected"] == {
        "non_qc": 0,
        "qc_both": 0,
        "adjudicated": 0,
        "total": 0,
    }
    assert report["slice"]["rows"] == 6
    assert report["slice"]["split"] == {
        "era": {"late_ottoman": 6},
        "register": {"news": 6},
    }
    assert report["slice"]["harakat_marks"] > 0
    for packet in manifest["packets"]:
        received = next(
            item for item in report["packets"] if item["annotator"] == packet["annotator"]
        )
        assert received["sha256"] == hashlib.sha256((out / packet["file"]).read_bytes()).hexdigest()
        assert received["sha256"] != packet["sha256"]

    manifest_text = (out / "assignment-manifest.json").read_text(encoding="utf-8")
    report_text = report_path.read_text(encoding="utf-8")
    for row in seed_rows:
        for value in (str(row["src"]), _vocalize(str(row["src"]))):
            assert value not in manifest_text
            assert value not in report_text


def test_merge_pashto_happy_path(kit, tmp_path, capsys):
    lengths = [20, 20, 20, 40, 40, 60]
    seed_path, seed_rows = _make_seed(tmp_path, "pashto", lengths=lengths)
    out = tmp_path / "packets"
    assert _run_make(kit, seed_path, out, "pashto", seed=4, qc_fraction="0.1") == 0
    capsys.readouterr()
    manifest = _manifest(out)
    assert manifest["assignment"]["qc_rows"] == 1
    seed_by_id = _seed_by_id(seed_rows)
    for packet in manifest["packets"]:
        _complete_packet(out / packet["file"], seed_by_id, metadata=DEFAULT_META["pashto"])

    slice_path = tmp_path / "pus-gold.jsonl"
    assert _run_merge(kit, out, slice_path) == 0
    capsys.readouterr()
    assert kit.pashto_validator.validate(slice_path) == 0
    merged = _read_jsonl(slice_path)
    assert [row["id"] for row in merged] == [row["id"] for row in seed_rows]
    for row in merged:
        rid = str(row["id"])
        assert row["tgt"] == _vocalize(str(seed_by_id[rid]["src"]))
        assert row["dialect"] == "south"
        assert row["register"] == "news"
        assert row["source"] == seed_by_id[rid]["source"]
        assert row["cv_sentence_id"] == seed_by_id[rid]["cv_sentence_id"]
        assert row["cv_up_votes"] == seed_by_id[rid]["cv_up_votes"]
        assert "latin_reference" not in row


def test_merge_rejects_blank_targets(kit, tmp_path, capsys):
    seed_path, seed_rows = _make_seed(tmp_path, "ota", lengths=[20] * 4)
    out = tmp_path / "packets"
    assert _run_make(kit, seed_path, out, "ota", seed=1, qc_fraction="0") == 0
    capsys.readouterr()
    slice_path = tmp_path / "gold.jsonl"
    assert _run_merge(kit, out, slice_path) == 1
    captured = capsys.readouterr()
    assert "blank tgt" in captured.err
    assert not slice_path.exists()
    for row in seed_rows:
        assert str(row["src"]) not in captured.err


def test_merge_rejects_missing_required_column(kit, tmp_path, capsys):
    seed_path, seed_rows = _make_seed(tmp_path, "ota", lengths=[20] * 4)
    out = tmp_path / "packets"
    assert _run_make(kit, seed_path, out, "ota", seed=2, qc_fraction="0") == 0
    capsys.readouterr()
    manifest = _manifest(out)
    seed_by_id = _seed_by_id(seed_rows)
    for packet in manifest["packets"]:
        _complete_packet(out / packet["file"], seed_by_id, metadata=DEFAULT_META["ota"])
    path = out / manifest["packets"][0]["file"]
    fieldnames, rows = _read_csv(path)
    fieldnames = [name for name in fieldnames if name != "notes"]
    for row in rows:
        row.pop("notes", None)
    _write_csv(path, fieldnames, rows)
    slice_path = tmp_path / "gold.jsonl"
    assert _run_merge(kit, out, slice_path) == 1
    captured = capsys.readouterr()
    assert "missing required column" in captured.err
    assert "notes" in captured.err
    assert not slice_path.exists()


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ("missing", "missing assigned row id"),
        ("duplicate", "duplicate row id"),
        ("extra", "unexpected row id"),
    ],
)
def test_merge_row_coverage_errors(kit, tmp_path, capsys, case, expected):
    seed_path, seed_rows = _make_seed(tmp_path, "ota", lengths=[20] * 4)
    out = tmp_path / "packets"
    assert _run_make(kit, seed_path, out, "ota", seed=2, qc_fraction="0") == 0
    capsys.readouterr()
    manifest = _manifest(out)
    seed_by_id = _seed_by_id(seed_rows)
    for packet in manifest["packets"]:
        _complete_packet(out / packet["file"], seed_by_id, metadata=DEFAULT_META["ota"])
    path = out / manifest["packets"][0]["file"]
    fieldnames, rows = _read_csv(path)
    if case == "missing":
        rows = rows[1:]
    elif case == "duplicate":
        rows = [*rows, dict(rows[0])]
    else:
        extra = dict(rows[0])
        extra["id"] = "ota-9999"
        rows = [*rows, extra]
    _write_csv(path, fieldnames, rows)
    slice_path = tmp_path / "gold.jsonl"
    assert _run_merge(kit, out, slice_path) == 1
    assert expected in capsys.readouterr().err
    assert not slice_path.exists()


def _mut_strip_mismatch(row: dict[str, str], seed_by_id: dict[str, dict[str, object]]) -> None:
    row["tgt"] = _vocalize(str(seed_by_id[row["id"]]["src"]) + "ب")


def _mut_no_marks(row: dict[str, str], seed_by_id: dict[str, dict[str, object]]) -> None:
    row["tgt"] = str(seed_by_id[row["id"]]["src"])


def _mut_src_change(row: dict[str, str], seed_by_id: dict[str, dict[str, object]]) -> None:
    row["src"] = str(seed_by_id[row["id"]]["src"]) + "ب"


def _mut_bad_meta(row: dict[str, str], _seed_by_id: dict[str, dict[str, object]]) -> None:
    row["era"] = "bogus"


def _mut_missing_meta(row: dict[str, str], _seed_by_id: dict[str, dict[str, object]]) -> None:
    row["era"] = ""


def _mut_qc_flag(row: dict[str, str], _seed_by_id: dict[str, dict[str, object]]) -> None:
    row["qc_double"] = "true" if row["qc_double"] == "false" else "false"


def _mut_reject_with_tgt(row: dict[str, str], _seed_by_id: dict[str, dict[str, object]]) -> None:
    row["reject"] = "true"


def _mut_blank_tgt(row: dict[str, str], _seed_by_id: dict[str, dict[str, object]]) -> None:
    row["tgt"] = ""


def _mut_bad_reject(row: dict[str, str], _seed_by_id: dict[str, dict[str, object]]) -> None:
    row["reject"] = "maybe"


@pytest.mark.parametrize(
    ("mutate", "expected"),
    [
        (_mut_strip_mismatch, "strip_harakat(tgt) != src"),
        (_mut_no_marks, "tgt has no harakat"),
        (_mut_src_change, "src differs from the seed skeleton"),
        (_mut_bad_meta, "not in"),
        (_mut_missing_meta, "missing metadata"),
        (_mut_qc_flag, "qc_double must be"),
        (_mut_reject_with_tgt, "reject=true requires tgt to be blank"),
        (_mut_blank_tgt, "blank tgt"),
        (_mut_bad_reject, "must be true/false"),
    ],
)
def test_merge_rejects_annotation_law_violations(kit, tmp_path, capsys, mutate, expected):
    seed_path, seed_rows = _make_seed(tmp_path, "ota", lengths=[20] * 4)
    out = tmp_path / "packets"
    assert _run_make(kit, seed_path, out, "ota", seed=2, qc_fraction="0") == 0
    capsys.readouterr()
    manifest = _manifest(out)
    seed_by_id = _seed_by_id(seed_rows)
    for packet in manifest["packets"]:
        _complete_packet(out / packet["file"], seed_by_id, metadata=DEFAULT_META["ota"])
    path = out / manifest["packets"][0]["file"]
    fieldnames, rows = _read_csv(path)
    mutate(rows[0], seed_by_id)
    mutated = rows[0]
    _write_csv(path, fieldnames, rows)
    slice_path = tmp_path / "gold.jsonl"
    assert _run_merge(kit, out, slice_path) == 1
    captured = capsys.readouterr()
    assert expected in captured.err
    assert not slice_path.exists()
    assert mutated["src"] not in captured.err
    if mutated["tgt"]:
        assert mutated["tgt"] not in captured.err


def test_merge_qc_disagreement_adjudication_flow(kit, tmp_path, capsys):
    seed_path, seed_rows = _make_seed(tmp_path, "ota", lengths=[20] * 8)
    out = tmp_path / "packets"
    assert _run_make(kit, seed_path, out, "ota", seed=5, qc_fraction="0.5") == 0
    capsys.readouterr()
    manifest = _manifest(out)
    assert manifest["assignment"]["qc_rows"] == 4
    seed_by_id = _seed_by_id(seed_rows)
    disputed = manifest["qc_ids"][0]
    pair = next(p for p in manifest["qc_pairs"] if p["id"] == disputed)
    for packet in manifest["packets"]:
        overrides = (
            {disputed: _vocalize(str(seed_by_id[disputed]["src"]), DAMMA)}
            if packet["annotator"] == pair["annotator_2"]
            else {}
        )
        _complete_packet(
            out / packet["file"],
            seed_by_id,
            metadata=DEFAULT_META["ota"],
            tgt_overrides=overrides,
        )

    slice_path = tmp_path / "gold.jsonl"
    queue_path = tmp_path / "queue.csv"
    report_path = tmp_path / "report.json"
    assert _run_merge(kit, out, slice_path, adjudication_out=queue_path, report=report_path) == 2
    captured = capsys.readouterr()
    assert "adjudication needed" in captured.out
    assert not slice_path.exists()
    assert queue_path.exists()
    header, queue_rows = _read_csv(queue_path)
    assert header == OTA_ADJUDICATION_COLUMNS
    assert len(queue_rows) == 1
    qrow = queue_rows[0]
    assert qrow["id"] == disputed
    assert qrow["src"] == seed_by_id[disputed]["src"]
    assert qrow["annotator_1"] == pair["annotator_1"]
    assert qrow["annotator_2"] == pair["annotator_2"]
    assert qrow["tgt_1"] == _vocalize(str(seed_by_id[disputed]["src"]), FATHA)
    assert qrow["tgt_2"] == _vocalize(str(seed_by_id[disputed]["src"]), DAMMA)
    assert qrow["reject_1"] == "false"
    assert qrow["reject_2"] == "false"
    assert qrow["tgt"] == ""
    assert qrow["era"] == ""
    assert qrow["register"] == ""
    assert qrow["adjudicator"] == ""
    assert qrow["notes"] == ""

    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["status"] == "needs_adjudication"
    assert report["qc"]["rows"] == 4
    assert report["qc"]["agree"] == 3
    assert report["qc"]["disagree"] == 1
    assert report["qc"]["agreement_rate"] == 0.75
    assert report["adjudication"] == {
        "queue_rows": 1,
        "resolved": 0,
        "accepted": 0,
        "rejected": 0,
        "pending": 1,
    }
    assert report["slice"] is None

    adjudicated_tgt = _vocalize(str(seed_by_id[disputed]["src"]), KASRA)
    qrow.update(
        {
            "tgt": adjudicated_tgt,
            "era": "classical",
            "register": "literary",
            "adjudicator": "ADJ1",
            "notes": "resolved",
        }
    )
    _write_csv(queue_path, header, queue_rows)
    assert _run_merge(kit, out, slice_path, adjudications=queue_path, report=report_path) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert slice_path.exists()
    assert kit.ota_validator.validate(slice_path) == 0
    merged = _read_jsonl(slice_path)
    assert len(merged) == 8
    row = next(item for item in merged if item["id"] == disputed)
    assert row["tgt"] == adjudicated_tgt
    assert row["era"] == "classical"
    assert row["register"] == "literary"
    assert row["annotator"] == "ADJ1"
    assert row["notes"] == "resolved"
    report2 = json.loads(report_path.read_text(encoding="utf-8"))
    assert report2["status"] == "ok"
    assert report2["adjudication"] == {
        "queue_rows": 1,
        "resolved": 1,
        "accepted": 1,
        "rejected": 0,
        "pending": 0,
    }
    assert report2["slice"]["rows"] == 8


def test_merge_qc_metadata_disagreement_goes_to_adjudication(kit, tmp_path, capsys):
    seed_path, seed_rows = _make_seed(tmp_path, "ota", lengths=[20] * 4)
    out = tmp_path / "packets"
    assert _run_make(kit, seed_path, out, "ota", seed=5, qc_fraction="0.5") == 0
    capsys.readouterr()
    manifest = _manifest(out)
    assert manifest["assignment"]["qc_rows"] == 2
    seed_by_id = _seed_by_id(seed_rows)
    disputed = manifest["qc_ids"][0]
    pair = next(p for p in manifest["qc_pairs"] if p["id"] == disputed)
    for packet in manifest["packets"]:
        metadata = dict(DEFAULT_META["ota"])
        if packet["annotator"] == pair["annotator_2"]:
            metadata["era"] = "classical"
        _complete_packet(out / packet["file"], seed_by_id, metadata=metadata)
        if packet["annotator"] != pair["annotator_2"]:
            continue
        # Only the disputed row carries the differing era; replace the packet
        # with per-row metadata so the other QC row still agrees.
        fieldnames, rows = _read_csv(out / packet["file"])
        for row in rows:
            row["era"] = "classical" if row["id"] == disputed else "late_ottoman"
        _write_csv(out / packet["file"], fieldnames, rows)

    slice_path = tmp_path / "gold.jsonl"
    queue_path = tmp_path / "queue.csv"
    assert _run_merge(kit, out, slice_path, adjudication_out=queue_path) == 2
    capsys.readouterr()
    assert not slice_path.exists()
    _header, queue_rows = _read_csv(queue_path)
    assert len(queue_rows) == 1
    qrow = queue_rows[0]
    assert qrow["id"] == disputed
    assert qrow["tgt_1"] == qrow["tgt_2"]
    assert {qrow["era_1"], qrow["era_2"]} == {"late_ottoman", "classical"}


def test_merge_qc_reject_flows(kit, tmp_path, capsys):
    seed_path, seed_rows = _make_seed(tmp_path, "ota", lengths=[20] * 6)
    out = tmp_path / "packets"
    assert _run_make(kit, seed_path, out, "ota", seed=2, qc_fraction="0.5") == 0
    capsys.readouterr()
    manifest = _manifest(out)
    assert manifest["assignment"]["qc_rows"] == 3
    seed_by_id = _seed_by_id(seed_rows)
    both_reject_id = manifest["qc_ids"][0]
    conflict_id = manifest["qc_ids"][1]
    agree_id = manifest["qc_ids"][2]
    conflict_pair = next(p for p in manifest["qc_pairs"] if p["id"] == conflict_id)
    for packet in manifest["packets"]:
        rejects = {both_reject_id}
        if packet["annotator"] == conflict_pair["annotator_1"]:
            rejects = {*rejects, conflict_id}
        _complete_packet(
            out / packet["file"],
            seed_by_id,
            metadata=DEFAULT_META["ota"],
            rejects=rejects,
        )

    slice_path = tmp_path / "gold.jsonl"
    queue_path = tmp_path / "queue.csv"
    report_path = tmp_path / "report.json"
    assert _run_merge(kit, out, slice_path, adjudication_out=queue_path, report=report_path) == 2
    capsys.readouterr()
    assert not slice_path.exists()
    header, queue_rows = _read_csv(queue_path)
    assert len(queue_rows) == 1
    qrow = queue_rows[0]
    assert qrow["id"] == conflict_id
    assert qrow["annotator_1"] == conflict_pair["annotator_1"]
    assert qrow["reject_1"] == "true"
    assert qrow["tgt_1"] == ""
    assert qrow["reject_2"] == "false"
    assert qrow["tgt_2"] != ""
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["qc"]["agree"] == 1
    assert report["qc"]["both_rejected"] == 1
    assert report["qc"]["disagree"] == 1
    assert report["qc"]["agreement_rate"] == round(2 / 3, 6)
    assert report["rejected"] == {
        "non_qc": 0,
        "qc_both": 1,
        "adjudicated": 0,
        "total": 1,
    }
    assert agree_id not in {qrow["id"]}

    qrow.update({"reject": "true", "tgt": "", "era": "", "register": "", "adjudicator": "ADJ2"})
    _write_csv(queue_path, header, queue_rows)
    assert _run_merge(kit, out, slice_path, adjudications=queue_path, report=report_path) == 0
    capsys.readouterr()
    merged = _read_jsonl(slice_path)
    assert len(merged) == 4
    merged_ids = {str(item["id"]) for item in merged}
    assert both_reject_id not in merged_ids
    assert conflict_id not in merged_ids
    assert agree_id in merged_ids
    assert kit.ota_validator.validate(slice_path) == 0
    report2 = json.loads(report_path.read_text(encoding="utf-8"))
    assert report2["adjudication"] == {
        "queue_rows": 1,
        "resolved": 1,
        "accepted": 0,
        "rejected": 1,
        "pending": 0,
    }
    assert report2["rejected"] == {
        "non_qc": 0,
        "qc_both": 1,
        "adjudicated": 1,
        "total": 2,
    }
    assert report2["slice"]["rows"] == 4


def test_merge_reject_drops_non_qc_row(kit, tmp_path, capsys):
    seed_path, seed_rows = _make_seed(tmp_path, "ota", lengths=[20] * 6)
    out = tmp_path / "packets"
    assert _run_make(kit, seed_path, out, "ota", seed=2, qc_fraction="0.1") == 0
    capsys.readouterr()
    manifest = _manifest(out)
    qc_id = manifest["qc_ids"][0]
    seed_by_id = _seed_by_id(seed_rows)
    dropped = next(rid for rid in seed_by_id if rid != qc_id)
    for packet in manifest["packets"]:
        rejects = {dropped} if dropped in packet["row_ids"] else set()
        _complete_packet(
            out / packet["file"],
            seed_by_id,
            metadata=DEFAULT_META["ota"],
            rejects=rejects,
        )
    slice_path = tmp_path / "gold.jsonl"
    report_path = tmp_path / "report.json"
    assert _run_merge(kit, out, slice_path, report=report_path) == 0
    capsys.readouterr()
    merged = _read_jsonl(slice_path)
    assert len(merged) == 5
    assert dropped not in {str(row["id"]) for row in merged}
    assert qc_id in {str(row["id"]) for row in merged}
    assert kit.ota_validator.validate(slice_path) == 0
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["rejected"] == {
        "non_qc": 1,
        "qc_both": 0,
        "adjudicated": 0,
        "total": 1,
    }
    assert report["qc"]["agree"] == 1


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ("missing", "missing adjudication row id"),
        ("blank_adjudicator", "adjudicator is required"),
        ("strip_mismatch", "strip_harakat(tgt) != src"),
        ("reject_with_tgt", "reject=true requires tgt to be blank"),
    ],
)
def test_merge_adjudication_validation_errors(kit, tmp_path, capsys, case, expected):
    out, slice_path, queue_path, header, queue_rows, seed_by_id = _make_disagreement_fixture(
        kit, tmp_path, capsys
    )
    if case == "missing":
        rows: list[dict[str, str]] = []
    else:
        rows = [dict(queue_rows[0])]
        row = rows[0]
        src = str(seed_by_id[row["id"]]["src"])
        row["tgt"] = _vocalize(src)
        row["era"] = "late_ottoman"
        row["register"] = "news"
        row["adjudicator"] = "ADJ"
        if case == "blank_adjudicator":
            row["adjudicator"] = ""
        elif case == "strip_mismatch":
            row["tgt"] = _vocalize(src + "ب")
        elif case == "reject_with_tgt":
            row["reject"] = "true"
    _write_csv(queue_path, header, rows)
    assert _run_merge(kit, out, slice_path, adjudications=queue_path) == 1
    captured = capsys.readouterr()
    assert expected in captured.err
    assert not slice_path.exists()


def test_merge_detects_seed_tamper_and_bad_manifest(kit, tmp_path, capsys):
    seed_path, seed_rows = _make_seed(tmp_path, "ota", lengths=[20] * 4)
    out = tmp_path / "packets"
    assert _run_make(kit, seed_path, out, "ota", seed=1, qc_fraction="0") == 0
    capsys.readouterr()
    slice_path = tmp_path / "gold.jsonl"

    seed_path.write_text(seed_path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    assert _run_merge(kit, out, slice_path) == 1
    assert "sha256" in capsys.readouterr().err
    assert not slice_path.exists()

    _write_jsonl(seed_path, seed_rows)
    manifest_path = out / "assignment-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["corpus"] = "pashto"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    assert _run_merge(kit, out, slice_path) == 1
    assert "corpus" in capsys.readouterr().err
    assert not slice_path.exists()


def test_merge_accepts_relocated_packets_dir(kit, tmp_path, capsys):
    seed_path, seed_rows = _make_seed(tmp_path, "ota", lengths=[20] * 4)
    out = tmp_path / "packets"
    assert _run_make(kit, seed_path, out, "ota", seed=1, qc_fraction="0") == 0
    capsys.readouterr()
    manifest = _manifest(out)
    seed_by_id = _seed_by_id(seed_rows)
    returned = tmp_path / "returned"
    returned.mkdir()
    for packet in manifest["packets"]:
        _complete_packet(out / packet["file"], seed_by_id, metadata=DEFAULT_META["ota"])
        (out / packet["file"]).rename(returned / packet["file"])
    slice_path = tmp_path / "gold.jsonl"
    assert _run_merge(kit, out, slice_path, packets_dir=returned) == 0
    capsys.readouterr()
    assert kit.ota_validator.validate(slice_path) == 0


def test_merge_default_adjudication_queue_path(kit, tmp_path, capsys):
    seed_path, seed_rows = _make_seed(tmp_path, "ota", lengths=[20] * 4)
    out = tmp_path / "packets"
    assert _run_make(kit, seed_path, out, "ota", seed=5, qc_fraction="0.5") == 0
    capsys.readouterr()
    manifest = _manifest(out)
    seed_by_id = _seed_by_id(seed_rows)
    disputed = manifest["qc_ids"][0]
    pair = next(p for p in manifest["qc_pairs"] if p["id"] == disputed)
    for packet in manifest["packets"]:
        overrides = (
            {disputed: _vocalize(str(seed_by_id[disputed]["src"]), DAMMA)}
            if packet["annotator"] == pair["annotator_2"]
            else {}
        )
        _complete_packet(
            out / packet["file"],
            seed_by_id,
            metadata=DEFAULT_META["ota"],
            tgt_overrides=overrides,
        )
    slice_path = tmp_path / "ota-gold.jsonl"
    assert _run_merge(kit, out, slice_path) == 2
    capsys.readouterr()
    assert not slice_path.exists()
    queue_path = tmp_path / "ota-gold.adjudication.csv"
    assert queue_path.exists()
    _header, queue_rows = _read_csv(queue_path)
    assert len(queue_rows) == 1
    assert queue_rows[0]["id"] == disputed


def test_cli_subprocess_end_to_end(tmp_path):
    seed_path, seed_rows = _make_seed(tmp_path, "ota", lengths=[20] * 4)
    out = tmp_path / "packets"
    make = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS / "make_annotation_packets.py"),
            "--corpus",
            "ota",
            "--out",
            str(out),
            "--annotators",
            "A1",
            "A2",
            "--seed",
            "8",
            "--qc-fraction",
            "0.1",
            "--seed-file",
            str(seed_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert make.returncode == 0, make.stderr
    manifest = _manifest(out)
    seed_by_id = _seed_by_id(seed_rows)
    for packet in manifest["packets"]:
        _complete_packet(out / packet["file"], seed_by_id, metadata=DEFAULT_META["ota"])
    slice_path = tmp_path / "gold.jsonl"
    merge = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS / "merge_annotation_packets.py"),
            "--manifest",
            str(out / "assignment-manifest.json"),
            "--packets-dir",
            str(out),
            "--out",
            str(slice_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert merge.returncode == 0, merge.stderr
    validate = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS / "validate_ota_eval_slice.py"),
            str(slice_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert validate.returncode == 0, validate.stdout + validate.stderr
    assert "rows=4" in validate.stdout
    for row in seed_rows:
        for stream in (make.stdout, make.stderr, merge.stdout, merge.stderr):
            assert str(row["src"]) not in stream
