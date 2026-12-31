# Annotation packets — OTA / Pashto eval slices (WO96, WO98)

**Status: owner-approved, packets staged.** On 2026-12-31 the owner
approved the R2 license decisions and annotation budget (issue #534) and
the R4 design and annotation budget (issue #536). Annotation packets for
both seed kits (annotator slots A1/A2, seed 2026) are staged on the
training bucket at `isx-training:/wo96-ota-annotation-packets/` and
`isx-training:/wo98-pus-annotation-packets/`, each with the annotator
README, adjudication plan, assignment manifest and SHA256SUMS. No
annotations have been returned and no gold slice exists yet, so nothing
here is a claim that annotations or a gold eval exist.

The annotation law itself lives in the committed guidelines:

- `docs/annotation/ota-eval-slice-guidelines.md` (R2, issue #534)
- `docs/annotation/pashto-eval-slice-guidelines.md` (R4, issue #536)

The packet generator embeds the relevant guidelines verbatim in each
package's `README.md`.

## Commands

### 1. Generate packets

```sh
# Ottoman Turkish (378 seed skeletons)
python3 scripts/make_annotation_packets.py --corpus ota \
    --out packets/ota --annotators A1 A2 --seed 2026

# Pashto (500 seed skeletons)
python3 scripts/make_annotation_packets.py --corpus pashto \
    --out packets/pashto --annotators A1 A2 --seed 2026
```

`--out` must be a fresh (or empty) directory; pass `--force` to overwrite the
generated files in a non-empty one. The generator writes a `.gitignore` (`*`)
into the output directory so the generated corpus text is never committed;
put the output outside the repository or in a gitignored location. The
committed seeds stay in `corpora/ota-eval-slice/` and
`corpora/pashto-eval-slice/`.

Each generated package contains:

| file | contents |
|---|---|
| `<corpus>-<annotator>.csv` | one packet per annotator (see columns below) |
| `README.md` | annotator instructions + the committed guidelines verbatim |
| `adjudication-plan.md` | stratified QC row list and adjudication workflow |
| `assignment-manifest.json` | counts, row ids, annotators, sha256s — no corpus text |
| `.gitignore` | `*`, so the generated directory is never committed |

Options:

- `--annotators A1 A2 ...` — annotator ids (used in file names; `[A-Za-z0-9._-]`).
  Double annotation requires at least two annotators; use `--qc-fraction 0`
  for a single-annotator pilot.
- `--qc-fraction 0.1` — fraction of rows double-annotated (default 10%,
  stratified). `--seed N` — deterministic sampling/assignment seed (default 0).
- `--seed-file PATH` — override the seed file (for synthetic fixtures/testing);
  the manifest pins the seed sha256 either way.

Determinism: the same corpus, seed, annotator list and QC fraction produce
byte-identical files. QC rows are picked per stratum by
`sha256(seed|corpus|stratum|row_id)` rank (largest-remainder allocation of
`round(total × qc_fraction)`), so `--seed` resamples reproducibly:

- **ota** strata: UD source split (`test` 296 rows, `train` 82 rows).
- **pashto** strata: source sentence length band (`short` <30, `medium`
  30-49, `long` >=50).

Each QC row appears in two packets with `qc_double=true`; the manifest records
`qc_pairs` (row id, annotator 1, annotator 2). Primary rows are balanced
round-robin; second-pass QC assignments are balanced across annotators.

### Packet columns

| column | edit | meaning |
|---|---|---|
| `id` | read-only | stable row id from the seed |
| `src` | read-only | undiacritized skeleton; `strip_harakat(tgt)` must equal it |
| `tgt` | **fill** | vocalized target (blank in the generated packet) |
| `era`, `register` (ota) / `dialect`, `register` (pashto) | **fill** | row metadata from the guidelines' vocabularies |
| `aid_latin_reference` (ota only) | read-only aid | UD Latin transcription; reference only, never gold, never copied into the gold slice |
| `qc_double` | read-only | `true` = double-annotated row |
| `reject` | fill (optional) | `true` drops the row under the guidelines; keep `tgt` blank |
| `notes` | fill (optional) | free-text annotator notes |

Packets are UTF-8 CSV with a BOM and comma separator (spreadsheet-friendly).
Annotators fill `tgt`, the metadata columns, optional `reject` and `notes`,
and return the file with the same name. Column names, row ids, `src`, aids
and `qc_double` are validated by the merge.

### 2. Merge completed packets

```sh
# OTA
python3 scripts/merge_annotation_packets.py \
    --manifest packets/ota/assignment-manifest.json \
    --packets-dir packets/ota \
    --out /tmp/ota-gold.jsonl \
    --report /tmp/ota-merge-report.json

# Pashto
python3 scripts/merge_annotation_packets.py \
    --manifest packets/pashto/assignment-manifest.json \
    --packets-dir packets/pashto \
    --out /tmp/pashto-gold.jsonl \
    --report /tmp/pashto-merge-report.json
```

`--packets-dir` defaults to the manifest's directory and is where the
completed CSVs (with their manifest file names) live — point it at the
returned-files directory if annotators sent files elsewhere.

Before writing anything, merge validates every packet:

- required columns present, no duplicate or ragged rows;
- row-id coverage matches the manifest exactly (no missing, extra or duplicate ids);
- `src` matches the seed skeleton; `qc_double` matches the assignment;
- metadata values are in the guidelines' vocabularies;
- accepted rows have non-blank `tgt` (blank-target check), at least one
  harakat, and `strip_harakat(tgt) == src`;
- `reject=true` rows must keep `tgt` blank.

Exit codes: `0` = merged slice written; `1` = validation/usage error (no
outputs written; logs carry ids, line numbers and rule names only, never
corpus text); `2` = adjudication required.

Output JSONL matches the exact schema accepted by the committed validators:
`id`, `src`, `tgt`, metadata fields, `source`, seed provenance (for OTA
`latin_reference`; for Pashto `cv_sentence_id`, `cv_up_votes`), `annotator`,
`notes`. Single-annotated rows carry their annotator id; agreeing QC rows
carry `<annotator_1>+<annotator_2>`.

The optional `--report` JSON records counts only: packet sha256s (received
files), QC agreement (`(agree + both_rejected) / qc_rows`), adjudication queue
counts, rejected counts, and the slice's metadata split and harakat density.

### 3. Adjudication of QC disagreements

If the two annotators on a QC row disagree (different `tgt` or metadata, or
one rejects while the other annotates), merge does **not** write the slice:
it writes an adjudication queue CSV (default:
`<out>.adjudication.csv`, or `--adjudication-out PATH`) and exits `2`.

The queue shows both annotations side by side and leaves decision columns
blank: `reject`, `tgt`, the metadata columns, `adjudicator`, `notes`. An
adjudicator fills those (set `reject=true` with blank `tgt` to drop the row,
or give the final `tgt` + metadata and their id) and reruns:

```sh
python3 scripts/merge_annotation_packets.py \
    --manifest packets/ota/assignment-manifest.json \
    --packets-dir packets/ota \
    --adjudications packets/ota/adjudication-queue.csv \
    --out /tmp/ota-gold.jsonl
```

Both annotators rejecting a QC row drops it directly (counted as
`qc_both_rejected`); non-QC `reject=true` rows and adjudicated rejections are
dropped, never patched. Re-run until merge exits `0`.

### 4. Validate the merged slice

```sh
python3 scripts/validate_ota_eval_slice.py /tmp/ota-gold.jsonl
python3 scripts/validate_pashto_eval_slice.py /tmp/pashto-gold.jsonl
```

The validators are unchanged; the merge emits their exact input format (the
test suite validates synthetic merged fixtures with both validators). They
refuse missing fields, harakat in `src`, `strip_harakat(tgt) != src`, `tgt`
with no marks, unknown metadata, duplicate ids/srcs and malformed JSON.

## Tests

```sh
PYTHONPATH=src python -m pytest tests/test_annotation_packets.py -v
```

Tests use synthetic dummy rows only (no real corpus text) and cover packet
layout, deterministic generation, stratified QC allocation, manifest/report
contents (no corpus text in manifest/report/logs), blank-target and coverage
checks, every annotation-law rejection, QC agreement, metadata disagreement,
adjudication accept/reject flows, rejection handling, seed-tamper detection,
relocated packets, and an end-to-end CLI run through both scripts and the
OTA validator.

## Files

- `scripts/annotation_packets.py` — shared corpus specs, deterministic
  assignment, packet generation, validation and merge core.
- `scripts/make_annotation_packets.py` — generator CLI.
- `scripts/merge_annotation_packets.py` — merge/adjudication CLI.
- `tests/test_annotation_packets.py` — synthetic tests.
- `corpora/ota-eval-slice/seed-candidates.jsonl`,
  `corpora/pashto-eval-slice/seed-candidates.jsonl` — the committed seeds
  (candidates only, not gold).
