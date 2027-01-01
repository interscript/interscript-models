# WO80 — A4 stage 1: the ISC semantic rulings inventory

Status: **INVENTORY RULED — §15 items 1–6 CLOSED** (items 1–3 fixed in
the 2027-01-01 cross-runtime sync: interscript-ruby#932,
interscript-ts#202; items 4–5 fixed in the 2027-01-01 semantics-fix
follow-up: interscript-ruby#933, interscript-ts#203, interscript-rs#106;
item 6 resolved by the owner ruling of 2027-01-01, Option B, folded into
`docs/IS-1-v2.md` §12 R12.6 / §14, with the two TS audit divergences
fixed in interscript-ts#206); item 7 D2 publication pack assembled
(models#614, `docs/IS-1-v2-publication-pack.md`; tag/version
owner-held). All ten points below are ruled and anchored; the
remaining divergences found by the audit are frozen in
`docs/IS-1-v2.md` §15 and pinned by vectors (interscript-ruby#931).
The earlier open list of this file is closed:

- **point 4 (ML-adapter contract)** — ruled on the ISC surface (#823,
  ruby#926, models#566 SPEC.md §6); pinned by
  `spec/interscript/ml/rababa_model_id_spec.rb` (5 examples),
  `spec/stdlib_functions_spec.rb` and the `semantics_spec.rb`
  provisioning vector. Cross-runtime provisioning is ruled: the owner
  approved **Option B** on 2027-01-01 (models#613) — keep Ruby's sync
  provisioning contract + named per-runtime errors as normative, with
  the R12.3 resolution order normative whenever an ML call executes
  (`docs/IS-1-v2.md` §12 R12.6, §14). The two TS audit divergences are
  fixed in interscript-ts#206.
- **point 8 (aliases)** — local aliases ruled in batch 5 (#823:
  `tst-alias-1`, `tst-alias-2`); dependency/imported aliases ruled by
  the closure audit (`tst-alias-imp-1`, `tst-alias-qual-1`,
  `tst-alias-bare-1`, `tst-alias-any-1`, `tst-alias-any-2`,
  interscript-ruby#931). TS/Py scoping synced to R6.2–R6.4 in the
  2027-01-01 sync (ruby#932, ts#202; §15 item 2 FIXED).
- **stray-identifier hazard** — strict parse adopted (ruby#828);
  corpus gate 489/489 strict-clean (maps CI run 52971995739,
  2026-12-31: Ruby 3.4 + 4.1, 481 maps + 8 libs; TS 489/489);
  closed for the Ruby DSL grammar and the Rust portable grammar. The
  parsanol (PG) grammar `noop` alternative was dropped in the
  2027-01-01 sync (ruby#932, ts#202), so the TS/Py generated parsers
  now reject stray identifiers too (§15 item 1 FIXED).

History: batches 1–4 (ruby#818/#820/#821/#822; 18 vectors), batch 5
(ruby#823: aliases from/to, ML funcall RegistryError, strict-parse
gate), strict parse adoption (ruby#828), closure-audit vectors
(ruby#931: `spec/isc/semantics_spec.rb` 27 → 34 examples, 0 failures),
cross-runtime sync (ruby#932 + ts#202: strict-parse sync, TS/Py
dependency alias scoping, reverse/strip/swapcase Ruby DSL directives;
`semantics_spec.rb` 34 → 35 examples).

## The semantic surface (anchors: interscript-ruby @ 2e82155)

| # | area | grammar anchor | interpreter anchor | status | vectors |
|---|------|----------------|--------------------|--------|---------|
| 1 | stage composition | stages.rb:74-82 | interpreter.rb:177-285 | RULED | tst-long-1, tst-tie-1 |
| 2 | parallel rule priority + `separator` | stages.rb:79-90 | interpreter.rb:180+, 295-296 | RULED | tst-long-1, tst-tie-1, tst-sep-1, tst-sep-2 |
| 3 | run (stage composition across dependencies) | stages.rb:162-167 | interpreter.rb:297-336 | RULED | tst-run-1, tst-run-local-1; run_cycle_spec.rb |
| 4 | funcall (`rababa` + kwargs) / ML adapter | stages.rb:109-112 | stdlib/functions.rb:66-69; functions/rababa_adapter.rb:38-100 | RULED on ISC surface; cross-runtime provisioning RULED Option B (2027-01-01, §12 R12.6; models#613; ts#206) | tst-fn-3; provisioning vector; rababa_model_id_spec.rb (5); stdlib_functions_spec.rb |
| 5 | item algebra: any / classes / ranges / alternation | items.rb:13-114 | interpreter.rb:354-440 | RULED (no alternation operator) | tst-item-1, tst-item-2 |
| 6 | maybe + capture + ref composition | items.rb:28-34, 72-83, 110-114 | interpreter.rb:392-421 | RULED | tst-maybe-2, tst-capseq-2, tst-item-3, tst-cappar-1, tst-cappar-2 |
| 7 | boundary / word guards + casing interaction | items.rb:41-51 | interpreter.rb:338-352 | RULED: contexts + R7.2/R7.3 boundary synonyms (2027-01-01, ruby#933, ts#203, rs#106) | tst-before-2, tst-after-2, tst-notbefore-1, tst-notafter-1, tst-item-4, tst-wb-seq, tst-nb-seq, tst-wb-par, tst-nb-par |
| 8 | aliases (local/remote/imported) + dependency resolution | aliases.rb:13-24; items.rb:103-108; dependencies.rb:13-18 | interpreter.rb:360-375; node/document.rb:21-27 | RULED; cross-runtime scoping synced (ruby#932, ts#202) | tst-alias-1, tst-alias-2, tst-alias-imp-1, tst-alias-qual-1, tst-alias-bare-1, tst-alias-any-1, tst-alias-any-2 |
| 9 | metadata contract + embedded tests | metadata.rb:13-131; tests.rb:13-25 | node_adapter.rb:74-85 | RULED | tst-test-1 |
| 10 | charset/casing directives (`upcase`/`downcase`/`title` + fn literals) | stages.rb:95-105; items.rb:36-40 | interpreter.rb:286-296; stdlib/functions.rb:6-56 | RULED: directives + fn literals R10.1/R10.2 (2027-01-01, ruby#933, ts#203, rs#106) | tst-fn-1, tst-fn-2, tst-fn-5, tst-fn-6, tst-fn-7, tst-up-1, tst-item-1, tst-fnlit-* |

## Rulings closed by the closure audit (interscript-ruby#931)

- **point 2**: `separate` / `separator` directive — `tst-sep-1`,
  `tst-sep-2` (separator written without a colon: `separate separator
  "-"`; the colon form is a parse error).
- **point 3**: `run stage.<name>` same-document stage —
  `tst-run-local-1`.
- **point 7**: `not_before` / `not_after` are zero-width negative
  lookbehind / lookahead — `tst-notbefore-1`, `tst-notafter-1`.
- **point 8**: unaliased dependency imports its aliases
  (`tst-alias-imp-1`); aliased dependency exposes aliases only through
  `<alias>.<name>` (`tst-alias-qual-1`) and the bare name is a named
  error (`tst-alias-bare-1`); `any(alias)` class-context rules
  (`tst-alias-any-1`, `tst-alias-any-2`).
- **strict parse**: a bare identifier in a stage body is a parse error
  — `tst-stray-1` (the #828 behaviour had no semantics_spec vector;
  only `spec/interscript/isc/wf1_grammar_spec.rb` covered it).

## Rulings closed by the cross-runtime sync (2027-01-01)

- **strict-parse sync (§15 item 1)** — ruby#932, ts#202: `noop` dropped
  from the PG grammar (`lib/interscript/isc/grammar/isc.parg`),
  `isc.artifact.json` rebuilt (parsanol 1.8.42.0), TS
  `grammar-source.ts` + Python `grammar_source.py` re-synced (sha256
  `89db6eec…`); TS `test/isc/parser.test.ts` flipped, Python
  `tests/test_isc_parser.py` pins rejection.
- **dependency alias scoping (§15 item 2)** — ruby#932 (Python
  subtree), ts#202: R6.2–R6.4 in TS/Py; additive IR fields
  `dependencyImports`/`dependencyAliases`; qualified refs as
  `name`+`map` (ruby JsonIR shape) or dotted legacy name; tests
  `ts test/isc/aliases.test.ts` (12) and `py tests/test_aliases.py`.
- **reverse/strip/swapcase directives (§15 item 3)** — ruby#932:
  WO19 G6 ruling adopted as R9.3; Ruby DSL grammar admits the three
  (stages.rb:95-100 + keyword table); portable `grammar/isc.parg`
  updated; vectors `tst-fn-5..7`.

## Rulings closed by the 2027-01-01 semantics-fix follow-up (items 4–5)

- **`to` fn literal in a parallel block (§15 item 4, R10.2)** —
  interscript-ruby#933 (Regexp executor + Python subtree),
  interscript-ts#203 (host executor), interscript-rs#106 (Rust engine,
  also gains `title_case` as a `to` target): the named function applies
  to the matched text on the trie and megaregexp paths, for all six fn
  literals sequentially and in parallel, preserving last-declared-wins
  for duplicate `from`s (vectors `tst-up-1`, `tst-fnlit-par-*`,
  `tst-fnlit-mega-*`, `tst-fnlit-seq-*`, `tst-fnlit-dup-*`).
- **`word_boundary` / `non_boundary` primitives (§15 item 5,
  R7.2/R7.3)** — interscript-ruby#933, interscript-ts#203,
  interscript-rs#106: `word_boundary` → `\b` (synonym of `boundary`)
  and `non_boundary` → `\B` (synonym of `non_word_boundary`) resolve in
  every runtime's stdlib alias table; vectors `tst-wb-seq`,
  `tst-nb-seq`, `tst-wb-par`, `tst-nb-par` (plus `tst-boundary-seq`,
  `tst-nwb-seq`). No grammar change.

## Ruling closed by the owner ruling (2027-01-01)

- **ML provisioning cross-runtime (§15 item 6, R12.6)** — owner-approved
  **Option B** (models#613; ruling the recommendation drafted in
  models#617): IS-1 v2 keeps the Ruby synchronous provisioning contract
  and the named per-runtime errors as normative, with the R12.3
  resolution order normative whenever an ML call executes; the
  execution surface is each runtime's own choice (Ruby sync
  `transliterate`; TS async `transliterateAsync`; Python subtree
  host-mounted; Rust native `ml` sync; ML-less builds raise a named
  unsupported error). Normative text folded into `docs/IS-1-v2.md` §12
  R12.6 and §14. Fixes in interscript-ts#206: a bare `rababa` on
  `transliterateAsync` raises `MapLogicError: rababa requires config:`
  (R12.2, no `"200"` default); the wasm boundary maps the rs
  `Unsupported` to `UnsupportedOperationError` (not `IscLoadError`).

## Method per point
1. Write the empirical test against the ruby interpreter (the reference
   runtime).
2. Run the same vector through ts + py (the C1 harness).
3. Divergence = an open ruling -> decide, encode the ruling as a
   normative spec section + a frozen vector.
4. The 2026-12-31 closure audit ran the three-compiler probes on
   scratch maps (ruby Interpreter, TS source build, Python subtree) and
   recorded the result in `docs/IS-1-v2.md` §14; every divergence is an
   OPEN item in §15 (not forced into the normative text). The
   2027-01-01 sync closed items 1–3 and re-measured §14; the
   2027-01-01 semantics-fix follow-up closed items 4–5; the
   2027-01-01 owner ruling closed item 6 (Option B) and item 6's two
   TS divergences were fixed in interscript-ts#206.

## Empirical gate (2027-01-01)

- maps origin/main `dcd18f0` (491 maps + 8 libs): Ruby 3.4.13, 4.0.7
  and 4.1.0, TypeScript, and Python (489 direct + 10 ISC-WF-1 `use`
  maps via the dependency resolver) parse **499/499** `.isc` files
  strictly. Earlier gate (2026-12-31, maps CI run 52971995739,
  `42b93d9`): 489/489 (481 maps + 8 libs).
- interscript-ruby: `rspec spec/isc spec/interscript/isc` → 254
  examples, 0 failures, 5 pending; `semantics_spec.rb` 35 examples
  (vectors `tst-fn-5..7` added); `fail_loud_spec.rb` 12/12.
- interscript-ts: `vitest run` on the 9 fast ISC test files → 157
  tests passed; `tsc`, eslint, prettier clean.
- interscript-py: aliases/parser/executor/constraints/reverse/wf1/
  grammar_source specs green.
- interscript-ts (item 6 fixes, interscript-ts#206; fresh worktree on
  origin/main `dbf5a5d`): `vitest run test/engine/wasm-engine.test.ts
  test/ml/rababa.test.ts` → 64 passed; full `vitest run` → 47 files
  passed, 3 skipped (`test/cli.test.ts` 13/13 after `npm run build`);
  `tsc --noEmit`, eslint and prettier clean.

## Remaining open (`docs/IS-1-v2.md` §15)

7. D2 release tag/artifacts/citation — **owner-held** (WO74). The
   pre-publication pack (`docs/IS-1-v2-publication-pack.md`, models#614)
   carries the §15 status snapshot, WO61 certification-kit inventory,
   draft citation block, checklist and link/test verification notes; it
   chooses no version or tag. Items 1–6 are closed (item 6 by the owner
   ruling of 2027-01-01, Option B).
