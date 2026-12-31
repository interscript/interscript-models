# IS-1 v2 — the ISC language specification (normative semantics)

Status: **DRAFT v2** (revision 2026-12-31 — A4 closure audit;
2027-01-01 — §15 items 4 and 5 closed: R10.2 fn literals in parallel,
R7.2/R7.3 boundary synonyms). Code anchors are `interscript-ruby`
origin/main `2e82155` (2026-12-31) and the closure vectors of
interscript-ruby#931. This is a draft, not a released standard:
publication is owner-held (WO74/D2, §16).

**How to read this document.** Sections 1–13 and 16 are normative.
Each ruling names its grammar anchor (`interscript-ruby
lib/interscript/isc/grammar/concerns/*.rb`), its reference-interpreter
anchor (`lib/interscript/interpreter.rb`, `lib/interscript/stdlib/`),
and the frozen vector that pins it (`interscript-ruby
spec/isc/semantics_spec.rb` unless another file is named). Section 14
records the cross-runtime state measured on 2026-12-31. Section 15
lists the items the audit found NOT agreed across the must-ship
runtimes; those are **OPEN** and are not normative until fixed.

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
| 8 | aliases (local/remote/imported) + dependency resolution | RULED in the reference (#823 + closure); cross-runtime scoping/qualified form OPEN | `tst-alias-1`, `tst-alias-2`, `tst-alias-imp-1`, `tst-alias-qual-1`, `tst-alias-bare-1`, `tst-alias-any-1`, `tst-alias-any-2` |
| 9 | metadata contract + embedded tests | RULED (#822) | `tst-test-1` |
| 10 | charset/casing directives | directives RULED; `to` fn literals RULED (R10.1/R10.2, 2027-01-01); `reverse`/`strip`/`swapcase` stage directives OPEN | `tst-fn-1`, `tst-fn-2`, `tst-up-1`, `tst-item-1`, `tst-fnlit-*` |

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
- **OPEN (see §15)**: the parsanol (PG) grammar still consumes bare
  identifiers as `noop`, so the TS and Python generated parsers (and
  the PG artifact path) accept `stage main { strayident }` while
  Ruby and Rust reject it.

## 9. Stage-level directives

Directives execute at their rule position on the whole string
(`interpreter.rb:286-296`; `Node::Rule::Funcall` dispatch
`interpreter.rb:295-296`):

| directive | grammar | behaviour |
|---|---|---|
| `downcase`, `upcase` | `concerns/stages.rb:92-97` | lowercase / uppercase the whole string (vectors `tst-fn-1`, `tst-fn-2`) |
| `title_case [word_separator: "..."]` | `concerns/stages.rb:92-97` | capitalize word initials (`stdlib/functions.rb:6-10`) |
| `compose`, `decompose` | `concerns/stages.rb:99-103` | NFC / NFD (`stdlib/functions.rb:42-48`) |
| `separate [separator <item>]` | `concerns/stages.rb:84-90` | join characters (§3; vectors `tst-sep-1`, `tst-sep-2`) |
| `rababa <kwarg-list>` | `concerns/stages.rb:105-110` | ML funcall (§12) |

- **R9.1** `run` takes no kwargs: kwargs belong to declared funcall
  directives (`tst-fn-3`; `concerns/stages.rb:158-164`).
- **R9.2** `unseparate` is not an ISC directive (§3).
- **OPEN (see §15)**: `reverse`, `strip`, `swapcase` are accepted as
  stage directives by the TypeScript/Python/Rust grammars (WO19 G6:
  `lib/interscript/isc/grammar/isc.parg:177-181`,
  `grammar/isc.parg`) and execute in TS/Py, but the Ruby DSL grammar
  (`concerns/stages.rb:92-97`) rejects them with a `ParseError`.

## 10. Casing and fn literals in `to`

- **R10.1** In a **sequential** rule, `sub <from> to upcase` /
  `to downcase` (and a `to` fn literal in general) applies the
  function to the **matched text**, not to the whole string
  (`interpreter.rb:286-294`; the matched text of `any("a".."c")` under
  `to upcase` on `abc` is `ABC` in all three compilers). Vectors
  `tst-fnlit-seq-*` cover all six fn literals.
- **R10.2** R10.1 holds in a **parallel** block too (closed
  2027-01-01): a `to` fn literal applies the function to the **matched
  text** — literal or `any`-class `from` on the trie path (vector
  `tst-up-1`; `tst-fnlit-par-*`) and on the megaregexp path under
  constraints (vectors `tst-fnlit-mega-*`). The block stays on the trie
  path, so §3 last-declared-wins for duplicate `from`s is preserved
  (vectors `tst-fnlit-dup-*`). All six fn literals (`upcase`,
  `downcase`, `title_case`, `reverse`, `strip`, `swapcase`) behave this
  way sequentially and in parallel; fixed in interscript-ruby#933
  (Regexp executor + Python subtree), interscript-ts#203 (host
  executor) and interscript-rs#106 (Rust engine; `title_case` added as
  a `to` target). §15 item 4.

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

