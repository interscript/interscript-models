# IS-1 v2 — the ISC language specification (normative semantics)

Status: **DRAFT v2** (revision 2027-01-01 — cross-runtime sync of §15
items 1–3; semantics-fix follow-up closing §15 items 4–5, R10.2 and
R7.2/R7.3). Code anchors are `interscript-ruby` origin/main `517cb07`
(2027-01-01), the closure vectors of interscript-ruby#931, the
cross-runtime PRs interscript-ruby#932 and interscript-ts#202, and the
semantics-fix PRs interscript-ruby#933, interscript-ts#203 and
interscript-rs#106. This is a draft, not a released standard:
publication is owner-held (WO74/D2, §16).

**How to read this document.** Sections 1–13 and 16 are normative.
Each ruling names its grammar anchor (`interscript-ruby
lib/interscript/isc/grammar/concerns/*.rb`), its reference-interpreter
anchor (`lib/interscript/interpreter.rb`, `lib/interscript/stdlib/`),
and the frozen vector that pins it (`interscript-ruby
spec/isc/semantics_spec.rb` unless another file is named). Section 14
records the cross-runtime state measured on 2027-01-01. Section 15
lists items the audit found NOT agreed across the must-ship runtimes:
items 1–3 were closed in the 2027-01-01 sync and items 4–5 in the
2027-01-01 semantics-fix follow-up, so all five are now normative;
item 6 remains **OPEN** (owner/runtime decision, not normative until
decided), and item 7 is the owner-held publication gate.

## 0. WO80 ruling status

