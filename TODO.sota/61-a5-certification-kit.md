# WO61 — A5: third-party conformance certification kit

Status: **PARTIAL** — the model-id self-certification kit is shipped
(`tools/certify.py`, levels L0–L3 for one model id; commit 6dcc2e8,
2026-10-29). The runtime / map-corpus certification path is the
OUTLINE below: concrete and testable, not yet implemented.
Depends: WO58/WO59/WO60 for L3 content (WO59 checker shipped ruby#816;
WO60 = `docs/IS-1-v2.md` + vectors ruby#931).

## 1. Levels and object classes

Level-additive: each level's checks are a superset contract; a runtime
is certified at the highest level whose checks all pass on the pinned
kit version.

| level | name | what is checked | pass criterion |
|---|---|---|---|
| L0 | parse | ISC grammar conformance: the positive corpus (all maps + libs of the pinned maps release) parses; the negative fixtures are rejected (stray identifier in a stage body, `run downcase`, truncated string, unbalanced brace, trailing garbage) | 100% positive parse (489/489 at maps v3.3.5: 481 maps + 8 libs); 100% negative reject; named parse error, no crash |
| L1 | embedded tests | every map's `tests { "in" -> "out" }` rows execute and match; `transliterate` never runs them (IS-1 v2 §11) | all rows pass; 481/481 system maps carry tests (maps CI gate) |
| L2 | frozen vectors | the frozen conformance sets: IS-1 semantic vectors (the `tst-*` vectors of interscript-ruby `spec/isc/semantics_spec.rb`, published as a machine-readable bundle) + model conformance vectors (`conformance/*-vectors.json`: single-row-greedy, byte-exact) + negative vectors with named errors (missing stage, unresolved alias, run cycle, ML provisioning) | byte-exact output on every positive vector; named error class/kind contract on every negative vector |
| L3 | cross-runtime parity | the distinguishing corpora of WO59 + the golden capture (interscript-rs `tests/golden/isc-wf0.jsonl`: 16,322 rows / 453 maps) replayed; any divergence has a written ruling or a fix | 100% agreement with the reference on the pinned golden + distinguishing set |

Object classes:

- **runtime certification** (ruby / ts / py / rs, or any third-party
  implementation): L0–L3 above.
- **model certification** (a model id / artifact): the existing
  `tools/certify.py` — L0 index resolution + sha256, L1 frozen vectors
  present, L2 reference-loader byte-exact replay, L3 torch-vs-artifact
  parity (>= 500 rows, shipped decode mode).
- **map-corpus certification** (a corpus release): every `.isc` parses
  (L0) and every system map's embedded tests pass (L1), plus the
  invertibility ledger (`maps docs/coverage/invertibility-ledger.json`)
  is key-equal to the corpus stems and byte-stable (already a maps CI
  gate).

## 2. Kit package (GitHub Releases only — data channel law)

One kit release = pinned inputs + sha256 sidecars (never
raw.githubusercontent):

- `isc-positive-<maps-version>.tar.gz` (maps + libs `.isc`) + `.sha256`
- `isc-negative-fixtures-<kit-version>.json` — `{name, source,
  expected_kind: "parse_error"|"map_logic_error"|"alias_error"}` + `.sha256`
- `isc-semantics-vectors-<is1-version>.json` + `.sha256` — generated
  from the reference vector suite; schema
  `{schema: "interscript.conformance.v1", is1_version, vectors: [{id,
  kind: "positive"|"negative", map, input, expected?, error?}]}`
- `models-conformance-index-<index-version>.json` — the `conformance/`
  vector files + `models.yaml` ids + sha256 (existing)
- `runner-spec.md`, a reference runner (e.g. `isxml certify <runtime>`
  or a standalone script), and the JSON report schema.

## 3. Self-certification report (machine-checkable)

```json
{
  "schema": "interscript.certification.v1",
  "runtime": {"name": "interscript-py", "version": "0.3.6", "commit": "..."},
  "kit": {"version": "...", "sha256": "..."},
  "level": "L2",
  "levels": {
    "L0": {"pass": true, "positive": {"passed": 489, "total": 489},
           "negative": {"passed": 5, "total": 5}},
    "L1": {"pass": true, "maps": 481, "rows_passed": 0, "rows_total": 0},
    "L2": {"pass": true, "vectors_passed": 0, "vectors_total": 0,
           "mismatches": []},
    "L3": {"pass": null, "note": "run the WO59 harness + golden capture"}
  }
}
```

Validation rule: a report is accepted only when `level` is the highest
level with `levels[level].pass == true` and every lower level is true.
Runner exit code 0 = certified at `level`; 1 = L0 failure; 2 = L1; 3 = L2.

## 4. Acceptance (testable)

1. Kit release published with the artifacts above + sidecars (the
   runner verifies each sha256 before use); report schema + validator
   committed with tests.
2. A reference runner runs inside a bare container with only the kit
   release + the runtime under test (no repo checkout).
3. Our three must-ship runtimes self-certify with committed/linked
   reports: ruby, ts, py at **L3**; rs at L3 for the surface it
   implements (its ML-funcall slice is declared out of scope in the
   report, not silently skipped).
4. The map-corpus certificate passes for the shipped maps release
   (maps v3.3.5: 489/489 parse, 481/481 embedded-test suites, ledger
   byte-stable).
5. `tools/certify.py` model path remains the model certificate; its L3
   step must be wired to the parity harness record (today the report
   prints `pass: null` with a manual instruction).

## 5. Current state (2026-12-31)

- Model path: `tools/certify.py` exists (6dcc2e8): L0 index resolution
  + sha256, L1 fixture presence, L2 byte-exact replay through the
  reference loader, L3 caller-supplied parity verdict. No test in this
  repo drives `certify.py` end-to-end yet.
- Runtime path: this outline — no vector bundle, runner, or report
  schema yet.
- Inputs available: IS-1 v2 vectors (interscript-ruby#931;
  `semantics_spec.rb` 34 examples), `conformance/*.json` model vectors
  + C1 matrix (WO71 DONE), WO59 equivalence checker (ruby#816), golden
  capture 16,322 rows / 453 maps (interscript-rs
  `tests/golden/isc-wf0.jsonl`), maps CI parse gate (489/489).