## 14. Cross-runtime conformance state (closure audit 2026-12-31; 2027-01-01 re-measure for R10.1/R10.2 and R7.2/R7.3)

Measured with the three must-ship compilers (Ruby interpreter, TS
source build, Python subtree parser) plus the Rust portable grammar
where noted; probes ran on scratch maps in `/tmp` and the results
below are the observed outputs. "agree" = identical output or the same
named error class contract.

| behaviour | ruby | ts | py | state |
|---|---|---|---|---|
| parallel longest-match / duplicate last-wins | agree | agree | agree | §3 |
| `before` / `after` / `not_before` / `not_after` | agree | agree | agree | §4 |
| `any` set/range/list, `maybe`, `some`, capture/ref | agree | agree | agree | §5 |
| local alias in `from` / `to` | agree | agree | agree | §6 R6.1 |
| unaliased dependency import alias | resolves | resolves (loader) | resolves (loader) | §6 R6.2 |
| aliased dependency: qualified `<alias>.<name>` | resolves | **error** | **error** | OPEN |
| aliased dependency: bare alias | **error** | resolves | resolves | OPEN |
| `any(alias)` range alias / string alias | agree | agree | agree | §6 R6.5 |
| `boundary`, `line_start`, `line_end` | agree | agree | agree | §7 |
| `word_boundary`, `non_boundary` | agree (R7.2/R7.3) | agree | agree | §7 R7.2/R7.3 |
| `run stage.<n>` / `run map.<a>.stage.<n>` | agree | agree | agree | §8 |
| bare stray identifier in stage body | **parse error** | accepts (noop) | accepts (noop) | OPEN |
| `downcase` / `upcase` / `title_case` / `compose` / `decompose` / `separate` | agree | agree | agree | §9 |
| `reverse` / `strip` / `swapcase` stage directive | **parse error** | executes | executes | OPEN |
| `to` fn literal sequential (all six) | agree | agree | agree | §10 R10.1 |
| `to` fn literal in a parallel block (all six) | agree (R10.2) | agree † | agree | §10 R10.2 |
| ML funcall without a model | named error | named async error | named async error | §12, OPEN |
| embedded tests not run by `transliterate` | yes (`tst-test-1`) | not re-probed | not re-probed | §11 |

The model × runtime conformance matrix (`conformance/*.json`, C1) is
separate and green (WO71): every shipped model is byte-exact in ruby,
ts and py in CI. This table is the ISC **language** surface.

† R10.2 and R7.2/R7.3 were re-measured 2027-01-01 after the fixes in
interscript-ruby#933 (Ruby Regexp executor + Python subtree),
interscript-ts#203 (TS host executor) and interscript-rs#106 (Rust
engine; `title_case` added as a `to` target). The ruby column was
measured on `Interscript::Interpreter`, the ts column on the host
executor (`engine: "host"`) and the py column on the Python subtree;
the Rust corpus maps pin the same vectors. The Ruby `NativeEngine`
(binds the published `interscript` crate 0.4.8) and the TS default wasm
engine (bundles the rs core 0.4.8) inherit the same fixes on the next
crate release / wasm roll; both releases are owner-held. Rows without
the marker are the 2026-12-31 audit observations.

## 15. Open items (tracked — not normative until fixed; items 4–5 closed 2027-01-01)