| # | area | status | frozen vectors / anchors |
|---|------|--------|--------------------------|
| 1 | stage composition | RULED (#818) | `tst-long-1`, `tst-tie-1` |
| 2 | parallel priority + `separate`/`separator` | RULED (#818 + grammar) | `tst-long-1`, `tst-tie-1`, `tst-sep-1`, `tst-sep-2` |
| 3 | `run` across stages/dependencies | RULED (#821) | `tst-run-1`, `tst-run-local-1`; `run_cycle_spec.rb` |
| 4 | funcall (`rababa` + kwargs) / ML adapter | RULED on the ISC surface (#823, ruby#926, models#566); cross-runtime provisioning OPEN | `tst-fn-3`, provisioning vector, `rababa_model_id_spec.rb` (5), `stdlib_functions_spec.rb` |
| 5 | item algebra (`any`, classes, ranges, alternation) | RULED (#822) | `tst-item-1`, `tst-item-2`; no alternation operator in grammar |
| 6 | maybe + capture + ref | RULED (#820, #822) | `tst-maybe-2`, `tst-capseq-2`, `tst-item-3`, `tst-cappar-1`, `tst-cappar-2` |
| 7 | boundary / word guards + casing | RULED (contexts #820; R7.2/R7.3 boundary synonyms, 2027-01-01) | `tst-before-2`, `tst-after-2`, `tst-notbefore-1`, `tst-notafter-1`, `tst-item-4`, `tst-wb-seq`, `tst-nb-seq`, `tst-wb-par`, `tst-nb-par` |
| 8 | aliases (local/remote/imported) + dependency resolution | RULED (#823 + closure); cross-runtime synced (ruby#932, ts#202) | `tst-alias-1`, `tst-alias-2`, `tst-alias-imp-1`, `tst-alias-qual-1`, `tst-alias-bare-1`, `tst-alias-any-1`, `tst-alias-any-2` |
| 9 | metadata contract + embedded tests | RULED (#822) | `tst-test-1` |
| 10 | charset/casing directives | directives RULED + synced (reverse/strip/swapcase are directives, ruby#932); `to` fn literals RULED (R10.1/R10.2, 2027-01-01) | `tst-fn-1`, `tst-fn-2`, `tst-fn-5`, `tst-fn-6`, `tst-fn-7`, `tst-up-1`, `tst-item-1`, `tst-fnlit-*` |

## 1. The language

ISC (Interscript Specification Code) is a declarative language for
script conversion. A `.isc` file denotes exactly one conversion
function from an input script to an output target. One document, one
function: every runtime computes the same mathematical object.

## 2. Document structure

```
system "<code>" {
  [metadata { <fields> }]
  [aliases { <name> = <item> ... }]
  [dependency "<target>" [as <alias>]] ...
  [languages <ident> [, <ident>]*]
  [ruleset <name> { <stage-items> }]
  stage <name> { <stage-items> }        # or stage(<name>) { ... }
  [tests { "<input>" -> "<expected>" [note "..."] ... }]
}
```

- Top-level block items: `metadata`, `aliases`, `tests`, `languages`,
  `ruleset`, `stage`, `dependency` (`concerns/system.rb:26-39`).
- **Metadata** is optional at the language level: the grammar accepts
  the structured fields `description { ... }`, `relations { ... }`,
  `system_status`, `code_status`, `specification`, `notes { ... }`,
  `provenance`, and generic `identifier value` fields
  (`concerns/metadata.rb:13-131`). The five identity fields
  (`authority_id`, `id`, `language`, `source_script`,
  `destination_script`) are the published-corpus convention; the
  parser and `DocumentBuilder` do not enforce them.
- **Dependency** declarations are `dependency "<target>" [as <alias>]`
  (`concerns/dependencies.rb:13-18`); there is no dependency block.
- **Stage** may be written `stage <name> { ... }` or
  `stage(<name>) { ... }` (`concerns/stages.rb:13-20`).
- **Embedded tests** (`tests { "in" -> "out" [note "..."] }`,
  `concerns/tests.rb:13-25`) are normative data on the document.
  Ruling (batch 4, #822): they are **never executed by
  `transliterate`** (vector `tst-test-1`); the verification layer
  executes them (native engine `run_map_tests`, `iscrs
  test`/`test-all`, the conformance runner, corpus CI).

## 3. Stage composition (batch 1, #818)

- A **sequence** block executes its rules in order; each rule consumes
  and produces the current string (`concerns/stages.rb:74-77`;
  `interpreter.rb:280-285`).
- A **parallel** block is **single-pass longest-match**: one scan over
  the input, the longest applicable rule wins at each position (vector
  `tst-long-1`; `interpreter.rb:180+`).
- A **bare rule** in a stage body is a one-rule sequence
  (`concerns/stages.rb:70-72`).
- **Duplicate rules in a parallel** resolve **last-declared-wins**
  (vector `tst-tie-1`).
- `separate [separator <item>]` joins the characters of the string
  with the separator (default `" "`); the separator item is written
  without a colon: `separate separator "-"` (`concerns/stages.rb:84-90`;
  `stdlib/functions.rb:50-52`; vectors `tst-sep-1`, `tst-sep-2`).
  `separate separator: "-"` is a parse error (the colon form belongs to
  funcall kwargs, §9).
- The reverse-mode counterpart of `separate` is the stdlib function
  `unseparate` (`stdlib/functions.rb:54-56`,
  `Stdlib.reverse_function`); it is **not** an ISC stage directive.

## 4. Contexts (batch 2, #820 + closure)

Constraints are zero-width and do not consume input
(`interpreter.rb:338-352`):

- `before X` is a **lookbehind** (`(?<=X)`): X precedes the match
  (vector `tst-before-2`).
- `after X` is a **lookahead** (`(?=X)`): X follows the match (vector
  `tst-after-2`).
- `not_before X` is a **negative lookbehind** (`(?<!X)`) and
  `not_after X` a **negative lookahead** (`(?!X)`) (vectors
  `tst-notbefore-1`, `tst-notafter-1`).
- Composition: `(?<=before)(?<!not_before) FROM (?!not_after)(?=after)`.

## 5. Item algebra (batches 4–5, #822, #828)

- `any("abc")` — a character **set** of length 1 (vector `tst-item-1`;
  `concerns/items.rb:57-64`).
- `any("0".."9")` — an **inclusive codepoint range** (vector
  `tst-item-2`; `concerns/items.rb:85-89`).
- `any([...])` — a list of items; `any(<alias>)` — an alias resolved
  in class context (§6).
- `any_character` — any single character (`concerns/items.rb:53-55`).
- `maybe(x)` — zero or one, **participating in longest-match** (vector
  `tst-maybe-2`; `concerns/items.rb:79-83`); `some(x)` — one or more
  (`concerns/items.rb:28-34`).
- `capture(x)` + `ref(N)` — the captured source text is substituted in
  the target (`ref` only in target position; vectors `tst-capseq-2`,
  `tst-item-3`, `tst-cappar-1`, `tst-cappar-2`;
  `concerns/items.rb:72-77, 110-114`; `interpreter.rb:392-421`).
- **Concatenation** is `+` or whitespace-separated atoms
  (`concerns/items.rb:142-162`).
- `none` is the empty string.
- **No alternation operator exists.** Alternatives are separate rules
  in a parallel block (`concerns/items.rb:13-26`; the grammar has no
  alternation production).
- A `to` expression may be a literal item expression or one of the fn
  literals `upcase`, `downcase`, `title_case`, `reverse`, `strip`,
  `swapcase` (`concerns/items.rb:36-40`; §10).

## 6. Aliases and dependency resolution (batch 5, #823 + closure)

- `aliases { name = item }` binds a named item expression at document
  level (`concerns/aliases.rb:13-24`; `interpreter.rb:360-375`).
- **R6.1** A local alias is usable in **both `from` and `to`**
  positions (vectors `tst-alias-1`, `tst-alias-2`).
- **R6.2** An **unaliased dependency** (`dependency "<target>"`, no
  `as`) is a library import: its aliases merge into the current
  document's alias scope (own aliases win over imported ones;
  `node/document.rb:21-27`; `isc/node_adapter.rb:108-121`). Vector
  `tst-alias-imp-1`.
- **R6.3** An **aliased dependency** (`dependency "<target>" as <alias>`)
  is **not** an import: its aliases are reachable only through the
  qualified form `<alias>.<name>`, and a bare reference to them is an
  error (`SystemConversionError: Alias <name> not found`; vectors
  `tst-alias-qual-1`, `tst-alias-bare-1`).
- **R6.4** The qualified alias form is `<dep-alias>.<alias-name>`
  (`concerns/items.rb:103-108`; `isc/transform.rb:31-33`;
  `interpreter.rb:361-365`).
- **R6.5** An alias inside `any(...)` resolves in **class context**
  (`isc/node_adapter.rb:461-500, 552-580`):
  - an alias whose value is `any("<lo>".."<hi>")` is a character set
    (vector `tst-alias-any-1`);
  - a string-valued alias is matched as a **sequence**, not a
    character set: `aliases { vow = "aeiou" }` + `any(vow)` matches the
    literal `aeiou` (vector `tst-alias-any-2`).
- **R6.6** Stdlib alias names (`Interscript::Stdlib::ALIASES`:
  `any_character`, `none`, `space`, `boundary`, `non_word_boundary`,
  `word`, `line_start`, `line_end`, `string_start`, `string_end`,
  `digit`, …; `stdlib.rb:2-19`) resolve as alias references. In the
  reference implementation the stdlib table is consulted before the
  document's alias table (`interpreter.rb:360-375`), so a local alias
  cannot shadow a stdlib name.

## 7. Boundary and zero-width primitives (batch 4 + closure)

- Grammar primitives: `boundary`, `line_start`, `line_end`,
  `word_boundary`, `space`, `non_boundary`
  (`concerns/items.rb:41-51`).
- Runtime values (`stdlib.rb:2-19`): `boundary` → `\b`, `line_start`
  → `^`, `line_end` → `$`, `space` → `" "`; `non_word_boundary` → `\B`
  (a stdlib alias, not a grammar primitive token); `word_boundary` →
  `\b` and `non_boundary` → `\B` (the grammar-token synonyms, R7.2/R7.3).
- **R7.1** `boundary` is a **zero-width word edge** (`\b`): string
  edges match; mid-word never (vector `tst-item-4`).
- **R7.2** `word_boundary` is the **grammar-token synonym of
  `boundary`** (`\b`) (vectors `tst-wb-seq`, `tst-boundary-seq`).
- **R7.3** `non_boundary` is the **grammar-token synonym of
  `non_word_boundary`** (`\B`) (vectors `tst-nb-seq`, `tst-nwb-seq`).
  Both synonyms resolve through the stdlib alias table in every runtime,
  are re-only (a parallel block carrying one takes the megaregexp path;
  vectors `tst-wb-par`, `tst-nb-par`), and per R6.6 a local alias
  cannot shadow them. Closed in interscript-ruby#933,
  interscript-ts#203 and interscript-rs#106 (2027-01-01; §15 item 5).

## 8. Run dispatch and strict parse (batch 3, #821; #828)

- `run stage.<name>` executes a stage of the same document (vector
  `tst-run-local-1`).
- `run map.<dep-alias>.stage.<name>` executes a stage of a declared
  dependency; `<dep-alias>` is the name given by `dependency "..." as
  <dep-alias>` (vector `tst-run-1`; `concerns/stages.rb:158-164`;
  `interpreter.rb:297-313`).
- A missing stage raises `MapLogicError` (`stage "<name>" not found in
  <map>`; `fail_loud_spec.rb`, section G4).
- A run cycle raises `MapLogicError` (`run cycle: map.a.stage.x ->
  map.a.stage.x`); a non-cyclic diamond stays legal
  (`run_cycle_spec.rb`; `interpreter.rb:315-336`).
- **R8.1 (strict parse, #828)** `run` accepts **no other form**:
  `run downcase` (a stdlib name) is a parse error (vector
  `tst-fn-1b`), and a bare identifier in a stage body is a parse
  error (vector `tst-stray-1`; `spec/interscript/isc/wf1_grammar_spec.rb`
  "rejects stray identifiers in stage bodies"). The batch-4
  silent-no-op hazard is closed: a typo'd map fails loudly
  (`concerns/stages.rb:64-66`; vector `tst-fn-4` pins the `run`-target
  form).
- **Corpus gate** (maps CI run 52971995739, 2026-12-31, maps origin/main
  `42b93d9`): Ruby 3.4 and 4.1 parse **489/489** `.isc` files (481
  maps + 8 libs) with zero failures; all 481 system maps carry
  embedded tests; TypeScript parses 489/489. The corpus is
  strict-parse-clean for the Ruby DSL grammar.
- **Cross-runtime synced (2027-01-01, ruby#932, ts#202)**: the
  parsanol PG grammar dropped the `noop` alternative from `comment_item`
  (`lib/interscript/isc/grammar/isc.parg`), `isc.artifact.json` was
  rebuilt (parsanol 1.8.42.0; `parg check` FRESH), and the TS
  `src/isc/grammar/grammar-source.ts` and Python
  `interscript-py/src/interscript/grammar/grammar_source.py` pins were
  re-synced (sha256 `89db6eec…`). A bare identifier in a stage body is
  now a parse error in the TS/Py generated parsers too
  (`interscript-ts test/isc/parser.test.ts`,
  `interscript-py tests/test_isc_parser.py`). Gate on maps origin/main
  `dcd18f0` (491 maps + 8 libs): Ruby 3.4.13, 4.0.7 and 4.1.0,
  TypeScript, and Python (489 direct + the 10 ISC-WF-1 `use` maps via
  the dependency resolver) parse **499/499** `.isc` files.

## 9. Stage-level directives

Directives execute at their rule position on the whole string
(`interpreter.rb:286-296`; `Node::Rule::Funcall` dispatch
`interpreter.rb:295-296`):

| directive | grammar | behaviour |
|---|---|---|
| `downcase`, `upcase` | `concerns/stages.rb:95-100` | lowercase / uppercase the whole string (vectors `tst-fn-1`, `tst-fn-2`) |
| `reverse`, `strip`, `swapcase` | `concerns/stages.rb:95-100` | reverse / strip / swapcase the whole string, plain String semantics (WO19 G6; vectors `tst-fn-5`, `tst-fn-6`, `tst-fn-7`) |
| `title_case [word_separator: "..."]` | `concerns/stages.rb:95-100` | capitalize word initials (`stdlib/functions.rb:6-10`) |
| `compose`, `decompose` | `concerns/stages.rb:103-105` | NFC / NFD (`stdlib/functions.rb:42-48`) |
| `separate [separator <item>]` | `concerns/stages.rb:84-90` | join characters (§3; vectors `tst-sep-1`, `tst-sep-2`) |
| `rababa <kwarg-list>` | `concerns/stages.rb:109-112` | ML funcall (§12) |

- **R9.1** `run` takes no kwargs: kwargs belong to declared funcall
  directives (`tst-fn-3`; `concerns/stages.rb:162-167`).
- **R9.2** `unseparate` is not an ISC directive (§3).
- **R9.3** `reverse`, `strip`, `swapcase` are stage directives with
  plain String semantics (WO19 G6). The Ruby DSL grammar admits them
  alongside `downcase`/`upcase` (`concerns/stages.rb:95-100`; stdlib
  functions `stdlib/functions.rb:26-40`), and the TS/Py/Rust grammars
  already execute them; synced by ruby#932. Vectors `tst-fn-5` (reverse),
  `tst-fn-6` (strip), `tst-fn-7` (swapcase).

## 10. Casing and fn literals in `to`

- **R10.1** In a **sequential** rule, `sub <from> to upcase` /
  `to downcase` (and a `to` fn literal in general) applies the
  function to the **matched text**, not to the whole string
  (`interpreter.rb:286-294`; the matched text of `any("a".."c")` under
  `to upcase` on `abc` is `ABC` in all three compilers).
- **R10.2** R10.1 holds in a **parallel** block too (closed
  2027-01-01): a `to` fn literal applies the function to the **matched
  text** — literal or `any`-class `from` on the trie path (vector
  `tst-up-1`; `tst-fnlit-par-*`) and on the megaregexp path under
  constraints (vectors `tst-fnlit-mega-*`). The block stays on the trie
  path, so §3 last-declared-wins for duplicate `from`s is preserved
  (vectors `tst-fnlit-dup-*`). All six fn literals (`upcase`,
  `downcase`, `title_case`, `reverse`, `strip`, `swapcase`) behave this
  way sequentially (`tst-fnlit-seq-*`) and in parallel; fixed in
  interscript-ruby#933 (Regexp executor + Python subtree),
  interscript-ts#203 (host executor) and interscript-rs#106 (Rust
  engine; `title_case` added as a `to` target). §15 item 4.

## 11. Metadata and embedded tests (batch 4, #822)

- Metadata values are carried on the document as data; the grammar is
  permissive (generic `identifier value` fields, §2) and no required
  field is enforced by the grammar (`isc/node_adapter.rb:74-85`).
- **R11.1** Embedded `tests` are normative data and are **never
  executed by `transliterate`** (vector `tst-test-1`). They are
  executed by the verification layer: the native engine's
  `run_map_tests`, `iscrs test`/`test-all`, the conformance runner and
  corpus CI (maps CI: every system map carries embedded tests).

## 12. The ML funcall and provisioning contract (batch 5, #823; WO80 point 4)

- **R12.1 (ISC surface)** The only ML directive in ISC is `rababa`
  (`concerns/stages.rb:105-110`; lowered to
  `Node::Rule::Funcall(:rababa, **kwargs)` at
  `isc/node_adapter.rb:184-189`). `secryst` is **not** an ISC
  directive in any grammar; it is a host-runtime stdlib function
  (`stdlib/functions.rb:58-60`) and is outside IS-1's scope.
- **R12.2** Kwargs are passed through verbatim to the host funcall
  (`interpreter.rb:295-296`). A bare `rababa` (no `config:`) is a
  map-logic error: `MapLogicError: rababa requires config:`
  (`stdlib/functions.rb:66-69`; `stdlib_functions_spec.rb`).
- **R12.3** `rababa config: "<key>"` resolves as specified in the
  interscript-ml contract (`interscript-models SPEC.md` §6),
  implemented at `stdlib/functions/rababa_adapter.rb:38-76`:
  1. a runtime-registered legacy config (`Interscript.rababa_configs`,
     map gems' `rababa-configs`) keeps its legacy meaning (Rababa gem
     CBHG path; the gem's absence raises
     `ExternalUtilError: Rababa is not loaded...`);
  2. otherwise a key shaped like an IMF model id (contains `-`,
     `\A[A-Za-z0-9._-]+\z`) resolves against the `models.yaml` index
     (SPEC.md §1–§2: verified cache hit, else sha256-verified download);
     the artifact kind selects the runtime (`kind: plane` → plane
     K-pass; otherwise IMF v1 byte-level greedy, SPEC.md §6). An
     unknown id raises
     `Interscript::ML::IMF::RegistryError: unknown model id ... (known:
     ...)`; vectors `rababa_model_id_spec.rb:60-114` (5 examples);
  3. otherwise (an unshaped key, including a bare URL) the runtime
     raises `ExternalUtilError: No rababa config registered under
     '<key>'` without resolving the index. A bare URL is never
     fetched.
- **R12.4** An ML funcall that cannot resolve its model raises a
  **named provisioning error**, never an accidental crash
  (`semantics_spec.rb` provisioning vector via `SecrystAdapter`;
  batch 5 #823). For the `secryst model:` stdlib function a model id
  resolves through the same `models.yaml` registry
  (`ml/model.rb:8-12`), so an unknown id is a `RegistryError`.
- **R12.5** `rababa_reverse` is a stdlib function that strips harakat
  without loading a model (`stdlib/functions/rababa_adapter.rb:15-20`);
  it is not an ISC directive. In reverse mode `rababa` maps to
  `rababa_reverse` (`stdlib.rb:206-207`).
- **Cross-runtime (OPEN, §15)**: TS/Py/Rust do not execute ML funcalls
  on the synchronous `transliterate` path (TS raises the async-only
  error; Py raises `AsyncFunctionError` until the model layer is
  mounted; Rust rejects at load as unsupported). All raise named
  errors — never an accidental crash — but the provisioning contract
  is only fully implemented in the Ruby runtime.

## 13. ISC-WF-1 (rulesets, use, languages)

W1 `ruleset`/`use` (with `override`), W2 dependency-qualified `use
<alias>.<name>`, and W3 `languages`/`when` guards are specified
normatively in `interscript/maps docs/isc-wf-1.md` (Normative draft
1.0). IS-1 v2 is the base language; ISC-WF-1 is additive (a map using
none of W1–W3 compiles and runs unchanged). The grammar additions
(`ruleset`, `use`, `override`, `languages`, `when`;
`concerns/stages.rb:23-51`, `concerns/system.rb:17-24`) are present in
all four grammars.

## 14. Cross-runtime conformance state (2027-01-01 cross-runtime sync; 2027-01-01 semantics-fix follow-up for R10.1/R10.2 and R7.2/R7.3)

Measured with the three must-ship compilers (Ruby interpreter, TS
source build, Python subtree parser) plus the Rust portable grammar
where noted; probes ran on scratch maps in `/tmp` and the results
below are the observed outputs. "agree" = identical output or the same
named error class contract. Rows marked fixed were re-measured after
interscript-ruby#932 and interscript-ts#202 (the 2026-12-31 closure
audit baseline); the TS host runtime implements the scoping in
`src/runtime/context.ts`/`compile-item.ts`, and the default wasm engine
already matched.

Rows marked `†` were re-measured in the semantics-fix follow-up for
§15 items 4–5 (interscript-ruby#933, interscript-ts#203,
interscript-rs#106): the ruby column is `Interscript::Interpreter`,
the ts column the host executor (`engine: "host"`), the py column the
Python subtree, and the Rust corpus maps pin the same vectors. The
Ruby `NativeEngine` (published crate 0.4.8) and the TS default wasm
engine (bundled rs core 0.4.8) inherit the fixes on the next crate
release / wasm roll (owner-held).

| behaviour | ruby | ts | py | state |
|---|---|---|---|---|
| parallel longest-match / duplicate last-wins | agree | agree | agree | §3 |
| `before` / `after` / `not_before` / `not_after` | agree | agree | agree | §4 |
| `any` set/range/list, `maybe`, `some`, capture/ref | agree | agree | agree | §5 |
| local alias in `from` / `to` | agree | agree | agree | §6 R6.1 |
| unaliased dependency import alias | agree | agree | agree | §6 R6.2 |
| aliased dependency: qualified `<alias>.<name>` | resolves | resolves | resolves | §6 R6.3/R6.4 (fixed) |
| aliased dependency: bare alias | error | error | error | §6 R6.3 (fixed) |
| `any(alias)` range alias / string alias | agree | agree | agree | §6 R6.5 |
| `boundary`, `line_start`, `line_end` | agree | agree | agree | §7 |
| `word_boundary`, `non_boundary` | agree (R7.2/R7.3) | agree | agree | §7 R7.2/R7.3 (fixed) |
| `run stage.<n>` / `run map.<a>.stage.<n>` | agree | agree | agree | §8 |
| bare stray identifier in stage body | parse error | parse error | parse error | §8 R8.1 (fixed) |
| `downcase` / `upcase` / `title_case` / `compose` / `decompose` / `separate` | agree | agree | agree | §9 |
| `reverse` / `strip` / `swapcase` stage directive | executes | executes | executes | §9 R9.3 (fixed) |
| `to` fn literal sequential (all six) | agree | agree | agree | §10 R10.1 (fixed) |
| `to` fn literal in a parallel block (all six) | agree (R10.2) | agree † | agree | §10 R10.2 (fixed) |
| ML funcall without a model | named error | named async error | named async error | §12, OPEN |
| embedded tests not run by `transliterate` | yes (`tst-test-1`) | not re-probed | not re-probed | §11 |

The model × runtime conformance matrix (`conformance/*.json`, C1) is
separate and green (WO71): every shipped model is byte-exact in ruby,
ts and py in CI. This table is the ISC **language** surface.

## 15. Open items (tracked — not normative until fixed; items 1–5 closed 2027-01-01)

### Closed in the 2027-01-01 cross-runtime sync

1. **Strict-parse sync for the PG grammar (TS/Py parsers + PG
   artifact).** FIXED — interscript-ruby#932, interscript-ts#202. The
   `noop` alternative is dropped from
   `interscript-ruby lib/interscript/isc/grammar/isc.parg`
   (`comment_item = ("#" *(!%x0A chr)) as comment`), `isc.artifact.json`
   is rebuilt (parsanol 1.8.42.0), and the TS
   `src/isc/grammar/grammar-source.ts` + Python
   `interscript-py/src/interscript/grammar/grammar_source.py` pins are
   re-synced to sha256 `89db6eec…`. A bare stray identifier is a parse
   error in all four grammars (`tst-stray-1`; TS
   `test/isc/parser.test.ts`; Python `tests/test_isc_parser.py`).
   Corpus gate (maps origin/main `dcd18f0`, 491 maps + 8 libs): Ruby
   3.4.13/4.0.7/4.1.0, TypeScript and Python parse 499/499 `.isc` files
   (Python: 489 direct + 10 ISC-WF-1 `use` maps via the dependency
   resolver).
2. **Dependency alias scoping and the qualified form in TS/Py.**
   FIXED — interscript-ruby#932 (Python subtree), interscript-ts#202.
   R6.2–R6.4 implemented: only unaliased dependencies are imports (own
   aliases win); an aliased dependency exposes aliases only as
   `<alias>.<name>` (a bare reference is a named `MapLogicError` /
   named error); qualified references lower to the ruby JsonIR Alias
   shape (`name` + `map`) and resolve through the dependency document's
   imported scope. Additive IR fields `dependencyImports` /
   `dependencyAliases` are emitted only when dependencies are declared
   (absent = legacy all-imports). Tests: `test/isc/aliases.test.ts`
   (TS, 12), `interscript-py/tests/test_aliases.py` (Py). The Rust
   runtime already expanded qualified aliases
   (`interscript-rs src/builder.rs:489+`).
3. **`reverse` / `strip` / `swapcase` stage directives.** FIXED —
   interscript-ruby#932. Ruling: all six fn-literal names are stage
   directives with plain String semantics (WO19 G6, now normative R9.3);
   the Ruby DSL grammar admits `reverse`/`strip`/`swapcase` in
   `concerns/stages.rb:95-100` + the keyword table, the portable
   `grammar/isc.parg` matches, and TS/Py/Rust already executed them.
   Vectors `tst-fn-5`, `tst-fn-6`, `tst-fn-7`.

### Closed in the 2027-01-01 semantics-fix follow-up (items 4–5)

4. **`to` fn literal inside a parallel block.** FIXED —
   interscript-ruby#933 (Ruby Regexp executor + Python subtree),
   interscript-ts#203 (TS host executor), interscript-rs#106 (Rust
   engine, which also gained `title_case` as a `to` target). Ruling
   R10.2 (§10): the named function applies to the matched text on the
   trie path (`tst-up-1`, `tst-fnlit-par-*`) and the megaregexp path
   (`tst-fnlit-mega-*`), for all six fn literals sequentially
   (`tst-fnlit-seq-*`) and in parallel, while duplicate `from`s keep §3
   last-declared-wins (`tst-fnlit-dup-*`). The Ruby `NativeEngine`
   crate pin (0.4.8) and the TS bundled wasm engine inherit the fix on
   the next release/roll (owner-held).
5. **`word_boundary` / `non_boundary` primitives.** FIXED —
   interscript-ruby#933, interscript-ts#203, interscript-rs#106.
   Ruling R7.2/R7.3 (§7): `word_boundary` → `\b` (synonym of
   `boundary`) and `non_boundary` → `\B` (synonym of
   `non_word_boundary`) resolve in every runtime's stdlib alias table;
   vectors `tst-wb-seq`, `tst-nb-seq`, `tst-wb-par`, `tst-nb-par`
   (plus `tst-boundary-seq`, `tst-nwb-seq`). No grammar change: the
   corpus parse gate is untouched and no corpus map uses either name.

### Still open

6. **ML adapter provisioning cross-runtime (owner/runtime decision).**
   §12. Current behavior (re-verified read-only against the runtime
   origin/main heads on 2027-01-01: ruby `c6c3a3e`, ts `d8b29d9`,
   rs `5cea0d4`, Python subtree in ruby; no code change):
   - **Ruby** implements the synchronous provisioning contract on
     `transliterate`: a registered legacy config runs the Rababa gem; a
     model-id-shaped `config:` resolves through the `models.yaml`
     registry (`RegistryError` on an unknown id); an unshaped key raises
     `ExternalUtilError: No rababa config registered under '<key>'`; a
     bare `rababa` raises `MapLogicError` ("rababa requires config:").
     The default `NativeEngine` (extension built without the `ml`
     feature) routes an ML-funcall map to the Regexp executor, still
     synchronously. Pinned by `rababa_model_id_spec.rb` (5 examples)
     and the `semantics_spec.rb` provisioning vector.
   - **TS** implements the same resolution order on its **async**
     surface, `transliterateAsync` (host executor): legacy configs and
     model-id keys (`RegistryError` on an unknown id; `No rababa config
     registered under '<key>'` on an unshaped key). The synchronous
     `transliterate` does not execute ML funcalls: the default wasm
     engine (rs core built without the `ml` feature) raises on
     execution, which the wasm boundary maps to a named
     `IscLoadError: unsupported: funcall "rababa" needs ONNX Runtime
     (the ml feature; native builds only)`; with `engine: "host"` it
     raises a named `SystemConversionError` ("Stage ... contains ML
     function calls (rababa/secryst). Use transliterateAsync() instead
     of transliterate()."). `transliterateAsync` catches the wasm
     funcall-`IscLoadError` and runs the map on the host async
     executor. Observed divergences: the async path defaults a bare
     `rababa` (no `config:`) to `"200"` instead of raising R12.2's
     `MapLogicError`; a bare `rababa` on the wasm sync path reaches the
     rs executor and surfaces as the named `MapLogicError`.
   - **Python subtree** (`interscript-ruby` `interscript-py/`): the
     synchronous executor raises the named `AsyncFunctionError` ("map
     calls ML function 'rababa'; the model layer is not mounted ...")
     until a handler is mounted through `register_async_function`; its
     model layer mounts handlers (e.g. `Model.mount()`) and has no
     built-in `rababa` config resolution.
   - **Rust**: built natively with the `ml` feature (default), `rababa`
     runs synchronously with the same resolution order (legacy config
     `"200"`; model-id keys through the registry; named `Error::Model`
     for unknown/unshaped keys); built without `ml` (wasm and C-ABI
     slices), a configured `rababa` raises the named `Unsupported`
     ("funcall \"rababa\" needs ONNX Runtime (the ml feature; native
     builds only)") and a bare `rababa` raises `MapLogicError: rababa
     requires config:`. `secryst` is not an ISC directive (host stdlib
     function, out of IS-1 scope; parse error).
   All four raise named errors — never an accidental crash — but only
   Ruby and Rust native (`ml`) implement the full synchronous contract
   on `transliterate`; TS provides it asynchronously; the Python
   subtree requires a host-mounted handler. Whether the sync contract
   is required for IS-1 conformance remains an **owner/runtime
   decision** (options below).
7. **Publication (WO74/D2).** §16. Prerequisite: items 1–5 closed or
   explicitly scoped out by the owner — all five are closed (1–3 in
   the 2027-01-01 cross-runtime sync; 4–5 in the 2027-01-01
   semantics-fix follow-up); item 6 is an owner/runtime decision. The
   D2 pre-publication pack is
   `docs/IS-1-v2-publication-pack.md` (status snapshot, WO61
   certification-kit inventory, draft citation block, checklist, link
   and test verification notes). It chooses no version or tag; the
   tag, release artifacts and citation remain **owner-held**.

### Item 6 — ruling options (draft for owner decision; not normative)

Drafted for interscript-models#613. Choosing an option changes no
runtime behaviour; the chosen text would be folded into §12 and §14 in
the release PR. Options A and B are mutually exclusive.

**Option A — unify on one cross-runtime provisioning contract.**
Make the R12.3 resolution order (legacy config → model-id registry →
named unknown-config error) and named provisioning errors one
normative contract with one execution mode on every must-ship runtime.
Two variants:

- **A1 — synchronous on `transliterate` everywhere.** Would require
  the Python subtree to implement `rababa` provisioning and run ONNX
  inference in its synchronous executor, TS `transliterate` to
  provision synchronously (the default wasm engine cannot: the rs core
  has no ONNX Runtime build on wasm32 — a hard build constraint, not a
  missing patch), and every Rust slice to ship `ml` (also impossible
  for wasm). This is a breaking behaviour change for TS and Python and
  still cannot cover wasm consumers; a carve-out for wasm/ML-less
  builds would remain.
- **A2 — one contract, runtime-declared surface.** The provisioning
  contract and named errors are normative on whichever ML surface a
  runtime exposes: Ruby `transliterate` (sync reference), TS
  `transliterateAsync`, Python subtree via a mounted handler, Rust
  native `ml` (sync); an ML-less build (wasm, no-`ml`) raises the
  named unsupported error. Each runtime declares its ML surface in its
  WO61 conformance report. Costs: new normative text in §12/§14; one
  provisioning vector set run per declared surface (bare `rababa`,
  unshaped key, unknown model id, resolved model id); the TS async
  bare-`rababa` default-to-`"200"` divergence and the Python subtree's
  missing `rababa` provisioning must be fixed or explicitly exempted;
  the WO61 report schema gains an ML-surface field.

**Option B — keep the Ruby sync contract + named per-runtime errors as
normative (status quo, codified).** IS-1 v2 normatively requires only:
(i) the R12.3 resolution order when an ML call is executed, and (ii) a
named provisioning error, never an accidental crash (R12.4). The
execution surface is the runtime's own choice: synchronous on Ruby
`transliterate` (and Rust native `ml`), asynchronous on TS
`transliterateAsync`, host-mounted on the Python subtree, and a named
unsupported error where the build has no ML runtime (wasm, no-`ml`
rs). The §12 cross-runtime paragraph and the §14 ML row become
normative text describing the per-runtime surfaces; §14 records the
named-error contract as agree. Costs: no cross-runtime claim that a
`rababa` map executes on the synchronous surface in every runtime; a
third-party implementation must declare its surface; the TS async
bare-`rababa` divergence from R12.2 and the Python subtree's lack of
`rababa` resolution are documented as known per-runtime limits (or
fixed separately — R12.2 stays normative); WO61 L2 assertions use
either the sync named error or the declared async surface.

**Recommendation: Option B**, with the R12.3 resolution order kept
normative for every runtime that executes the call. Rationale: it
matches all four shipped runtimes and the wasm constraint (A1 is not
implementable without dropping browser/wasm consumers and breaking
TS/Python behaviour); it adds no obligation beyond named errors plus
the already-ruled SPEC §6 resolution; and WO61 can certify each
runtime on its declared surface. If the owner requires a single
conformance surface, A2 is the only implementable unification. The
owner's decision is recorded here and in §12/§14 at release.

## 16. Publication (WO74/D2)

Per WO74, IS-1 v2 becomes a citable standard only when (a) tagged as
a spec release on the canonical repo, (b) PDF/HTML artifacts are
attached to the release, and (c) a citation block (BibTeX) renders in
the README and the site spec page. This text is the nucleus; the exact
version and tag (WO74 records `v2.0` as its working candidate), the
release artifacts and the citation are **owner-held** and are not
created by this draft.

The pre-publication pack is
`docs/IS-1-v2-publication-pack.md` (models#614): the §15 status
snapshot, the WO61 certification-kit inventory, a draft citation block
with placeholders, a pre-publication checklist, and link/test
verification notes. It deliberately chooses no version number or tag.
