#!/usr/bin/env python3
"""Shared core for the Ottoman Turkish / Pashto eval-slice annotation packets.

Used by ``scripts/make_annotation_packets.py`` (generator) and
``scripts/merge_annotation_packets.py`` (merge).  Two committed seed pools
are supported:

  * ``ota``    -- ``corpora/ota-eval-slice/seed-candidates.jsonl`` (WO96)
  * ``pashto`` -- ``corpora/pashto-eval-slice/seed-candidates.jsonl`` (WO98)

Packet format is CSV (UTF-8 with BOM, comma-separated, LF):

  * ``id``, ``src``, ``aid_*`` and ``qc_double`` are generated, read-only;
  * ``tgt`` is the vocalized target the annotator fills;
  * the metadata columns (``era``/``register`` for Ottoman,
    ``dialect``/``register`` for Pashto) are declared per row;
  * ``reject`` drops a row under the guidelines (``tgt`` stays blank);
  * ``notes`` is optional free text.

The merged JSONL matches the schema the committed validators
(``validate_ota_eval_slice.py`` / ``validate_pashto_eval_slice.py``) enforce.
Manifests, reports, adjudication queues and logs carry ids, counts, hashes
and file names only -- no corpus text -- except the packet/queue files
themselves, which the annotator/adjudicator must read.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

PACKET_SCHEMA = "interscript-annotation-packets/v1"
MANIFEST_NAME = "assignment-manifest.json"
ANNOTATOR_README = "README.md"
ADJUDICATION_PLAN = "adjudication-plan.md"
GITIGNORE_NAME = ".gitignore"

HARAKAT = set(range(0x064B, 0x0653)) | {0x0670}  # tanwin..sukun + dagger alef
REGISTERS = ("news", "literary", "religious", "poetry", "other")
ERAS = ("late_ottoman", "classical", "unspecified")
DIALECTS = ("south", "north", "unspecified")

ANNOTATOR_RE = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$"


class KitError(Exception):
    """User-facing validation error(s); the CLIs print these without tracebacks."""

    def __init__(self, errors: str | Iterable[str]) -> None:
        if isinstance(errors, str):
            errors = [errors]
        self.errors = list(errors)
        super().__init__("\n".join(self.errors))


# ---------------------------------------------------------------------------
# Corpus specs
# ---------------------------------------------------------------------------


def _ota_stratum(row: Mapping[str, object]) -> str:
    """UD source split carried in the seed's ``source`` field (test/train)."""
    tokens = str(row.get("source", "")).split()
    for token in tokens[:3]:
        if token in {"test", "train", "dev"}:
            return token
    return "other"


def _pashto_stratum(row: Mapping[str, object]) -> str:
    """Source sentence length band (deterministic; no dialect in the seed)."""
    length = len(str(row.get("src", "")))
    if length < 30:
        return "short"
    if length < 50:
        return "medium"
    return "long"


@dataclass(frozen=True)
class CorpusSpec:
    key: str
    title: str
    seed_rel: str
    guidelines_rel: str
    metadata_fields: tuple[str, ...]
    metadata_vocab: Mapping[str, tuple[str, ...]]
    aid_fields: tuple[str, ...]
    provenance_fields: tuple[str, ...]
    strata: Callable[[Mapping[str, object]], str]
    strata_label: str


CORPORA: dict[str, CorpusSpec] = {
    "ota": CorpusSpec(
        key="ota",
        title="Ottoman Turkish vocalization eval slice (WO96 / SOTA-2027 R2)",
        seed_rel="corpora/ota-eval-slice/seed-candidates.jsonl",
        guidelines_rel="docs/annotation/ota-eval-slice-guidelines.md",
        metadata_fields=("era", "register"),
        metadata_vocab={"era": ERAS, "register": REGISTERS},
        aid_fields=("latin_reference",),
        provenance_fields=("latin_reference",),
        strata=_ota_stratum,
        strata_label="UD source split (test/train)",
    ),
    "pashto": CorpusSpec(
        key="pashto",
        title="Pashto vocalization eval slice (WO98 / SOTA-2027 R4)",
        seed_rel="corpora/pashto-eval-slice/seed-candidates.jsonl",
        guidelines_rel="docs/annotation/pashto-eval-slice-guidelines.md",
        metadata_fields=("dialect", "register"),
        metadata_vocab={"dialect": DIALECTS, "register": REGISTERS},
        aid_fields=(),
        provenance_fields=("cv_sentence_id", "cv_up_votes"),
        strata=_pashto_stratum,
        strata_label="source sentence length band (short <30, medium 30-49, long >=50)",
    ),
}


def packet_columns(spec: CorpusSpec) -> list[str]:
    return [
        "id",
        "src",
        "tgt",
        *spec.metadata_fields,
        *(f"aid_{field}" for field in spec.aid_fields),
        "qc_double",
        "reject",
        "notes",
    ]


def adjudication_columns(spec: CorpusSpec) -> list[str]:
    columns = ["id", "src"]
    for n in ("1", "2"):
        columns += [f"annotator_{n}", f"reject_{n}", f"tgt_{n}"]
        columns += [f"{field}_{n}" for field in spec.metadata_fields]
    columns += ["reject", "tgt", *spec.metadata_fields, "adjudicator", "notes"]
    return columns


def adjudication_decision_columns(spec: CorpusSpec) -> list[str]:
    """Columns an adjudicator must supply (queue context columns are optional)."""
    return ["id", "tgt", *spec.metadata_fields, "adjudicator"]


# ---------------------------------------------------------------------------
# Hashing / CSV helpers
# ---------------------------------------------------------------------------


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def strip_harakat(text: str) -> str:
    return "".join(ch for ch in text if ord(ch) not in HARAKAT)