1. **Strict-parse sync for the PG grammar (TS/Py parsers + PG
   artifact).** `lib/interscript/isc/grammar/isc.parg:164` still has
   `comment_item = ... / ((!(keyword) identifier) as noop)`; drop the
   `noop` alternative, rebuild `isc.artifact.json`, re-sync
   `interscript-ts src/isc/grammar/grammar-source.ts`
   (`scripts/sync-isc-grammar.mjs`, sha pin `16959643…`) and
   `interscript-ruby interscript-py/src/interscript/grammar/grammar_source.py`
   (`sync_isc_grammar.py`), and flip the TS test that asserts the old
   behaviour (`interscript-ts test/isc/parser.test.ts:404` "silently
   drops stray identifiers in stage body for Ruby parity"). Gate: the
   corpus is strict-clean (489/489 on Ruby DSL CI) and the Rust
   portable grammar (`grammar/isc.parg:220-222`) is already strict.
2. **Dependency alias scoping and the qualified form in TS/Py.**
   TS/Py lower `<alias>.<name>` to an alias literally named
   `"alias.name"` (`ts src/isc/grammar/actions.ts:205-206`; `py
   grammar/actions.py:314-315`) and resolve bare aliases across every
   declared dependency map (`ts src/runtime/context.ts:59-78`; `py
   context.py:52-69`). Fix to R6.2–R6.4 (imports only from unaliased
   dependencies; `<alias>.<name>` resolves the dependency's alias).
   The Rust runtime already expands qualified aliases
   (`interscript-rs src/builder.rs:489+`).
3. **`reverse` / `strip` / `swapcase` stage directives.** The Ruby
   DSL grammar rejects them; TS/Py/Rust accept and execute them. Add
   them to `concerns/stages.rb:92-97` (the Ruby stdlib functions
   already exist, `stdlib/functions.rb:30-40`) or remove them from
   the other grammars. `grammar/isc.parg` and the PG grammar already
   carry all six fn names as keywords.
4. **`to` fn literal inside a parallel block — CLOSED 2027-01-01.**
   R10.1 now holds in parallel blocks too (R10.2, §10): the named fn
   applies to the matched text on the trie path (`tst-up-1`,
   `tst-fnlit-par-*`) and the megaregexp path (`tst-fnlit-mega-*`),
   for all six fn literals sequentially (`tst-fnlit-seq-*`) and in
   parallel, while duplicate `from`s keep §3 last-declared-wins
   (`tst-fnlit-dup-*`). Fixed in interscript-ruby#933 (Ruby Regexp
   executor + Python subtree), interscript-ts#203 (TS host executor)
   and interscript-rs#106 (Rust engine, which also gained `title_case`
   as a `to` target). The Ruby `NativeEngine` crate pin (0.4.8) and the
   TS bundled wasm engine inherit the fix on the next release/roll
   (owner-held).
5. **`word_boundary` / `non_boundary` primitives — CLOSED 2027-01-01.**
   R7.2/R7.3 (§7): `word_boundary` → `\b` (synonym of `boundary`) and
   `non_boundary` → `\B` (synonym of `non_word_boundary`) resolve in
   every runtime's stdlib alias table; vectors `tst-wb-seq`,
   `tst-nb-seq`, `tst-wb-par`, `tst-nb-par` (plus `tst-boundary-seq`,
   `tst-nwb-seq`). No grammar change: the 489-file corpus parse gate is
   untouched and no corpus map uses either name. Fixed in
   interscript-ruby#933, interscript-ts#203 and interscript-rs#106.
6. **ML adapter provisioning cross-runtime (owner/runtime decision).**
   §12. Current observed behavior (confirmed 2027-01-01; no code change):
   - **Ruby** implements the synchronous provisioning contract: a
     model-id-shaped `config:` resolves through the `models.yaml`
     registry (`RegistryError` on an unknown id); an unshaped key raises
     `ExternalUtilError: No rababa config registered under '<key>'`; a
     bare `rababa` raises `MapLogicError` ("rababa requires config:");
     the `NativeEngine` routes an ML-funcall map to the Regexp executor.
     Pinned by `rababa_model_id_spec.rb` (5 examples) and the
     `semantics_spec.rb` provisioning vector.
   - **TS**: the host executor's synchronous `transliterate` raises a
     named `SystemConversionError` ("Stage \"main\" contains ML function
     calls (rababa/secryst). Use transliterateAsync() instead of
     transliterate()."); provisioning runs through `transliterateAsync`.
     The bundled wasm engine (rs core built without the `ml` feature)
     rejects `rababa config:` at load with a named
     `IscLoadError: unsupported: funcall "rababa" needs ONNX Runtime
     (the ml feature; native builds only)`; a bare `rababa` still raises
     the named `MapLogicError: rababa requires config:`.
   - **Python subtree**: raises the named `AsyncFunctionError` ("map
     calls ML function 'rababa'; the model layer is not mounted …")
     until a model layer is mounted through `register_async_function`.
   - **Rust**: `rababa` runs through its own IMF/ONNX path only when
     built with the `ml` feature (native); without it the call raises
     the named `Unsupported` error. `secryst` is not an ISC directive
     (host stdlib function, out of IS-1 scope; parse error).
   All four raise named errors — never an accidental crash — but only
   Ruby implements the full synchronous contract on `transliterate`.
   Whether the sync contract is required for IS-1 conformance remains
   an **owner/runtime decision**.
7. **Publication (WO74/D2).** §16. Prerequisite: items 1–5 closed or
   explicitly scoped out by the owner.

## 16. Publication (WO74/D2)

Per WO74, IS-1 v2 becomes a citable standard only when (a) tagged as
spec release v2.0 on the canonical repo, (b) PDF/HTML artifacts are
attached to the release, and (c) a citation block (BibTeX) renders in
the README and the site spec page. This text is the nucleus; the
release tag, artifacts and citation are **owner-held** and are not
created by this draft.
