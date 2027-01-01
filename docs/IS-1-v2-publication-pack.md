# IS-1 v2 — D2 publication pack (owner-held tag/version)

Status: **PREPARED FOR OWNER DECISION** — assembled for
interscript-models#614 (WO74/D2); updated 2027-01-01 after the owner
ruled §15 item 6 (Option B, #613). This pack prepares the publication
inputs and chooses **no version number and no tag**: the exact
version, tag, PDF/HTML artifacts and citation placement are
owner-held. The normative text is `docs/IS-1-v2.md` (DRAFT v2).

## 1. §15 status snapshot

All six engineering items are fixed (items 1–5 merged; item 6 resolved
by the owner ruling of 2027-01-01, Option B); item 7 is this
publication gate.

| item | subject | status | merged PRs |
|---|---|---|---|
| 1 | Strict-parse sync for the PG grammar (TS/Py parsers + PG artifact) | FIXED | models#607, interscript-ruby#932, interscript-ts#202 |
| 2 | Dependency alias scoping and the qualified form in TS/Py | FIXED | models#607, interscript-ruby#932, interscript-ts#202 |
| 3 | `reverse` / `strip` / `swapcase` stage directives | FIXED | models#607, interscript-ruby#932 |
| 4 | `to` fn literal inside a parallel block (R10.2) | FIXED | models#608, interscript-ruby#933, interscript-ts#203, interscript-rs#106 |
| 5 | `word_boundary` / `non_boundary` primitives (R7.2/R7.3) | FIXED | models#608, interscript-ruby#933, interscript-ts#203, interscript-rs#106 |
| 6 | ML adapter provisioning cross-runtime | RESOLVED — owner-approved 2027-01-01, Option B (normative §12 R12.6 / §14); TS divergences fixed in interscript-ts#206 | models#644 (ruling), interscript-ts#206 |
| 7 | Publication (WO74/D2) | OPEN — this pack | this document; tag, artifacts and citation owner-held |

Notes:

- Items 1–3 were merged 2026-12-31 UTC and recorded as the
  2027-01-01 cross-runtime sync in `docs/IS-1-v2.md` §15 and §14.
- Items 4–5 were merged 2026-12-31 UTC and recorded as the 2027-01-01
  semantics-fix follow-up in §15 and §14.
- Item 6 was ruled **Option B** by the owner on 2027-01-01 (#613): the
  Ruby synchronous provisioning contract and the named per-runtime
  errors are normative, with the R12.3 resolution order normative
  whenever an ML call executes. The ruling is folded into §12 (R12.6),
  §14 and §15 item 6. The two audit divergences are fixed in
  interscript-ts#206: a bare `rababa` on `transliterateAsync` raises
  `MapLogicError: rababa requires config:` (no `"200"` default), and
  the wasm boundary maps the rs `Unsupported` to
  `UnsupportedOperationError` (not `IscLoadError`). The Python
  subtree's host-mounted handler and missing built-in `rababa` config
  resolution are recorded as a per-runtime limit under Option B.
- Item 7 (this pack) is the only remaining gate; the tag, release
  artifacts and citation are owner-held and not created here.

## 2. Certification-kit inventory (WO61 A5)

WO61 status is **PARTIAL** (`TODO.sota/61-a5-certification-kit.md`).

### 2.1 What exists

| object class | kit path | state |
|---|---|---|
| model certificate (a model id / artifact) | `tools/certify.py` | shipped: L0 index resolution + sha256; L1 frozen vectors present; L2 reference-loader byte-exact replay; L3 caller-supplied parity verdict (currently `pass: null`). No test in this repo drives it end to end. |
| runtime certificate (ruby / ts / py / rs or third party) | `TODO.sota/61-a5-certification-kit.md` §1–§4 | outline only: no vector bundle, runner or report schema shipped yet. |
| map-corpus certificate (a corpus release) | `TODO.sota/61-a5-certification-kit.md` §1 | parse gate + embedded tests + invertibility ledger (all existing CI/data gates; no packaged certificate). |

### 2.2 Certification inputs available today

- **IS-1 v2 semantic vectors** — `interscript-ruby`
  `spec/isc/semantics_spec.rb`: 43 examples on origin/main `c6c3a3e`,
  vectors `tst-*` (stage composition, contexts, item algebra, aliases,
  runs, boundary synonyms, fn literals, embedded tests, strict parse,
  ML provisioning); `spec/isc/fail_loud_spec.rb` (12 examples);
  `spec/interscript/ml/rababa_model_id_spec.rb` (5 examples);
  `spec/interscript/isc/wf1_grammar_spec.rb`. The ML provisioning
  vector is the `SecrystAdapter` unknown-model-id `RegistryError`
  example in `semantics_spec.rb`.
- **Model conformance vectors** — `conformance/*-vectors.json`,
  12 files / 4,964 rows (verified 2027-01-01):

  | file | model | rows |
  |---|---|---|
  | `fas-diac-base-vectors.json` | fas-diac-base-1.0 | 11 |
  | `fas-vocalized-base-1.0-vectors.json` | fas-vocalized-base-1.0 | 600 |
  | `fas-vocalized-poetry-1.0-vectors.json` | fas-vocalized-poetry-1.0 | 600 |
  | `heb-vocalized-plane-3.0-vectors.json` | heb-vocalized-plane-3.0 | 600 |
  | `khm-phonemic-vectors.json` | khm-phonemic-1.0 | 12 |
  | `multi-vocalized-base-1.0-vectors.json` | multi-vocalized-base-1.0 | 1893 |
  | `tha-g2p-lex-vectors.json` | tha-g2p-lex-1.0 | 12 |
  | `tha-phonemic-vectors.json` | tha-phonemic-1.0 | 12 |
  | `urd-diac-base-vectors.json` | urd-diac-base-1.0 | 12 |
  | `urd-g2p-base-vectors.json` | urd-g2p-base-1.0 | 12 |
  | `urd-vocalized-2.0-vectors.json` | urd-vocalized-2.0 | 600 |
  | `urd-vocalized-2.1-vectors.json` | urd-vocalized-2.1 | 600 |

- **Golden capture** — `interscript-rs` `tests/golden/isc-wf0.jsonl`:
  16,322 rows / 453 maps (recounted 2027-01-01).
- **Cross-runtime equivalence** — WO59 equivalence checker
  (interscript-ruby#816); WO71 C1 model × runtime conformance matrix
  green.
- **Corpus parse gate** — maps origin/main `dcd18f0` (491 maps + 8
  libs): 499/499 `.isc` parse across Ruby 3.4.13/4.0.7/4.1.0,
  TypeScript and Python (489 direct + 10 ISC-WF-1 `use` maps via the
  dependency resolver); earlier gate 489/489 (2026-12-31 maps CI run
  52971995739, maps `42b93d9`).
- **Map-corpus ledger** — `interscript/maps`
  `docs/coverage/invertibility-ledger.json` present (236,476 bytes).
- **Spec text context** — `interscript/maps docs/isc-wf-1.md`
  (ISC-WF-1 extension, 12,249 bytes) and this repo's `SPEC.md` §6
  (map-level model config keys).

### 2.3 Kit gaps to note

- Runtime kit: no `interscript.conformance.v1` vector bundle, runner,
  report schema or per-runtime report exists yet (WO61 outline only).
- `conformance/CONFORMANCE.md` "What ships here" table lists only
  `urd-diac-base-vectors.json` while 12 vector files ship — refresh
  the table (or point at the directory) before citing the kit.
- `tools/certify.py` L3 always prints `pass: null` (caller-supplied);
  no repo test drives `tools/certify.py`.
- If a future revision adopts an Option A2-style unification (one
  contract with a runtime-declared ML surface), the WO61 report schema
  needs an ML-surface field (sync / async / mounted / unsupported) and
  a provisioning vector set per declared surface. Not required under
  the Option B ruling.

## 3. Citation block (draft — owner inserts after tagging)

WO74 requires the BibTeX citation to render in the README and the site
spec page. Neither placement is made by this pack. Placeholders
`<OWNER-SET-VERSION>`, `<OWNER-SET-TAG>` and `<OWNER-SET-YEAR>` are
intentionally unresolved; no version or tag is proposed here.

Release citation (substitute the owner's values at tag time):

```bibtex
@misc{interscript_is1_v2,
  author       = {{Interscript Project}},
  title        = {{IS-1 v2: The ISC Language Specification (Normative Semantics)}},
  year         = {<OWNER-SET-YEAR>},
  howpublished = {Interscript Project, spec release <OWNER-SET-VERSION>},
  url          = {https://github.com/interscript/interscript-models/blob/<OWNER-SET-TAG>/docs/IS-1-v2.md},
  note         = {Tag <OWNER-SET-TAG>; PDF/HTML artifacts attached to the release}
}
```

Draft citation usable before a tag exists (points at `main`, marked
DRAFT):

```bibtex
@misc{interscript_is1_v2_draft,
  author       = {{Interscript Project}},
  title        = {{IS-1 v2: The ISC Language Specification (Normative Semantics)}},
  year         = {2027},
  howpublished = {Interscript Project, draft},
  url          = {https://github.com/interscript/interscript-models/blob/main/docs/IS-1-v2.md},
  note         = {DRAFT; spec release version and tag are owner-held}
}
```

## 4. Pre-publication checklist

### Owner decisions (blocking)

- [x] Rule §15 item 6: **resolved 2027-01-01 as Option B**
      (owner-approved). Folded into `docs/IS-1-v2.md` §12 (R12.6) and
      §14; §15 item 6 closed.
- [ ] Set the exact version string and git tag (owner-held; WO74
      records `v2.0` as its working candidate — this pack picks none).
- [ ] Set the release year/date used in the citation.
- [ ] Decide whether the spec release also carries an archival
      DOI/archive copy (not currently planned in WO74).
- [ ] Build the PDF/HTML artifacts from `docs/IS-1-v2.md` and attach
      them to the tagged release.
- [ ] Insert the citation block in README and on the site spec page
      (`interscript.github.io` `src/pages/docs/isc-language.astro`).

### Engineering checks before the tag

- [x] §15 items 1–5 merged (see §1 PR table; PR states verified
      merged); item 6 resolved (owner ruling 2027-01-01, Option B) and
      its two TS divergences fixed in interscript-ts#206.
- [x] Repository tests: `PYTHONPATH=src python -m pytest tests/` →
      **322 passed, 10 skipped** (skips are environment-gated: torch ×2,
      pyarabic ×2, MILIM/Nakdimon/SentenceBench ×2/Thai ×2 external
      benchmark data).
- [x] Link targets verified (see §5).
- [x] Golden capture counts recomputed (16,322 rows / 453 maps); model
      conformance vectors counted (12 files / 4,964 rows).
- [x] Item 6 Option B: normative text folded into §12 R12.6 and §14;
      TS divergences fixed in interscript-ts#206 (bare `rababa`
      `MapLogicError`; wasm `Unsupported` → `UnsupportedOperationError`).
      No Option A follow-ups required.
- [ ] Refresh `conformance/CONFORMANCE.md` "What ships here" (12
      vector files; see §2.3).
- [ ] Reconcile the site ISC page wording ("22 frozen rulings") with
      the `docs/IS-1-v2.md` §0 ten-point register / §15 items before
      publishing the spec page citation.
- [ ] Optional doc hygiene in this repo (non-blocking for the spec
      text): README `index-v12` references predate the current index
      line. (`TODO.sota/60-a4-is1-semantics.md`, `TODO.sota/74` and
      `TODO.sota/80` are updated to items 1–6 closed.)

### Suggested release sequence (owner-run)

1. (Done 2027-01-01) Item 6 ruled Option B; ruling merged into §12/§14
   and §15 item 6 closed.
2. Merge this documentation PR; confirm `docs/IS-1-v2.md` on `main` is
   final.
3. Create and push the spec release tag (owner only; no tag is created
   here).
4. Build PDF/HTML from `docs/IS-1-v2.md` at that tag and attach the
   artifacts to the release.
5. Add the citation block (with the owner's version/tag) to README and
   the site spec page; verify both render.
6. Announce; update WO74/D2 status.

## 5. Link and test verification notes

Basis: fresh clone of `interscript-models` origin/main `deff227`
(2027-01-01); runtime heads checked read-only against GitHub on
2027-01-01: interscript-ruby `c6c3a3e`, interscript-ts `d8b29d9`,
interscript-rs `5cea0d4`, interscript-py `6dc0158` (note: the Python
ISC subtree exercised by IS-1 lives in `interscript-ruby`
`interscript-py/`, not in the interscript-py repo, which is a
native/wasm-engine runtime without the ISC Python subtree).

### PR state verification (GitHub API)

- models#607 merged 2026-12-31T19:10:15Z; models#608 merged
  2026-12-31T19:29:13Z.
- interscript-ruby#932 merged 2026-12-31T19:10:03Z; #933 merged
  2026-12-31T19:47:04Z; interscript-ts#202 merged
  2026-12-31T19:10:09Z; #203 merged 2026-12-31T19:28:59Z;
  interscript-rs#106 merged 2026-12-31T19:29:07Z.
- Supporting PRs: interscript-ruby#931 (closure vectors) merged
  2026-12-31T13:53:14Z; interscript-ruby#926 merged
  2026-12-30T08:04:35Z; interscript-models#566 merged
  2026-12-30T06:55:39Z.
- Item 6 ruling (2027-01-01): owner-approved Option B on
  interscript-models#613; interscript-ts#206 opened for the two TS
  divergence fixes (bare `rababa` `MapLogicError`; wasm `Unsupported`
  → `UnsupportedOperationError`).

### Link targets

| target | location | result |
|---|---|---|
| `docs/IS-1-v2.md` | this repo | present |
| `SPEC.md` §6 "Map-level model config keys" | this repo | present |
| `docs/isc-wf-1.md` | interscript/maps | present (12,249 B) |
| `docs/coverage/invertibility-ledger.json` | interscript/maps | present (236,476 B) |
| `lib/interscript/isc/grammar/isc.parg` | interscript-ruby origin/main | present |
| `lib/interscript/isc/grammar/concerns/{system,metadata,stages,items}.rb` | interscript-ruby origin/main | present |
| `lib/interscript/{interpreter,stdlib}.rb`, `stdlib/functions.rb`, `stdlib/functions/rababa_adapter.rb` | interscript-ruby origin/main | present |
| `lib/interscript/isc/node_adapter.rb`, `node/document.rb` | interscript-ruby origin/main | present |
| `lib/interscript/ml/{imf,model}.rb` | interscript-ruby origin/main | present |
| `spec/isc/semantics_spec.rb` (43 examples), `spec/isc/fail_loud_spec.rb` (12), `spec/interscript/ml/rababa_model_id_spec.rb` (5), `spec/interscript/isc/wf1_grammar_spec.rb` | interscript-ruby origin/main | present |
| `interscript-py/src/interscript/{executor,errors}.py`, `models/{model,registry}.py` | interscript-ruby origin/main | present |
| `tests/golden/isc-wf0.jsonl` | interscript-rs origin/main | present (16,322 rows / 453 maps) |
| `src/pages/docs/isc-language.astro` | interscript.github.io | present; links to `interscript-models/blob/main/docs/IS-1-v2.md`; no citation block yet; wording "22 frozen rulings" flagged in §4 |

`docs/RESULTS.md` was searched for IS-1/spec/provisioning sections:
none found (its sections are model-training/evaluation results). IS-1
v2 material lives in `docs/IS-1-v2.md` and `TODO.sota/60,61,74,80`;
this pack adds `docs/IS-1-v2-publication-pack.md`.

### Test verification

- Command: `PYTHONPATH=src python -m pytest tests/` in a clean Python
  3.12 venv (pytest, numpy, pyyaml, tqdm, pydantic, onnx) — **322
  passed, 10 skipped in 11.9 s**. The system Python 3.10.5 environment
  on the verification host has an unrelated `omegaconf`/`antlr4`
  version conflict that prevents collection; it is not a repository
  failure.
- Skips: `test_imf_export.py` and `test_imf_parity.py` (need `torch`);
  `test_sadeedbench_cli.py` / `test_sadeedbench_scoring.py` (need
  `pyarabic`); harness tests gated on external data (`MILIM_BENCH_DIR`,
  `NAKDIMON_CHECKOUT`, `SENTENCEBENCH_CSV`,
  `THAI_CLEAN_V1_JSONL`, `THAI_G2P_V4_TEST_PARQUET`).
- `tools/certify.py` is not exercised by any test in `tests/`
  (`grep -rn certify tests/ scripts/` → no hits).
- Fresh runtime-code inspection for §15 item 6 (read-only; no runtime
  repository modified) confirmed the per-runtime behaviour recorded in
  `docs/IS-1-v2.md` §15 item 6, including the TS async bare-`rababa`
  default-to-`"200"` divergence and the wasm `Unsupported` →
  `IscLoadError` mapping at execution. Both were fixed in
  interscript-ts#206 after the Option B ruling: verified in a fresh
  interscript-ts worktree on origin/main `dbf5a5d` with `npx vitest
  run test/engine/wasm-engine.test.ts test/ml/rababa.test.ts` (64
  passed), full `npx vitest run` (47 files passed, 3 skipped;
  `test/cli.test.ts` 13/13 after `npm run build`), `tsc --noEmit`,
  eslint and prettier clean.