def write_csv(path: Path, columns: Sequence[str], records: Iterable[Mapping[str, str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(columns), lineterminator="\n")
        writer.writeheader()
        for record in records:
            writer.writerow(record)


def read_table(
    path: Path, required_columns: Sequence[str]
) -> tuple[list[str], list[tuple[int, dict[str, str]]], list[str]]:
    """Read a UTF-8 CSV; returns (header, rows-with-line-numbers, errors).

    Missing required columns, duplicate/empty headers, ragged rows and
    non-UTF-8 input are reported as errors.  Corpus text is never placed in
    error messages -- only file names, line numbers and column names.
    """
    errors: list[str] = []
    if not path.is_file():
        return [], [], [f"{path}: file not found"]
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.reader(fh)
            try:
                raw_header = next(reader)
            except StopIteration:
                return [], [], [f"{path}: empty file (missing header row)"]
            header = [cell.strip() for cell in raw_header]
            duplicates = sorted({name for name in header if name and header.count(name) > 1})
            if duplicates:
                errors.append(f"{path}: duplicate column(s) {duplicates}")
            if any(not name for name in header):
                errors.append(f"{path}: empty column name in header")
            missing = [name for name in required_columns if name not in header]
            if missing:
                errors.append(f"{path}: missing required column(s) {missing}")
            if errors:
                return header, [], errors
            rows: list[tuple[int, dict[str, str]]] = []
            for lineno, cells in enumerate(reader, 2):
                if not any(cell.strip() for cell in cells):
                    continue
                if len(cells) != len(header):
                    errors.append(
                        f"{path}:{lineno}: expected {len(header)} columns, got {len(cells)}"
                    )
                    continue
                rows.append((lineno, dict(zip(header, cells, strict=False))))
            return header, rows, errors
    except UnicodeDecodeError as exc:
        return [], [], [f"{path}: not valid UTF-8 ({exc})"]
    except csv.Error as exc:
        return [], [], [f"{path}: malformed CSV ({exc})"]


# ---------------------------------------------------------------------------
# Seed loading
# ---------------------------------------------------------------------------


def load_seed(path: Path, spec: CorpusSpec) -> list[dict[str, object]]:
    """Load and sanity-check a seed-candidates JSONL file."""
    errors: list[str] = []
    rows: list[dict[str, object]] = []
    ids: set[str] = set()
    srcs: set[str] = set()
    if not path.is_file():
        raise KitError(f"{path}: seed file not found")
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"{path}:{lineno}: invalid JSON ({exc})")
            continue
        if not isinstance(row, dict):
            errors.append(f"{path}:{lineno}: row is not a JSON object")
            continue
        missing = [
            key
            for key in ("id", "src", "source")
            if not isinstance(row.get(key), str) or not str(row[key]).strip()
        ]
        if missing:
            errors.append(f"{path}:{lineno}: missing/empty seed fields {missing}")
            continue
        rid = str(row["id"])
        src = str(row["src"])
        if rid in ids:
            errors.append(f"{path}:{lineno}: duplicate seed id {rid!r}")
        ids.add(rid)
        if src in srcs:
            errors.append(f"{path}:{lineno}: duplicate seed src (id {rid!r})")
        srcs.add(src)
        if any(ord(ch) in HARAKAT for ch in src):
            errors.append(f"{path}:{lineno}: seed src carries harakat (id {rid!r})")
        rows.append(row)
    if not rows and not errors:
        errors.append(f"{path}: seed has no rows")
    if errors:
        raise KitError(errors)
    return rows


# ---------------------------------------------------------------------------
# Deterministic assignment
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Assignment:
    spec: CorpusSpec
    annotators: tuple[str, ...]
    qc_fraction: Fraction
    random_seed: int
    qc_ids: tuple[str, ...]
    qc_pairs: tuple[tuple[str, str, str], ...]  # (row_id, annotator_1, annotator_2)
    packet_ids: Mapping[str, tuple[str, ...]]
    primary_of: Mapping[str, str]
    strata: Mapping[str, Mapping[str, int]]


def validate_annotators(annotators: Sequence[str]) -> tuple[str, ...]:
    if not annotators:
        raise KitError("at least one annotator id is required")
    cleaned = tuple(str(a).strip() for a in annotators)
    errors: list[str] = []
    for annotator in cleaned:
        if not re.fullmatch(ANNOTATOR_RE, annotator):
            errors.append(
                f"annotator id {annotator!r} must match {ANNOTATOR_RE} "
                "(letters, digits, '.', '_', '-'; used in file names)"
            )
    duplicates = sorted({a for a in cleaned if cleaned.count(a) > 1})
    if duplicates:
        errors.append(f"duplicate annotator id(s) {duplicates}")
    if errors:
        raise KitError(errors)
    return cleaned


def _qc_count_per_stratum(sizes: Mapping[str, int], fraction: Fraction) -> dict[str, int]:
    """Largest-remainder allocation of a round(total * fraction) QC sample."""
    total = sum(sizes.values())
    target = int(total * fraction + Fraction(1, 2))
    quotas = {name: Fraction(size) * fraction for name, size in sizes.items()}
    counts = {name: int(quota) for name, quota in quotas.items()}
    remaining = target - sum(counts.values())
    ranked = sorted(
        sizes,
        key=lambda name: (-(quotas[name] - int(quotas[name])), name),
    )
    for name in ranked:
        if remaining <= 0:
            break
        if counts[name] < sizes[name]:
            counts[name] += 1
            remaining -= 1
    return counts


def build_assignment(
    spec: CorpusSpec,
    seed_rows: Sequence[Mapping[str, object]],
    annotators: Sequence[str],
    qc_fraction: Fraction,
    random_seed: int,
) -> Assignment:
    cleaned = validate_annotators(annotators)
    if qc_fraction < 0 or qc_fraction > 1:
        raise KitError(f"qc fraction must be between 0 and 1 (got {qc_fraction})")
    if qc_fraction > 0 and len(cleaned) < 2:
        raise KitError(
            "double annotation requires at least two annotators; "
            "pass two or more --annotators, or --qc-fraction 0 for a single-annotator pilot"
        )

    ordered = sorted(seed_rows, key=lambda row: str(row["id"]))
    ordered_ids = [str(row["id"]) for row in ordered]
    primary_of = {rid: cleaned[index % len(cleaned)] for index, rid in enumerate(ordered_ids)}

    groups: dict[str, list[str]] = {}
    for row in ordered:
        rid = str(row["id"])
        groups.setdefault(spec.strata(row), []).append(rid)
    sizes = {name: len(ids) for name, ids in groups.items()}
    qc_counts = _qc_count_per_stratum(sizes, qc_fraction)
    if qc_fraction == 0:
        qc_counts = dict.fromkeys(sizes, 0)

    selected: list[str] = []
    for name in sorted(groups):
        count = qc_counts[name]
        ranked = sorted(
            groups[name],
            key=lambda rid: (
                hashlib.sha256(f"{random_seed}|{spec.key}|{name}|{rid}".encode()).hexdigest(),
                rid,
            ),
        )
        selected.extend(ranked[:count])
    qc_ids = tuple(sorted(selected))

    secondary_counts = dict.fromkeys(cleaned, 0)
    pairs: list[tuple[str, str, str]] = []
    for rid in qc_ids:
        primary = primary_of[rid]
        candidates = [annotator for annotator in cleaned if annotator != primary]
        secondary = min(
            candidates,
            key=lambda annotator: (secondary_counts[annotator], cleaned.index(annotator)),
        )
        secondary_counts[secondary] += 1
        pairs.append((rid, primary, secondary))

    packet_ids: dict[str, list[str]] = {annotator: [] for annotator in cleaned}
    for rid in ordered_ids:
        packet_ids[primary_of[rid]].append(rid)
    for rid, _primary, secondary in pairs:
        packet_ids[secondary].append(rid)
    for annotator in cleaned:
        packet_ids[annotator] = sorted(packet_ids[annotator])

    strata = {name: {"rows": sizes[name], "qc_rows": qc_counts[name]} for name in sorted(sizes)}
    return Assignment(
        spec=spec,
        annotators=cleaned,
        qc_fraction=qc_fraction,
        random_seed=random_seed,
        qc_ids=qc_ids,
        qc_pairs=tuple(sorted(pairs)),
        packet_ids={annotator: tuple(ids) for annotator, ids in packet_ids.items()},
        primary_of=primary_of,
        strata=strata,
    )


# ---------------------------------------------------------------------------
# Packet generation
# ---------------------------------------------------------------------------


def _packet_record(
    spec: CorpusSpec, seed_row: Mapping[str, object], qc_double: bool
) -> dict[str, str]:
    record = {
        "id": str(seed_row["id"]),
        "src": str(seed_row["src"]),
        "tgt": "",
    }
    for field in spec.metadata_fields:
        record[field] = ""
    for field in spec.aid_fields:
        value = seed_row.get(field, "")
        record[f"aid_{field}"] = "" if value is None else str(value)
    record["qc_double"] = "true" if qc_double else "false"
    record["reject"] = ""
    record["notes"] = ""
    return record


def _metadata_hint(spec: CorpusSpec) -> str:
    if spec.key == "ota":
        return (
            "The seed comes from 1900-1928 texts (UD_Ottoman_Turkish-BOUN), so most rows "
            "are expected to be `late_ottoman`; declare each row's actual era."
        )
    return (
        "Declare the row's actual dialect (`south`, `north`, or `unspecified`); "
        "the dialect split is reported per slice and never hidden."
    )


def _render_annotator_readme(
    spec: CorpusSpec,
    assignment: Assignment,
    packet_summaries: Sequence[Mapping[str, object]],
    guidelines_text: str,
) -> str:
    lines: list[str] = []
    lines.append(f"# Annotation packet -- {spec.title}")
    lines.append("")
    lines.append(
        "**Readiness-only package.** These are skeleton candidates, not gold: the gold "
        "slice exists only after human annotation, under the owner's license call and "
        "annotator budget. No annotations are included here."
    )
    lines.append("")
    lines.append(
        "No LLM-generated labels: every `tgt` is written by a human annotator following "
        "the guidelines reproduced below."
    )
    lines.append("")
    lines.append("## Files in this package")
    lines.append("")
    lines.append("| file | contents |")
    lines.append("|---|---|")
    for packet in packet_summaries:
        lines.append(
            f"| `{packet['file']}` | {packet['rows']} rows for annotator `{packet['annotator']}` "
            f"({packet['primary_rows']} primary, {packet['secondary_rows']} second-pass QC; "
            f"{packet['qc_rows']} row(s) flagged `qc_double`) |"
        )
    lines.append(
        f"| `{MANIFEST_NAME}` | machine-readable assignment record: counts, row ids, "
        "sha256s; no corpus text |"
    )
    lines.append(f"| `{ADJUDICATION_PLAN}` | QC double-annotation and adjudication plan |")
    lines.append("| `README.md` | this file (includes the annotation guidelines verbatim) |")
    lines.append(
        f"| `{GITIGNORE_NAME}` | ignores this generated directory; packet data is never committed |"
    )
    lines.append("")
    lines.append("## Columns")
    lines.append("")
    lines.append("| column | edit | meaning |")
    lines.append("|---|---|---|")
    lines.append("| `id` | read-only | stable row id; do not change |")
    lines.append("| `src` | read-only | undiacritized source skeleton; do not change |")
    lines.append(
        "| `tgt` | **fill** | vocalized target: add harakat marks only; "
        "`strip_harakat(tgt)` must equal `src` exactly |"
    )
    for field in spec.metadata_fields:
        vocab = ", ".join(f"`{value}`" for value in spec.metadata_vocab[field])
        lines.append(f"| `{field}` | **fill** | one of {vocab} |")
    for field in spec.aid_fields:
        lines.append(
            f"| `aid_{field}` | read-only (aid only) | annotator aid copied from the seed "
            f"(`{field}`) -- reference only, never gold, never copied into the gold slice "
            "by merge |"
        )
    lines.append(
        "| `qc_double` | read-only | `true` = double-annotated row; disagreements are adjudicated |"
    )
    lines.append(
        "| `reject` | fill (optional) | write `true` to drop the row under the guidelines "
        "(leave `tgt` blank and explain in `notes`); never patch the row; otherwise leave blank |"
    )
    lines.append("| `notes` | fill (optional) | free-text annotator notes |")
    lines.append("")
    lines.append(_metadata_hint(spec))
    lines.append("")
    if spec.aid_fields:
        lines.append(
            "Columns prefixed `aid_` are reference aids only: they are not validated as the "
            "answer and the merge takes the aid from the seed, not from the packet."
        )
        lines.append("")
    lines.append("## How to fill the packet")
    lines.append("")
    lines.append(
        "1. Open your CSV in a spreadsheet editor as UTF-8 CSV (the BOM keeps the Arabic "
        "script intact). Edit only `tgt`, the metadata columns, `reject` and `notes`."
    )
    read_only = "`src`, `aid_*` and `qc_double`" if spec.aid_fields else "`src` and `qc_double`"
    lines.append(
        f"2. Keep every row, row id and {read_only} value unchanged; do not "
        "rename, reorder, add or delete columns or rows."
    )
    lines.append(
        "3. An accepted row needs non-blank `tgt` and valid metadata; a row left with a "
        "blank `tgt` and no `reject=true` is an error at merge."
    )
    lines.append(
        "4. Set `reject=true` only for a row the guidelines say to drop (broken text, "
        "unclear era/dialect, or a skeleton that would have to change); leave `tgt` blank."
    )
    lines.append("5. Save the file as UTF-8 CSV with the same file name and return it.")
    lines.append("")
    lines.append(
        "Merge validates required columns, row-id coverage, duplicates, metadata vocabularies "
        "and the annotation law (`strip_harakat(tgt) == src`), then emits the gold-slice JSONL. "
        "See `docs/annotation/annotation-packets.md` for the merge and adjudication commands."
    )
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## Annotation guidelines (verbatim from `" + spec.guidelines_rel + "`)")
    lines.append("")
    lines.append(guidelines_text.rstrip("\n"))
    lines.append("")
    return "\n".join(lines)


def _render_adjudication_plan(spec: CorpusSpec, assignment: Assignment) -> str:
    lines: list[str] = []
    lines.append(f"# Adjudication plan -- {spec.title}")
    lines.append("")
    total = sum(int(entry["rows"]) for entry in assignment.strata.values())
    lines.append(
        f"QC rows: **{len(assignment.qc_ids)}** of **{total}** "
        f"(`qc_fraction`={float(assignment.qc_fraction)}), stratified by "
        f"{spec.strata_label}; sampling seed `{assignment.random_seed}`."
    )
    lines.append("")
    lines.append("## Rules")
    lines.append("")
    lines.append(
        "- Each QC row appears in two annotators' packets with `qc_double=true`; both "
        "annotators produce a full annotation independently."
    )
    lines.append(
        "- At merge, rows where both annotators agree (identical `tgt` and metadata, or both "
        "`reject=true`) are accepted/dropped directly; agreement is reported."
    )
    lines.append(
        "- Any other QC row (different `tgt` or metadata, or one reject vs one annotation) "
        "is written to the adjudication queue CSV by merge; the final slice is not written "
        "until the queue is resolved."
    )
    lines.append(
        "- The adjudicator fills the decision columns (`tgt` or `reject=true`, metadata, "
        "`adjudicator`, optional `notes`) on the queue file and reruns merge with "
        "`--adjudications <completed queue>`."
    )
    lines.append(
        "- Rejected rows are dropped from the final slice, never patched; the final slice "
        "must pass the committed load-time validator."
    )
    lines.append("")
    lines.append("## QC rows")
    lines.append("")
    if not assignment.qc_pairs:
        lines.append("No QC rows were assigned (`qc_fraction` is 0).")
    else:
        lines.append("| row id | annotator 1 | annotator 2 |")
        lines.append("|---|---|---|")
        for rid, annotator_1, annotator_2 in assignment.qc_pairs:
            lines.append(f"| `{rid}` | `{annotator_1}` | `{annotator_2}` |")
    lines.append("")
    return "\n".join(lines)


def _check_out_dir(out: Path, force: bool) -> None:
    if out.exists() and not out.is_dir():
        raise KitError(f"{out}: exists and is not a directory")
    if out.is_dir() and any(out.iterdir()) and not force:
        raise KitError(
            f"{out}: output directory is not empty; choose a fresh directory "
            "or pass --force to overwrite the generated files"
        )


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def generate_packets(
    corpus: str,
    out: Path,
    annotators: Sequence[str],
    *,
    random_seed: int = 0,
    qc_fraction: Fraction = Fraction(1, 10),
    seed_file: Path | None = None,
    force: bool = False,
) -> dict[str, object]:
    """Generate packets, annotator README, adjudication plan and manifest."""
    if corpus not in CORPORA:
        raise KitError(f"unknown corpus {corpus!r}; choices: {sorted(CORPORA)}")
    spec = CORPORA[corpus]
    seed_path = Path(seed_file).resolve() if seed_file is not None else REPO / spec.seed_rel
    guidelines_path = REPO / spec.guidelines_rel
    if not guidelines_path.is_file():
        raise KitError(f"{guidelines_path}: guidelines file not found")
    seed_rows = load_seed(seed_path, spec)
    guidelines_text = guidelines_path.read_text(encoding="utf-8")
    assignment = build_assignment(spec, seed_rows, annotators, qc_fraction, random_seed)
    _check_out_dir(out, force)

    rows_by_id = {str(row["id"]): row for row in seed_rows}
    qc_set = set(assignment.qc_ids)
    columns = packet_columns(spec)
    out.mkdir(parents=True, exist_ok=True)

    packet_summaries: list[dict[str, object]] = []
    packet_meta: list[dict[str, object]] = []
    secondary_of = {rid: secondary for rid, _primary, secondary in assignment.qc_pairs}
    for annotator in assignment.annotators:
        ids = assignment.packet_ids[annotator]
        filename = f"{spec.key}-{annotator}.csv"
        records = [_packet_record(spec, rows_by_id[rid], rid in qc_set) for rid in ids]
        write_csv(out / filename, columns, records)
        primary_rows = sum(1 for rid in ids if assignment.primary_of[rid] == annotator)
        secondary_rows = sum(1 for rid in ids if secondary_of.get(rid) == annotator)
        qc_rows = sum(1 for rid in ids if rid in qc_set)
        summary = {
            "annotator": annotator,
            "file": filename,
            "rows": len(ids),
            "primary_rows": primary_rows,
            "secondary_rows": secondary_rows,
            "qc_rows": qc_rows,
            "sha256": sha256_file(out / filename),
            "row_ids": list(ids),
        }
        packet_summaries.append(summary)
        packet_meta.append(
            {
                "annotator": annotator,
                "file": filename,
                "rows": len(ids),
                "primary_rows": primary_rows,
                "secondary_rows": secondary_rows,
                "qc_rows": qc_rows,
                "sha256": summary["sha256"],
                "row_ids": list(ids),
            }
        )

    _write_text(
        out / ANNOTATOR_README,
        _render_annotator_readme(spec, assignment, packet_summaries, guidelines_text),
    )
    _write_text(out / ADJUDICATION_PLAN, _render_adjudication_plan(spec, assignment))

    manifest: dict[str, object] = {
        "schema": PACKET_SCHEMA,
        "corpus": spec.key,
        "title": spec.title,
        "seed_path": spec.seed_rel if seed_file is None else str(seed_path),
        "seed_sha256": sha256_file(seed_path),
        "guidelines_path": spec.guidelines_rel,
        "guidelines_sha256": sha256_file(guidelines_path),
        "annotators": list(assignment.annotators),
        "packet_columns": columns,
        "metadata_fields": list(spec.metadata_fields),
        "metadata_vocab": {field: list(values) for field, values in spec.metadata_vocab.items()},
        "assignment": {
            "total_rows": len(seed_rows),
            "qc_rows": len(assignment.qc_ids),
            "qc_fraction": float(assignment.qc_fraction),
            "random_seed": assignment.random_seed,
            "stratified_by": spec.strata_label,
            "qc_sampling": "sha256(seed|corpus|stratum|row_id) rank within each stratum",
            "strata": {name: dict(entry) for name, entry in assignment.strata.items()},
        },
        "qc_ids": list(assignment.qc_ids),
        "qc_pairs": [
            {"id": rid, "annotator_1": annotator_1, "annotator_2": annotator_2}
            for rid, annotator_1, annotator_2 in assignment.qc_pairs
        ],
        "packets": packet_meta,
        "annotator_readme": ANNOTATOR_README,
        "adjudication_plan": ADJUDICATION_PLAN,
    }
    _write_text(
        out / MANIFEST_NAME,
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
    )
    _write_text(out / GITIGNORE_NAME, "*\n")
    return manifest


# ---------------------------------------------------------------------------
# Merge validation
# ---------------------------------------------------------------------------


def _parse_flag(
    value: str,
    *,
    field: str,
    where: str,
    errors: list[str],
    allow_blank: bool,
) -> bool:
    token = value.strip().lower()
    if token in {"true", "yes", "1"}:
        return True
    if token in {"false", "no", "0"} or (allow_blank and token == ""):
        return False
    errors.append(f"{where}: column {field!r} must be true/false (got {value!r})")
    return False


def _validate_metadata(
    spec: CorpusSpec,
    row: Mapping[str, str],
    *,
    where: str,
    errors: list[str],
    allow_blank: bool,
) -> dict[str, str]:
    values: dict[str, str] = {}
    for field in spec.metadata_fields:
        value = row.get(field, "").strip()
        vocab = spec.metadata_vocab[field]
        if value == "":
            if not allow_blank:
                errors.append(f"{where}: missing metadata {field!r} (one of {list(vocab)})")
            values[field] = ""
        elif value not in vocab:
            errors.append(f"{where}: {field} {value!r} not in {list(vocab)}")
            values[field] = value
        else:
            values[field] = value
    return values


def _validate_tgt(tgt: str, seed_src: str, *, where: str, errors: list[str]) -> None:
    if tgt.strip() == "":
        errors.append(f"{where}: blank tgt (annotate the row, or set reject=true to drop it)")
        return
    if not any(ord(ch) in HARAKAT for ch in tgt):
        errors.append(f"{where}: tgt has no harakat")
        return
    if strip_harakat(tgt) != seed_src:
        errors.append(
            f"{where}: strip_harakat(tgt) != src (marks only; no letter/spacing/punctuation edits)"
        )


def _load_manifest(path: Path) -> dict[str, object]:
    if not path.is_file():
        raise KitError(f"{path}: manifest file not found")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise KitError(f"{path}: invalid JSON ({exc})") from exc
    if not isinstance(data, dict):
        raise KitError(f"{path}: manifest must be a JSON object")
    return data


def _validate_manifest(
    manifest: Mapping[str, object],
    spec: CorpusSpec,
    seed_by_id: Mapping[str, Mapping[str, object]],
    manifest_path: Path,
) -> tuple[tuple[str, ...], dict[str, Mapping[str, object]], dict[str, tuple[str, str]]]:
    """Validate manifest structure against the seed; returns annotators, packet dicts, qc map."""
    errors: list[str] = []
    prefix = f"{manifest_path.name}: "
    if manifest.get("schema") != PACKET_SCHEMA:
        errors.append(f"{prefix}schema must be {PACKET_SCHEMA!r} (got {manifest.get('schema')!r})")
    if manifest.get("corpus") != spec.key:
        errors.append(f"{prefix}corpus must be {spec.key!r} (got {manifest.get('corpus')!r})")
    if manifest.get("metadata_fields") is not None and list(
        manifest.get("metadata_fields", [])
    ) != list(spec.metadata_fields):
        errors.append(
            f"{prefix}metadata_fields {manifest.get('metadata_fields')!r} do not match "
            f"corpus {spec.key!r} ({list(spec.metadata_fields)})"
        )
    if manifest.get("packet_columns") is not None and list(
        manifest.get("packet_columns", [])
    ) != packet_columns(spec):
        errors.append(
            f"{prefix}packet_columns {manifest.get('packet_columns')!r} do not match "
            f"corpus {spec.key!r} ({packet_columns(spec)})"
        )
    if not isinstance(manifest.get("seed_sha256"), str):
        errors.append(f"{prefix}seed_sha256 must be a string")

    raw_annotators = manifest.get("annotators")
    if not (
        isinstance(raw_annotators, list)
        and raw_annotators
        and all(isinstance(a, str) and a.strip() for a in raw_annotators)
    ):
        errors.append(f"{prefix}annotators must be a non-empty list of strings")
        annotators: tuple[str, ...] = ()
    else:
        annotators = tuple(str(a) for a in raw_annotators)
        if len(set(annotators)) != len(annotators):
            errors.append(f"{prefix}annotators contains duplicates")

    raw_packets = manifest.get("packets")
    packets_by_annotator: dict[str, Mapping[str, object]] = {}
    row_ids_by_annotator: dict[str, list[str]] = {}
    if not isinstance(raw_packets, list) or not raw_packets:
        errors.append(f"{prefix}packets must be a non-empty list")
    else:
        for index, raw in enumerate(raw_packets):
            if not isinstance(raw, dict):
                errors.append(f"{prefix}packets[{index}] must be an object")
                continue
            annotator = raw.get("annotator")
            filename = raw.get("file")
            row_ids = raw.get("row_ids")
            sha = raw.get("sha256")
            if not isinstance(annotator, str) or not annotator:
                errors.append(f"{prefix}packets[{index}].annotator must be a non-empty string")
                continue
            if annotator in packets_by_annotator:
                errors.append(f"{prefix}duplicate packet for annotator {annotator!r}")
                continue
            if (
                not isinstance(filename, str)
                or not filename
                or Path(filename).name != filename
                or "/" in filename
                or "\\" in filename
            ):
                errors.append(
                    f"{prefix}packets[{index}].file must be a bare file name (got {filename!r})"
                )
                continue
            if not isinstance(sha, str) or not sha:
                errors.append(f"{prefix}packets[{index}].sha256 must be a non-empty string")
            if not (
                isinstance(row_ids, list) and all(isinstance(rid, str) and rid for rid in row_ids)
            ):
                errors.append(f"{prefix}packets[{index}].row_ids must be a list of ids")
                continue
            if len(set(row_ids)) != len(row_ids):
                errors.append(f"{prefix}packets[{index}].row_ids contains duplicates")
                continue
            packets_by_annotator[annotator] = raw
            row_ids_by_annotator[annotator] = list(row_ids)

    if annotators and set(packets_by_annotator) != set(annotators):
        errors.append(
            f"{prefix}packets annotators {sorted(packets_by_annotator)} do not match "
            f"annotators {sorted(annotators)}"
        )

    raw_qc_ids = manifest.get("qc_ids")
    raw_qc_pairs = manifest.get("qc_pairs")
    qc_map: dict[str, tuple[str, str]] = {}
    if not isinstance(raw_qc_ids, list) or not all(
        isinstance(rid, str) and rid for rid in raw_qc_ids
    ):
        errors.append(f"{prefix}qc_ids must be a list of ids")
        raw_qc_ids = []
    if len(set(raw_qc_ids)) != len(raw_qc_ids):
        errors.append(f"{prefix}qc_ids contains duplicates")
    if not isinstance(raw_qc_pairs, list):
        errors.append(f"{prefix}qc_pairs must be a list")
        raw_qc_pairs = []
    for index, raw in enumerate(raw_qc_pairs):
        if not isinstance(raw, dict):
            errors.append(f"{prefix}qc_pairs[{index}] must be an object")
            continue
        rid = raw.get("id")
        annotator_1 = raw.get("annotator_1")
        annotator_2 = raw.get("annotator_2")
        if not (
            isinstance(rid, str) and isinstance(annotator_1, str) and isinstance(annotator_2, str)
        ):
            errors.append(f"{prefix}qc_pairs[{index}] needs string id/annotator_1/annotator_2")
            continue
        if rid in qc_map:
            errors.append(f"{prefix}duplicate qc_pairs id {rid!r}")
            continue
        if annotator_1 == annotator_2:
            errors.append(f"{prefix}qc_pairs row {rid!r} uses the same annotator twice")
        if annotator_1 not in annotators or annotator_2 not in annotators:
            errors.append(f"{prefix}qc_pairs row {rid!r} names an unknown annotator")
        if rid not in seed_by_id:
            errors.append(f"{prefix}qc_pairs row {rid!r} is not a seed row id")
        qc_map[rid] = (annotator_1, annotator_2)
    if set(raw_qc_ids) != set(qc_map):
        errors.append(f"{prefix}qc_ids and qc_pairs ids differ")

    if not errors:
        coverage: Counter = Counter()
        for annotator, row_ids in row_ids_by_annotator.items():
            for rid in row_ids:
                if rid not in seed_by_id:
                    errors.append(f"{prefix}packet {annotator!r} contains unknown row id {rid!r}")
                coverage[rid] += 1
        for rid in seed_by_id:
            if rid in qc_map:
                expected = 2
                annotator_1, annotator_2 = qc_map[rid]
                if rid not in row_ids_by_annotator.get(annotator_1, []):
                    errors.append(f"{prefix}QC row {rid!r} missing from packet {annotator_1!r}")
                if rid not in row_ids_by_annotator.get(annotator_2, []):
                    errors.append(f"{prefix}QC row {rid!r} missing from packet {annotator_2!r}")
            else:
                expected = 1
            if coverage[rid] != expected:
                errors.append(
                    f"{prefix}row id {rid!r} appears in {coverage[rid]} packet(s), "
                    f"expected {expected}"
                )
    if errors:
        raise KitError(errors)
    return annotators, packets_by_annotator, qc_map


def _validate_completed_packet(
    spec: CorpusSpec,
    annotator: str,
    path: Path,
    expected_ids: Sequence[str],
    seed_by_id: Mapping[str, Mapping[str, object]],
    qc_map: Mapping[str, tuple[str, str]],
) -> tuple[dict[str, dict[str, object]], dict[str, int], list[str]]:
    """Validate one completed packet; returns annotations keyed by row id."""
    errors: list[str] = []
    _header, rows, read_errors = read_table(path, packet_columns(spec))
    errors.extend(read_errors)
    if read_errors:
        return {}, {"rows": 0, "annotated": 0, "rejected": 0}, errors

    expected = set(expected_ids)
    seen: set[str] = set()
    annotations: dict[str, dict[str, object]] = {}
    annotated = rejected = 0
    for lineno, row in rows:
        rid = row.get("id", "").strip()
        where = f"{path}:{lineno}: row {rid or '<blank id>'!r}"
        if not rid:
            errors.append(f"{where}: empty row id")
            continue
        if rid in seen:
            errors.append(f"{where}: duplicate row id {rid!r}")
            continue
        seen.add(rid)
        if rid not in expected:
            errors.append(f"{where}: unexpected row id {rid!r} (not in assignment)")
            continue
        seed_row = seed_by_id.get(rid)
        if seed_row is None:
            errors.append(f"{where}: row id {rid!r} is not in the seed")
            continue

        if row.get("src", "") != str(seed_row["src"]):
            errors.append(f"{where}: src differs from the seed skeleton (src is read-only)")

        expected_qc = rid in qc_map
        qc_flag = _parse_flag(
            row.get("qc_double", ""),
            field="qc_double",
            where=where,
            errors=errors,
            allow_blank=False,
        )
        if qc_flag != expected_qc:
            errors.append(
                f"{where}: qc_double must be {'true' if expected_qc else 'false'} "
                f"for this row (got {row.get('qc_double', '')!r})"
            )

        reject = _parse_flag(
            row.get("reject", ""),
            field="reject",
            where=where,
            errors=errors,
            allow_blank=True,
        )
        metadata = _validate_metadata(spec, row, where=where, errors=errors, allow_blank=reject)
        tgt = row.get("tgt", "")
        notes = row.get("notes", "").strip()
        if reject:
            if tgt.strip() != "":
                errors.append(
                    f"{where}: reject=true requires tgt to be blank (do not patch the row)"
                )
            rejected += 1
        else:
            _validate_tgt(tgt, str(seed_row["src"]), where=where, errors=errors)
            annotated += 1
        annotations[rid] = {
            "annotator": annotator,
            "reject": reject,
            "tgt": tgt,
            "meta": metadata,
            "notes": notes,
        }

    missing = sorted(expected - seen)
    for rid in missing:
        errors.append(f"{path}: missing assigned row id {rid!r}")
    stats = {"rows": len(rows), "annotated": annotated, "rejected": rejected}
    return annotations, stats, errors


def _parse_adjudications(
    spec: CorpusSpec,
    path: Path,
    expected_ids: set[str],
    seed_by_id: Mapping[str, Mapping[str, object]],
) -> tuple[dict[str, dict[str, object]], list[str]]:
    errors: list[str] = []
    _header, rows, read_errors = read_table(path, adjudication_decision_columns(spec))
    errors.extend(read_errors)
    if read_errors:
        return {}, errors
    resolutions: dict[str, dict[str, object]] = {}
    seen: set[str] = set()
    for lineno, row in rows:
        rid = row.get("id", "").strip()
        where = f"{path}:{lineno}: row {rid or '<blank id>'!r}"
        if not rid:
            errors.append(f"{where}: empty row id")
            continue
        if rid in seen:
            errors.append(f"{where}: duplicate row id {rid!r}")
            continue
        seen.add(rid)
        if rid not in expected_ids:
            errors.append(f"{where}: unexpected adjudication row id {rid!r}")
            continue
        seed_row = seed_by_id[rid]
        adjudicator = row.get("adjudicator", "").strip()
        if not adjudicator:
            errors.append(f"{where}: adjudicator is required")
        reject = _parse_flag(
            row.get("reject", ""),
            field="reject",
            where=where,
            errors=errors,
            allow_blank=True,
        )
        metadata = _validate_metadata(spec, row, where=where, errors=errors, allow_blank=reject)
        tgt = row.get("tgt", "")
        notes = row.get("notes", "").strip()
        if reject:
            if tgt.strip() != "":
                errors.append(f"{where}: reject=true requires tgt to be blank")
        else:
            _validate_tgt(tgt, str(seed_row["src"]), where=where, errors=errors)
        resolutions[rid] = {
            "adjudicator": adjudicator,
            "reject": reject,
            "tgt": tgt,
            "meta": metadata,
            "notes": notes,
        }
    for rid in sorted(expected_ids - seen):
        errors.append(f"{path}: missing adjudication row id {rid!r}")
    return resolutions, errors


def _combine_notes(first: str, second: str) -> str:
    notes: list[str] = []
    for note in (first, second):
        if note and note not in notes:
            notes.append(note)
    return " | ".join(notes)


def _gold_row(
    spec: CorpusSpec,
    seed_row: Mapping[str, object],
    *,
    tgt: str,
    meta: Mapping[str, str],
    annotator: str,
    notes: str,
) -> dict[str, object]:
    row: dict[str, object] = {
        "id": str(seed_row["id"]),
        "src": str(seed_row["src"]),
        "tgt": tgt,
    }
    for field in spec.metadata_fields:
        row[field] = meta[field]
    row["source"] = str(seed_row["source"])
    for field in spec.provenance_fields:
        if field in seed_row:
            row[field] = seed_row[field]
    row["annotator"] = annotator
    row["notes"] = notes
    return row


def _slice_stats(spec: CorpusSpec, rows: Sequence[Mapping[str, object]]) -> dict[str, object]:
    counts = {field: Counter() for field in spec.metadata_fields}
    marks = letters = 0
    for row in rows:
        for field in spec.metadata_fields:
            counts[field][str(row[field])] += 1
        tgt = str(row["tgt"])
        marks += sum(1 for ch in tgt if ord(ch) in HARAKAT)
        letters += sum(1 for ch in tgt if ord(ch) not in HARAKAT and ch.isalpha())
    return {
        "rows": len(rows),
        "split": {
            field: {key: counts[field][key] for key in sorted(counts[field])}
            for field in spec.metadata_fields
        },
        "harakat_marks": marks,
        "letters": letters,
        "density": round(marks / max(1, letters), 4),
    }


def _queue_record(
    spec: CorpusSpec,
    seed_row: Mapping[str, object],
    annotator_1: str,
    ann_1: Mapping[str, object],
    annotator_2: str,
    ann_2: Mapping[str, object],
) -> dict[str, str]:
    record: dict[str, str] = {"id": str(seed_row["id"]), "src": str(seed_row["src"])}
    for suffix, annotator, annotation in (
        ("1", annotator_1, ann_1),
        ("2", annotator_2, ann_2),
    ):
        record[f"annotator_{suffix}"] = annotator
        record[f"reject_{suffix}"] = "true" if annotation["reject"] else "false"
        record[f"tgt_{suffix}"] = str(annotation["tgt"])
        meta = annotation["meta"]
        assert isinstance(meta, Mapping)
        for field in spec.metadata_fields:
            record[f"{field}_{suffix}"] = str(meta.get(field, ""))
    record["reject"] = ""
    record["tgt"] = ""
    for field in spec.metadata_fields:
        record[field] = ""
    record["adjudicator"] = ""
    record["notes"] = ""
    return record


@dataclass(frozen=True)
class MergeOutcome:
    exit_code: int
    report: dict[str, object]
    queue_path: Path | None = None


def merge_packets(
    manifest_path: Path,
    out_path: Path,
    *,
    packets_dir: Path | None = None,
    adjudications_path: Path | None = None,
    adjudication_out_path: Path | None = None,
    report_path: Path | None = None,
    seed_file: Path | None = None,
) -> MergeOutcome:
    """Validate completed packets and merge into the gold-slice JSONL."""
    manifest_path = Path(manifest_path)
    out_path = Path(out_path)
    manifest = _load_manifest(manifest_path)
    corpus = manifest.get("corpus")
    if not isinstance(corpus, str) or corpus not in CORPORA:
        raise KitError(
            f"{manifest_path.name}: unknown corpus {corpus!r}; choices: {sorted(CORPORA)}"
        )
    spec = CORPORA[corpus]

    raw_seed_path = manifest.get("seed_path")
    if seed_file is not None:
        seed_path = Path(seed_file)
    elif isinstance(raw_seed_path, str) and Path(raw_seed_path).is_absolute():
        seed_path = Path(raw_seed_path)
    elif isinstance(raw_seed_path, str) and raw_seed_path:
        seed_path = REPO / raw_seed_path
    else:
        raise KitError(f"{manifest_path.name}: seed_path must be a non-empty string")
    if not seed_path.is_file():
        raise KitError(
            f"{seed_path}: seed file not found (pass --seed-file if the seed lives elsewhere)"
        )
    expected_sha = manifest.get("seed_sha256")
    actual_sha = sha256_file(seed_path)
    if isinstance(expected_sha, str) and actual_sha != expected_sha:
        raise KitError(
            f"{seed_path}: seed sha256 does not match the manifest "
            f"(manifest {expected_sha}; file {actual_sha}); regenerate the packets"
        )

    seed_rows = load_seed(seed_path, spec)
    seed_by_id = {str(row["id"]): row for row in seed_rows}
    annotators, packets_by_annotator, qc_map = _validate_manifest(
        manifest, spec, seed_by_id, manifest_path
    )

    directory = Path(packets_dir) if packets_dir is not None else manifest_path.parent
    packet_annotations: dict[str, dict[str, dict[str, object]]] = {}
    packet_stats: dict[str, dict[str, int]] = {}
    errors: list[str] = []
    for annotator in annotators:
        packet = packets_by_annotator[annotator]
        path = directory / str(packet["file"])
        annotations, stats, packet_errors = _validate_completed_packet(
            spec,
            annotator,
            path,
            [str(rid) for rid in packet["row_ids"]],
            seed_by_id,
            qc_map,
        )
        packet_annotations[annotator] = annotations
        packet_stats[annotator] = stats
        errors.extend(packet_errors)
    if errors:
        raise KitError(errors)

    qc_agree = 0
    qc_both_rejected = 0
    qc_disagree = 0
    non_qc_rejected = 0
    kept: dict[str, dict[str, object]] = {}
    disagreements: list[tuple[str, str, dict[str, object], str, dict[str, object]]] = []

    for seed_row in sorted(seed_rows, key=lambda row: str(row["id"])):
        rid = str(seed_row["id"])
        if rid in qc_map:
            annotator_1, annotator_2 = qc_map[rid]
            ann_1 = packet_annotations[annotator_1][rid]
            ann_2 = packet_annotations[annotator_2][rid]
            if ann_1["reject"] and ann_2["reject"]:
                qc_both_rejected += 1
                continue
            if ann_1["reject"] or ann_2["reject"]:
                qc_disagree += 1
                disagreements.append((rid, annotator_1, ann_1, annotator_2, ann_2))
                continue
            meta_1 = ann_1["meta"]
            meta_2 = ann_2["meta"]
            assert isinstance(meta_1, Mapping) and isinstance(meta_2, Mapping)
            same_meta = all(meta_1[f] == meta_2[f] for f in spec.metadata_fields)
            if ann_1["tgt"] == ann_2["tgt"] and same_meta:
                qc_agree += 1
                kept[rid] = _gold_row(
                    spec,
                    seed_row,
                    tgt=str(ann_1["tgt"]),
                    meta={f: str(meta_1[f]) for f in spec.metadata_fields},
                    annotator=f"{annotator_1}+{annotator_2}",
                    notes=_combine_notes(str(ann_1["notes"]), str(ann_2["notes"])),
                )
            else:
                qc_disagree += 1
                disagreements.append((rid, annotator_1, ann_1, annotator_2, ann_2))
        else:
            annotator = next(a for a in annotators if rid in packet_annotations[a])
            ann = packet_annotations[annotator][rid]
            if ann["reject"]:
                non_qc_rejected += 1
                continue
            meta = ann["meta"]
            assert isinstance(meta, Mapping)
            kept[rid] = _gold_row(
                spec,
                seed_row,
                tgt=str(ann["tgt"]),
                meta={f: str(meta[f]) for f in spec.metadata_fields},
                annotator=annotator,
                notes=str(ann["notes"]),
            )

    qc_rows = len(qc_map)
    agreement_rate = round((qc_agree + qc_both_rejected) / qc_rows, 6) if qc_rows else None

    adjudicated_accepted = 0
    adjudicated_rejected = 0
    resolutions: dict[str, dict[str, object]] = {}
    if adjudications_path is not None:
        resolutions, adjudication_errors = _parse_adjudications(
            spec, Path(adjudications_path), {item[0] for item in disagreements}, seed_by_id
        )
        if adjudication_errors:
            raise KitError(adjudication_errors)

    pending = 0
    for rid, _a1, _ann1, _a2, _ann2 in disagreements:
        if rid not in resolutions:
            pending += 1
            continue
        resolution = resolutions[rid]
        if resolution["reject"]:
            adjudicated_rejected += 1
            continue
        metadata = resolution["meta"]
        assert isinstance(metadata, Mapping)
        kept[rid] = _gold_row(
            spec,
            seed_by_id[rid],
            tgt=str(resolution["tgt"]),
            meta={f: str(metadata[f]) for f in spec.metadata_fields},
            annotator=str(resolution["adjudicator"]),
            notes=str(resolution["notes"]),
        )
        adjudicated_accepted += 1

    status = "needs_adjudication" if pending else "ok"
    report: dict[str, object] = {
        "schema": PACKET_SCHEMA,
        "corpus": spec.key,
        "status": status,
        "manifest_sha256": sha256_file(manifest_path),
        "seed_sha256": actual_sha,
        "packets": [
            {
                "annotator": annotator,
                "file": str(packets_by_annotator[annotator]["file"]),
                "sha256": sha256_file(directory / str(packets_by_annotator[annotator]["file"])),
                "rows": packet_stats[annotator]["rows"],
                "annotated": packet_stats[annotator]["annotated"],
                "rejected": packet_stats[annotator]["rejected"],
            }
            for annotator in annotators
        ],
        "qc": {
            "rows": qc_rows,
            "agree": qc_agree,
            "both_rejected": qc_both_rejected,
            "disagree": qc_disagree,
            "agreement_rate": agreement_rate,
            "agreement_metric": "(agree + both_rejected) / qc_rows",
        },
        "adjudication": {
            "queue_rows": len(disagreements),
            "resolved": adjudicated_accepted + adjudicated_rejected,
            "accepted": adjudicated_accepted,
            "rejected": adjudicated_rejected,
            "pending": pending,
        },
        "rejected": {
            "non_qc": non_qc_rejected,
            "qc_both": qc_both_rejected,
            "adjudicated": adjudicated_rejected,
            "total": non_qc_rejected + qc_both_rejected + adjudicated_rejected,
        },
        "slice": None,
    }

    queue_path: Path | None = None
    if pending:
        queue_path = (
            Path(adjudication_out_path)
            if adjudication_out_path is not None
            else out_path.with_suffix(".adjudication.csv")
        )
        queue_records = [
            _queue_record(spec, seed_by_id[rid], a1, ann1, a2, ann2)
            for rid, a1, ann1, a2, ann2 in disagreements
        ]
        queue_path.parent.mkdir(parents=True, exist_ok=True)
        write_csv(queue_path, adjudication_columns(spec), queue_records)
    else:
        slice_rows = [
            kept[str(row["id"])]
            for row in sorted(seed_rows, key=lambda row: str(row["id"]))
            if str(row["id"]) in kept
        ]
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in slice_rows),
            encoding="utf-8",
        )
        report["slice"] = _slice_stats(spec, slice_rows)

    if report_path is not None:
        _write_text(
            Path(report_path),
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        )
    return MergeOutcome(
        exit_code=2 if pending else 0,
        report=report,
        queue_path=queue_path,
    )
