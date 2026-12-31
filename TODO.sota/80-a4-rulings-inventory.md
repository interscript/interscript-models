# WO80 — A4 stage 1: the ISC semantic rulings inventory

Status: **INVENTORY RULED — cross-runtime fixes OPEN** (2026-12-31 A4
closure audit). All ten points below are ruled and anchored; the
remaining divergences found by the audit are frozen in
`docs/IS-1-v2.md` §15 and pinned by vectors (interscript-ruby#931).
The earlier open list of this file is closed:

- **point 4 (ML-adapter contract)** — ruled on the ISC surface (#823,
  ruby#926, models#566 SPEC.md §6); pinned by
  `spec/interscript/ml/rababa_model_id_spec.rb` (5 examples),
  `spec/stdlib_functions_spec.rb` and the `semantics_spec.rb`
  provisioning vector. Cross-runtime provisioning (sync vs async) is
  an OPEN runtime decision, not an unruled surface.
- **point 8 (aliases)** — local aliases ruled in batch 5 (#823:
  `tst-alias-1`, `tst-alias-2`); dependency/imported aliases ruled by
  the closure audit (`tst-alias-imp-1`, `tst-alias-qual-1`,
  `tst-alias-bare-1`, `tst-alias-any-1`, `tst-alias-any-2`,
  interscript-ruby#931). TS/Py scoping diverges (OPEN, §15 item 2).
- **stray-identifier hazard** — strict parse adopted (ruby#828);
  corpus gate 489/489 strict-clean (maps CI run 52971995739,
  2026-12-31: Ruby 3.4 + 4.1, 481 maps + 8 libs; TS 489/489);
  closed for the Ruby DSL grammar and the Rust portable grammar. The
  parsanol (PG) grammar still has `noop`, so TS/Py accept a bare stray
  identifier (OPEN, §15 item 1).

History: batches 1–4 (ruby#818/#820/#821/#822; 18 vectors), batch 5
(ruby#823: aliases from/to, ML funcall RegistryError, strict-parse
gate), strict parse adoption (ruby#828), closure-audit vectors
(ruby#931: `spec/isc/semantics_spec.rb` 27 → 34 examples, 0 failures).

## The semantic surface (anchors: interscript-ruby @ 2e82155)

| # | area | grammar anchor | interpreter anchor | status | vectors |
|---|------|----------------|--------------------|--------|---------|
| 1 | stage composition | stages.rb:74-82 | interpreter.rb:177-285 | RULED | tst-long-1, tst-tie-1 |
| 2 | parallel rule priority + `separator` | stages.rb:79-90 | interpreter.rb:180+, 295-296 | RULED | tst-long-1, tst-tie-1, tst-sep-1, tst-sep-2 |
| 3 | run (stage composition across dependencies) | stages.rb:158-164 | interpreter.rb:297-336 | RULED | tst-run-1, tst-run-local-1; run_cycle_spec.rb |
| 4 | funcall (`rababa` + kwargs) / ML adapter | stages.rb:105-110 | stdlib/functions.rb:66-69; functions/rababa_adapter.rb:38-100 | RULED on ISC surface; cross-runtime provisioning OPEN | tst-fn-3; provisioning vector; rababa_model_id_spec.rb (5); stdlib_functions_spec.rb |
| 5 | item algebra: any / classes / ranges / alternation | items.rb:13-114 | interpreter.rb:354-440 | RULED (no alternation operator) | tst-item-1, tst-item-2 |
| 6 | maybe + capture + ref composition | items.rb:28-34, 72-83, 110-114 | interpreter.rb:392-421 | RULED | tst-maybe-2, tst-capseq-2, tst-item-3, tst-cappar-1, tst-cappar-2 |
| 7 | boundary / word guards + casing interaction | items.rb:41-51 | interpreter.rb:338-352 | PARTIAL: contexts RULED; word_boundary/non_boundary OPEN | tst-before-2, tst-after-2, tst-notbefore-1, tst-notafter-1, tst-item-4 |
| 8 | aliases (local/remote/imported) + dependency resolution | aliases.rb:13-24; items.rb:103-108; dependencies.rb:13-18 | interpreter.rb:360-375; node/document.rb:21-27 | RULED in reference; TS/Py scoping + qualified form OPEN | tst-alias-1, tst-alias-2, tst-alias-imp-1, tst-alias-qual-1, tst-alias-bare-1, tst-alias-any-1, tst-alias-any-2 |
| 9 | metadata contract + embedded tests | metadata.rb:13-131; tests.rb:13-25 | node_adapter.rb:74-85 | RULED | tst-test-1 |
| 10 | charset/casing directives (`upcase`/`downcase`/`title` + fn literals) | stages.rb:92-103; items.rb:36-40 | interpreter.rb:286-296; stdlib/functions.rb:6-56 | PARTIAL: directives RULED; parallel `to` fn + reverse/strip/swapcase OPEN | tst-fn-1, tst-fn-2, tst-up-1, tst-item-1 |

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

## Method per point
1. Write the empirical test against the ruby interpreter (the reference
   runtime).
2. Run the same vector through ts + py (the C1 harness).
3. Divergence = an open ruling -> decide, encode the ruling as a
   normative spec section + a frozen vector.
4. The 2026-12-31 closure audit ran the three-compiler probes on
   scratch maps (ruby Interpreter, TS source build, Python subtree) and
   recorded the result in `docs/IS-1-v2.md` §14; every divergence is an
   OPEN item in §15 (not forced into the normative text).

## Empirical gate (2026-12-31)

- maps CI run 52971995739 on origin/main `42b93d9`: Ruby 3.4 and 4.1
  parse **489/489** `.isc` files (481 maps + 8 libs); all 481 system
  maps carry embedded tests; TS parses **489/489**.
- interscript-ruby: `semantics_spec.rb` 34 examples, 0 failures
  (ruby#931; 1 pending = native engine not built locally);
  `rababa_model_id_spec.rb` 5/5; `fail_loud_spec.rb` 12/12.

## Remaining open (cross-runtime — `docs/IS-1-v2.md` §15)

1. Strict-parse sync: PG grammar `noop` → TS/Py generated parsers + PG
   artifact (Ruby DSL + Rust portable grammar already strict).
2. Dependency alias scoping + qualified `<alias>.<name>` in TS/Py.
3. `reverse` / `strip` / `swapcase` stage directives: TS/Py/Rust
   accept, Ruby DSL rejects.
4. `to upcase` (fn literal) inside a parallel block: Ruby
   `NoMethodError`; TS/Py silent no-op.
5. `word_boundary` / `non_boundary` primitives: parsed, unresolvable
   in all three compilers.
6. ML provisioning cross-runtime (sync vs async) — owner/runtime
   decision.
7. D2 release tag/artifacts/citation — owner-held (WO74).
