# WO17 — improvement backlog (post ISC-WF-1 + ALA-LC batches)

Status: BACKLOG — ranked, evidence-linked; the next /goal executes it.
Everything else in this ledger is landed or owner-held.

## 1. Grammar single-sourcing (parsanol v2 → TS/Py codegen) — structural

The four runtimes hand-sync their grammar copies (ruby + rs vendor
`isc.parg`; ts + py are hand ports). The drift class is proven, not
hypothetical: TS shipped override rows as bare stage rules until the
maps pilot exposed it (§4.2.6 amendment + ts test); rs keeps
`ruleset` out of its keyword table (documented §2 divergence).
Direction: `.parg` stays the single source; the TS and Py parsers are
GENERATED from it. Land incrementally: (a) cross-grammar parity
harness (parse the 428-file corpus + WF-1 fixtures through ruby and
the candidate generator, require structural IR equality); (b) switch
the TS parser to generated output behind full-corpus + conformance
parity; (c) same for Py. The rs vendored copy joins when its grammar
hosting moves to parsanol-rs's published artifact.

## 2. Ruby parity closure — bug class

`Item::Alias#max_length` raises NotImplementedError; 33 golden rows
diverge across 4 Arabic maps (un-ara-Arab-Latn-1971/1972, odni-rus
Arabic variants — the ruby gate lists them as pre-existing). Fix
max_length for alias items in the reference runtime; the
cross-runtime comparison drops to zero deltas outside nothing — the
standing 33-row exemption retires. Prove with
`ruby -Ilib tools/isc_wf1_golden_gate.rb --parity` reaching 0 and the
rs golden unchanged.

## 3. Additivity as infrastructure (maps CI, all four runtimes)

The golden harness lives in rs tests (sibling-gated) with ad-hoc
mirrors: ts `test/golden-isc-wf0.test.ts`, ruby
`tools/isc_wf1_golden_gate.rb`. py has NO permanent test (verified
manually during #833). Promote: a maps-CI job that, on every PR,
runs all four gates against `tests/golden/isc-wf0.jsonl`
(12,337 rows / 428 maps) + a permanent golden test in interscript-py
mirroring ts's (sibling-gated, adopting-maps exempt list honored).
Also cover the rs quirk while there: `iscrs capture` skips the
ruleset-only `thai-latn` lib at direct load (no stages) — the loader
should accept ruleset-only docs.

## 4. WF-1 adoption sweep (reuse the new language)

Candidates with proven duplication: (a) the Arabic-script
sukun-strip / mark-order / long-vowel machinery now copied across the
11 batch-2 maps (din-ara technique notes) — shared ruleset + per-map
overrides, byte-identical per-pass proof required; (b) ODNI/UN
Cyrillic table overlaps; (c) Devanagari medial tables (partial share
— overrides heavy, measure before committing). W3's first real
adoption: only with document evidence (the ISO 9 pilot dissolved on
PDF evidence; ICAO 9303's split multi-language map #168 is the
candidate to re-examine). Each conversion: adopting-maps.txt entry +
golden zero delta (refactors) or justified deltas (semantic, owner-
visible).

## 5. Conformance depth

Embedded tests cover rows the documents exemplify. Where the source
document has a machine-readable text layer, generate exhaustive
per-row tests (every table row, upper+lower) — batch-3's chu/rue did
this by hand (176 rows); make it a tool. Test-from-source stays the
rule; generated tests get a generation-commit note.

## Owner-held (unchanged)

PyPI publisher registration + first py version (workflow in place,
ruby #839); Hebrew vocalization data; urd-g2p license_review; B3
stage-2 ship (MIXED verdict); ISO 259/7098/15919 source acquisition;
release-assets pipeline retire-or-revive (#429); monorepo vestigial
disposition.

## Execution log (2026-11-11)

| # | Item | Status | Evidence |
|---|------|--------|----------|
| 2 | Ruby parity closure | DONE | interscript-ruby PR #840 MERGED: `Item::Alias#max_length` counts 1 for any alias (rs parity, the golden source). Ruby golden gate: `rows: 12337 ... delta vs golden (cross-runtime): 0` — was 33 (un-ara-Arab-Latn-1971/1972, odni-rus Arabic variants). TDD: both new specs watched failing first; suite 409 examples 0 failures. The standing cross-runtime exemption is retired. |
| 3 | Additivity as infrastructure | DONE | (a) PERMANENT py golden test: interscript-ruby PR #841 MERGED — `interscript-py/tests/test_golden_capture.py` replays 12,337 rows byte-identically through the in-process py runtime (83 s); harness detection proven against a doctored golden (one flipped row → failure names exactly that map). (b) The py port of the ts #124 constraint class-context fix rode in the same PR — the in-process path diverged on exactly 5 rows pre-fix (all alalc-ell-Grek-Latn-2010), 4 regression specs watched failing first. (c) MAPS-CI GATES: maps PR #268 MERGED — `.github/workflows/additivity-gates.yml`, four parallel jobs (rs/ts/ruby/py) replaying the golden on every PR + main push; first run surfaced two workflow bugs (ruby gate needed `bundle exec`; rs gate hits the parsanol dev path dep — rewritten to the version requirement, mirroring rs publish.yml) and a merge race on the py test file; all four gates green on the fixed run. |
| 4a | WF-1 adoption sweep: Malay/Jawi pilot | DONE | maps PR #269: `libs/jawi-latn.isc` carries the two shared runs of alalc-zsm-Arab-Latn-2011 / alalc-jav-Arab-Latn-2012 (`malay_jawi_common_a` 50 rules, `malay_jawi_common_b` 10 rules — 60 of zsm's 61 rules are byte-identical to jav's; jav inserts 3 Javanese consonants ڎ/ڟ/ۏ between the runs). Per-pass proof: compiled IR before/after IDENTICAL once sequential composition is flattened (60/63 ordered rules byte-equal; the `sequence` wrapper flattens away). rs sweep 12,337/0; ruby golden gate 0 delta, 0 exempt. |
| 4b | WF-1 sweep: remaining clusters | OPEN | Hebraic pair (alalc-lad-Hebr-Latn-2025 ∩ alalc-jba-Hebr-Latn-2011: 27 identical plain rows) is the next candidate; the Arab-script maps share only ~12 rows each — low value. Use `use` at STAGE level only: splicing inside a `sequence` block silently emits zero rules (the converter expands stage-level items only; §2 makes `use` a stage_item) — a spec question for the grammar round. |
| 4c | W3 adoption | OPEN | No corpus adoption; ICAO 9303's split multi-language map (#168) remains the candidate to re-examine — document evidence required. |
| 1 | Grammar single-sourcing | IN PROGRESS | Step 4a: the cross-grammar parity harness (maps `scripts/parse-parity.mjs`, ts+py normalizers, 434-file corpus) — agent campaign in flight. The generated-parser switch follows behind its audit. |
| 5 | Conformance depth | OPEN | Exhaustive per-row test generation from source text layers (batch-3's chu/rue did it by hand, 176 rows). |
| 6 | rs loader ruleset-only libs | OPEN | `iscrs capture` skips the ruleset-only `thai-latn` lib at direct load (no stages); the loader should accept ruleset-only documents. |

Owner-held (unchanged): PyPI publisher registration + first py version
(workflow in place, ruby #839); Hebrew vocalization data; urd-g2p
license_review; B3 stage-2 ship; ISO 259/7098/15919 source
acquisition; release-assets pipeline retire-or-revive (#429); monorepo
vestigial disposition.

## Harness audit (2026-11-11, step 4a landed)

The cross-grammar parity harness landed as maps PR #270
(`scripts/parse-parity.mjs`: ts `parseIsc`+`expandDocument` and py
`parse_isc` projected onto one canonical schema; deterministic,
~11 s/corpus run, `--json` report, non-zero exit on divergence).

**Audit at origin/main 3bc9098: parity 408/433; 6 divergence kinds in
four stories:**
1. py `none`→empty-string lowering (documented behavior in py's
   builder) — 493 items / 16 files; normalizer-level note.
2. `any_character` typing (ts function-item vs py alias-item) — 47
   items / 3 files; normalizer-level.
3. Written constraint order lost by py (fixed field order) — 5 files;
   normalizer-level.
4. **SEMANTIC: py `use`-with-override placement** — ts/ruby join ALL
   override rows into the trailing parallel block (§4.2.6); py
   appended unmatched additions as bare stage rules (bgnpcgn-tha
   344 vs 327+17; alalc-tha 1523 vs 327+1196). FIXED in
   interscript-ruby PR #842 with failing-first placement specs; the
   in-process golden (12,337 rows) stayed green in-suite.

**Hardening finding (unfixed, both ts and py):** the stage/rule/
override body loops lack an end-of-source guard — an unrecognized
token that swallows its closing brace spins forever at EOF (synthetic
one-liner repro hangs tsx at 100% CPU; the corpus is safe today; the
harness's `--timeout` watchdog flags any file that trips it). Fix in
the grammar single-sourcing round.

CONFIRMED post-#842 (harness re-run against ruby main with the fix,
2026-11-11): parity 410/433, 3 divergence kinds (item-kind 678,
constraints 144, item-value 4) — the two thai pilot files joined; the
remainder is the normalizer-level stories, which the generated-parser
switch (step 4b) resolves at the root. 4b campaign in flight.

## Step 4b landed (2026-11-12): the TS parser is generated from the .parg

interscript-ts PR #128 MERGED (branch `wo17/generated-parser`): the
ISC parser is now generated from the canonical ruby `.parg`
(vendored verbatim in `src/isc/grammar/grammar-source.ts`,
sha256-pinned with a no-drift test; refreshed via
`scripts/sync-isc-grammar.mjs`). Four modules: parg-reader (PARG
lexer/parser/compiler ported from Parsanol), peg.ts (table-driven PEG
interpreter + parsanol's CanFlatten semantics), actions.ts
(capture tree → IscDocument, each deliberate quirk carrying a
DEVIATION comment). `parseIsc`'s public API unchanged (parser.ts
re-exports the generated entry).

**Measured evidence (harness runs pasted in the PR body):**
- Capture trees vs the ruby artifact parser: **434/434
  byte-identical**.
- Documents vs the replaced hand parser: **434/434 identical**.
- Cross-grammar harness (generated on the ts side): **411/434 — the
  SAME 23 files and divergence-kind counts as the hand parser on the
  same day** (the gap is by design of the py normalizers: py re-sorts
  constraint kinds into fixed fields and lowers `none` to `""`; the
  incumbent sits at exactly the same 411/434).
- ts suite: 364 passed / 4 skipped / 0 failed; tsc + eslint +
  prettier clean; PR CI green incl. the ISC parser parity (289 maps),
  conformance matrix, Node 20/22.

**Owner-flagged findings (alignment decisions, not regressions):**
1. Three grammar extensions live only in the generated parser's
   documented `GRAMMAR_EXTENSIONS` block (corpus-proven dormant):
   `any_arg` item fallback (ruby DSL has it, canonical `.parg` drops
   it, rs copy keeps it); block-rule outside-brace `when` (ruby
   parses INSIDE-brace only — ts and py only outside: a newly-found
   cross-runtime divergence); hyphenated `run map.x-y` dep names
   (ts-only lenience; ruby rejects).
2. `\UXXXX` escapes: the grammar decodes them; hand-ts and py both
   mangle to `U`+digits. Six corpus maps use `\U` — the generated
   parser mirrors the incumbent for swap-safety; aligning all three
   runtimes is an owner decision.
3. Performance: the interpreter runs the full corpus in ~18 s
   (packrat-memoized; harness timeout 600 s).

**Status: WO17 steps 1-4 complete.** The py parser switch to
generated output remains the follow-up (the harness judges it; the
py normalizer stories above are resolved at the root by the same
move). Open sweep items: Hebraic cluster ruleset, W3 corpus adoption,
conformance depth, rs ruleset-only lib loading, EOF-spin hardening
(subsumed by the grammar round). Owner-held set unchanged.

## Py leg landed (2026-11-12): the py parser is generated from the same .parg

interscript-ruby PR #843 MERGED: `interscript-py/src/interscript/grammar/`
mirrors the ts milestone module-for-module (grammar_source.py vendoring
the SAME sha256-pinned .parg as ts; parg_reader.py; peg.py with two
py-specific additions — match-span recording for the byte-exact
from_source override key, and failure diagnostics rendering the two
suite-pinned hand-parser error messages from real parse state;
actions.py → IscDocument). The W1/W2 expansion, document model and
converter stay in isc.py; `parse_isc`'s public API unchanged; the ~900
-line hand scanner is replaced.

**Measured: py-vs-py parity driver 434/434 identical-to-hand (canonical
schema AND raw field-for-field, byte-exact from_source); maps harness
411/434 — same score, same 23 files, zero status flips vs the
incumbent; py failure set byte-identical to a pristine origin/main run
(18 pre-existing environment gaps, parser-independent); golden
additivity green in-suite.**

**Owner-flagged tradeoff**: interpreter perf — 434-file corpus ~86 s vs
hand's ~7 s (megabyte jamo/hanja maps dominate; golden gate 86→187 s,
suite 107→306 s). Documented in isc.py with closure-compilation
follow-ups that don't touch semantics. A fourth GRAMMAR_EXTENSION
(use-in-pass splicing, pinned by the py suite, corpus-dormant) joins
the ts trio; the cross-runtime `when`-position and dep-name divergences
remain owner alignment decisions.

**WO17 COMPLETE: all four steps landed. The .parg grammar is now the
single semantic source for the ts and py parsers, judged continuously
by the parity harness and the maps-CI four-runtime additivity gates.**

## Follow-ups landed (2026-11-12)

| Item | Status | Evidence |
|------|--------|----------|
| rs loader ruleset-only libs | RESOLVED-AS-WORKING | thai-latn loads fine in rs (transliterate probe reaches stage execution; only a missing-main stage errors, like any map). The capture "1 load error" was always var-ara-Arab-Arab-rababa (the ML-funcall map rs slice 1 rejects — consistent with the other runtimes). interscript-rs PR #15 MERGED: capture now reports load errors by map + cause instead of a silent count. |
| EOF-spin hardening | RESOLVED by 4b | The malformed-input repro that hung both hand parsers at 100% CPU now rejects cleanly on the generated parsers: ts `IscParseError ... Failed to match isc_source` (line 4:0); py rejected in 0.01 s (line 4:18). The hand parsers carrying the bug no longer exist. |
| Hebraic cluster sweep | DONE by the OWNER | maps PR #273 (ronaldtse) MERGED: `libs/hebr-latn.isc` + alalc-lad-Hebr-Latn-2025 / alalc-jba-Hebr-Latn-2011 refactored to the shared rulesets — 12 CI checks green incl. the four additivity gates. (The coordinator's agent was stopped before opening a competing PR; the owner landed their own version.) Corpus sweep on the merged corpus: 12,337/0. |
| Conformance depth (tool + first map) | DONE | maps PR #272 MERGED: `scripts/gen-row-tests.mjs` (rows JSON → provenance-marked ISC tests block; duplicate/empty validation; generated-by marker) + `scripts/row-sources/alalc-vai-Vaii-Latn-2010.json` + alalc-vai-Vaii-Latn-2010 extended 11 → 251 tests (240/240 rule froms covered, ZERO transcribe-vs-map divergences — the map proven a complete faithful transcription; 251/251 pass through the ts runtime; all 12 gates green). |

Remaining (unchanged): W3 corpus adoption (document evidence required);
py generated-parser perf (closure compilation); grammar alignment
decisions (when-position, U-escapes, the four documented extensions) —
owner-held. The conformance-depth tool is now available for the other
thin-test maps (hye 134/12, zgh 43/14, chr 85/18) as future work.

## Full close-out (2026-11-12): releases + issue triage

**Release round ("fully release all engine and runtimes")** — every
channel verified live against its registry API:
- interscript-maps **3.2.0** — rubygems + IR/isc artifacts with
  sha256 sidecars. First attempt pushed the gem from a STALE local
  origin/main ref (tag landed on the pre-bump commit, built 3.1.0,
  rubygems rejected the duplicate — registry safe, nothing wrong
  shipped); tag deleted and re-pushed at the true 3.2.0 commit.
  Lesson: `git tag <v> origin/main` AFTER re-fetching, and verify the
  tagged tree's version file before pushing.
- interscript (npm) **5.12.0** — the generated-parser release
  (lint/build/test/publish, provenance), verified via dist-tag.
- interscript (rubygems) **3.5.0** — parity closure + py generated
  parser + override-placement parity; full suite green.
- interscript (crates.io) **0.2.1** — capture load-error visibility;
  dispatch green on the first try (the publish.yml fixes held).
- interscript-py: PyPI remains owner-gated (publisher registration);
  the dispatch-ready workflow is in place (ruby #839).

**GH issue triage (68 open → 24 closed with evidence, rest triaged):**
- maps: 17 closed — every implementable system request verified at
  its exact requested id in the corpus (ava/sah/udm/syr+syc/oss/krc/
  kbd/chv BGN-PCGN Cyrillic set, odni-kur-2011, odni-bel as the 2015
  edition, bgnpcgn-prs-2007 + yaghoubi, bgnpcgn-pus-1968, iu-Cans-
  2013 with the itk-1976 source-gate noted), GHA currency (#177),
  the OGC 11-122r1 mapping fix (#50), the Arabic diacritic-drop
  stage (#4, var-ara-Arab-Arab-rababa), the superseded GNDB
  analysis (#7). Left open honestly: #10 (tir tests — Tigrinya
  ፀ-rows still missing; gen-row-tests applies), #24/#28/#29/#30/#31/
  #32/#37/#43/#44/#47/#48/#49 (source-gated systems), #51-54
  (pinyin-IPA variants), #162/#172/#173 (source-gated).
- ruby: 5 closed — the Rust runtime (#325: the shipped crate), ML
  integration (#351, #528: the in-gem IMF runtime + published
  models), Khmer (#717: alalc-khm + khm-phonemic-1.0), title_case
  docs (#205: the site reference). Roadmap/design items stay open.
- ts: #10 closed (browser support matrix documented, PR #133);
  #111 (the zero-size-tensor conformance failure on real artifacts)
  under active root-cause investigation (agent campaign).
- site: 3 closed — architecture alignment (#214: Astro 7/Tailwind 4/
  Vue islands shipped), Web API docs (#103: api.astro + api-docs
  pages), ICL documentation (#85: the ISC language reference +
  Workflow_Extension). #215 (ICS distribution page) stays open as
  content-roadmap.
- interscript org (#2/#4) and the ruby roadmap/design set (#713-709,
  #633, #687, #541, #342, #335, #334, #329, #309, #253, #204, #200,
  #45, #31, #743, #740): roadmap/owner-domain, open.

**Site**: Libraries page rewritten (the Rust runtime section, the
current Ruby surface — the legacy secryst gem path superseded —
289→428 systems, the grammar single-sourcing note), interscript dep
^5.12.0, catalogue regenerated 428/428 (PR #234).

## ts #111 closed (2026-11-12): root cause + runtime defense

interscript-ts PR #134 MERGED; issue #111 closed. Root cause
(re-established from live evidence): fp16 graph I/O meeting the
onnxruntime-node binding — the issue-era fp16 exports shipped
encoder/logits tensors as float16; ORT's JS Tensor constructor
converts float16 feeds to a native Float16Array view on Node >= 24,
and the N-API binding reads that buffer as 0 bytes (`expected N, got
0`, size-independently; the issue's own arithmetic proves it: 288512
= 98x1472x2 fp16 elements). Node-version dependence verified live
(20/22 decode; 24/26 break). The windows.ts suspicion in the issue
body is exonerated.

The shipped artifacts were repacked to fp32-IO in place (WO79,
2026-10-21), so both conformance legs pass today — but the runtime
had zero defense. The fix: reject fp16 feeds with a named
artifact-contract error pointing at normalize_fp16_io.py, locked by
a 1KB fp16-IO regression fixture on both runtime branches (red
before the fix). Full suite 352 green; fp16 conformance leg green
post-fix; PR CI all green (rebased onto main post-dependabot).

**Artifact-side follow-up for the owner**: SPEC.md does not yet
mandate fp32 graph I/O — a SPEC line would make the runtime guard's
contract normative.

## WO18 round (2026-11-13): 100% four-runtime parity + acceleration

Audit landed: maps PR #275 MERGED (docs/parity/ — feature matrix,
95 probe maps, battery.tsv, timings: ts 16.0s, rs 79.2s, py 80.7s,
ruby 161.5s per 428-map parse; 12 ranked gaps G1-G12).

### G2 FIXED (rs §5.1 declaration gate) — interscript-rs PR pending

rs `guard_applies` checked only the rule's `when` list against the
selection; nothing consulted `Document.languages`. An undeclared
selection (`tst-lang-nodecl --lang kur`) activated matching guards
(ruby/ts/py: inert — the canon). Fix: `execute_stage` gates the
selection per document (`language.filter(|l| doc.languages.contains
(l))`) before every guard check — covers parallel filter, sequence
skip, and §5.3 dependency threading (each doc gates on its own
declaration). TDD: two new fixtures (rs-wf-nodecl: guards with NO
languages decl; rs-wf-subset: `when rus` outside declared `kur` —
both were RED: rs fired the guard; now GREEN, full suite green).
`rs-wf-override.isc` gains `languages kur` (the fixture's `when kur`
override test was itself pinning the violation).

### GRAMMAR BUG FOUND (via the G2 fixture — queue through the canonical pipeline)

`keyword` (isc.parg line 122) does NOT list `ruleset`, but
`languages_decl` / `when_clause` / `alias_reference` / `alias_arg`
guard their ident lists with `!(keyword)`. `languages kur ruleset r1
{...}` therefore parses `ruleset` and `r1` as LANGUAGE idents and
then fails at the `{` (reproduced: iscrs parse, offset at the
brace; `languages kur stage ...` parses fine because `stage` IS
guarded). Latent since the WF-1 grammar landed — no corpus map
declares languages before a ruleset, and rs-wf-override was the
first fixture to combine them. Fix path: add `ruleset` to the
keyword rule in the CANONICAL ruby .parg, re-pin the rs vendored
copy, regenerate ts (sync-isc-grammar.mjs) and py (grammar_source
pin) — BLOCKED until the py-perf agent lands (its PR touches py
grammar files; regeneration would collide).

### WO18 progress (2026-11-13 continued)

- **G2 MERGED**: interscript-rs #17 (rebase-merge, 50e50da) — per-document
  §5.1 declaration gate in execute_stage; two new fixtures + suite green.
- **py perf VERIFIED post-stall** (agent stalled at measurement; work was
  already committed on wo18/peg-closure-compile): parity driver canonical
  435/435 + raw 435/435 vs the hand parser (7a84260); embedded-map suite
  0-failed; corpus timing re-measured (see PR body).
- **STALE BUNDLED ARTIFACT diagnosed + fixed**: py local pytest failed 6
  un-* maps (yu/ya vs ju/ja) — the bundled curated subset
  (tests/data/maps-ir, generated 2026-11-03) predates the UN reissue batch;
  CI never sees it (full artifact via INTERSCRIPT_MAPS_IR). Refreshed from
  the canonical channel (maps-ir-3.2.0 tarball, sha256-verified): 39 IR
  files + manifest + SHA256SUMS; embedded suite 0-failed on the refreshed
  subset. PR interscript-ruby #846.
- **Lesson**: py local pytest embedded failures on maps touched after the
  bundled-subset date are STALE ARTIFACT, not code — check the artifact
  date in tests/data/maps-ir/manifest.json before debugging the executor.

### G1 (capture/ref inside parallel) EXECUTED 2026-11-13 — ts PR #135, ruby+py PR #848

Audit G1: ts/py silently wrong (megaregexp join hands the GLOBAL group
list to the template resolver — `$1` resolves to the wrapper's whole
match), ruby accidental NoMethodError crash, rs correct. Fresh
interscript-ruby clone off origin/main (0343133) per the divergent-
local-tree rule; ts branch off origin/main (44695b2).

**ts (interscript-ts PR #135, branch wo18-g1-capture-parallel)** —
semantics: CORRECT OUTPUT (rs parity; offset math exact because the
pattern grammar is compile-item's). `src/stdlib.ts parallelMegaregexp`
counts each rule's numbered capture groups (new `countCaptureGroups`
mirrors compile-item's emission grammar: only `capture_group` emits a
bare `(...)`; all other groups are `(?:...)`/lookarounds; escaped
parens and parens inside char classes are literals) and hands the
replacement only the rule-owned slice of the global groups. Interface
unchanged. Red: `npx vitest run test/stdlib.test.ts
test/isc/capture-parallel.test.ts` → 9 failed, audit values byte-exact
(`ax→axX` want aX, `axb→axXB` want aXB, `k3a→kk3a` want 3ka). Green:
24 passed (24). Full `npm test`: only network-flaky cli/client-work/imf
failures — same families on a pristine origin/main worktree baseline
(16 vs 9 failed, flaky set varies, all network timeouts). `tsc
--noEmit` + eslint clean. PR CI green (Node 20/22, Conformance matrix,
Coverage). Audit line ref drifted: file is `src/stdlib.ts`, not
`src/runtime/stdlib.ts` (re-located by symbol).

**ruby (inside PR #848)** — semantics: NAMED REJECTION (fail-loud
convention; the audit's ruby reference). `Item::CaptureGroup#max_length`
→ inner length, `Item::CaptureRef#max_length` → 1 (rs/ts mirror) —
every Item class now defines max_length, so `deterministic_sort_by_max_length`
no longer NoMethodErrors and the tree path's deliberate
`SystemConversionError` "Can't use CaptureRef in parallel mode"
surfaces; capture-in-from with a ref-free `to` now runs the megaregexp
fallback and produces output (spec-pinned). The WO80 spec pinning the
accidental NoMethodError was rewritten to the named rejection. Red
(pre-fix rspec): 3 failures incl. `got #<NoMethodError: undefined
method 'max_length' ...>` at node/rule/sub.rb:39 ← stdlib.rb:175 (the
audit crash). Green: 3 passed; `SKIP_JS=1 SKIP_PYTHON=1 bundle exec
rake` → 411 examples, 0 failures, 11 pending (env-gated); standardrb
clean.

**py (inside PR #848)** — semantics: CORRECT OUTPUT (rs parity).
`stdlib.py parallel_megaregexp` compiles each rule's pattern on its own
(`regex.compile(r.pattern, REGEX_FLAGS).groups`) for the exact
numbered-group count and slices the global list to the rule-owned
window. The docstrings that codified the shifted numbering (stdlib +
executor _MegaMatch) are corrected. Red: 5 failed (`kk3a`/`axX`
reproduced at both stdlib and executor level). Green: 11 passed; FULL
py suite on the branch: failure set identical to a pristine
origin/main worktree baseline — exactly 1 pre-existing failure
(`tests/test_api.py::test_transliterate_known_vector`,
un-bul-Cyrl-Latn-1977, `Bjaga` vs `Byaga`; survives
INTERSCRIPT_MAPS_IR with the extracted sha256-verified maps-ir-3.2.0
artifact; CI never runs the py suite — rake.yml sets SKIP_PYTHON=1) —
NOT touched, out of G1 scope. Bonus: the branch tree resolves
parents[3] to the workspace, so the full rs-golden additivity replay
RAN (the /tmp baseline had to skip it): `pytest
tests/test_golden_capture.py` → **1 passed in 146.75s** — all golden
rows byte-identical through the fixed py engine.

ENV NOTE: this laptop carries a stale editable interscript-py install
(/private/tmp/wf1-hebraic/ruby/interscript-py) that wins import
resolution; every pytest run here used `PYTHONPATH=$PWD/src` from the
fresh clone.

Gates: cross-grammar parse-parity (maps scripts/parse-parity.mjs,
ts@branch + py@branch) → 412/435 structurally identical, divergence
kinds item-kind 678 / constraints 144 / item-value 4 — IDENTICAL to
ts@origin/main (no grammar edits). py-vs-py driver
(parse_parity_py.py --hand-rev 80bee0a^) → canonical 435/435, raw
435/435. Maps corpus scan: zero maps have capture/ref inside a
parallel block except `to`-position captures (bgnpcgn-zho-Hans-Latn-1979
x3 — literal replacement, offset-immune) → golden rows unaffected.

### WO18 owner-held rulings (NOT agent-executable; ask, never assume)

- **G6 (two rulings needed):**
  1. keyword-table alignment: recommend ruby's effective table as the
     reference (add the six fn-literal names to the portable grammars'
     keyword list — makes `downcase = any(...)` an alias everywhere).
  2. fn-literal-in-from semantics: recommend named error everywhere
     (ruby's outcome; rs's silent drop and ts/py's empty-from
     corruption both hide map bugs).
- **G10:** whether ts/py SHOULD gain reverse mode (port of
  interscript-rs src/reverse.rs; ruby pins the reference round-trips).
- Recorded from the audit (maps docs/parity README G6/G10); no code
  moves until the owner answers.

### GRAMMAR BUG FIXED (keyword `ruleset`) — rs-only, PR pending

Scope correction: the bug lives ONLY in the portable .parg dialect —
whose canonical is the RS repo itself (grammar.rs: rs vendored it from
interscript-ruby@34bd8829/WO13 and extended it in place with WF-1).
The ruby repo's grammar/isc.parg is a WF-0-stale unconsumed duplicate;
the ruby runtime uses parsanol + the PG dialect (lib/.../isc.parg,
b0f7) whose keyword list ALREADY has `ruleset` — the generated ts/py
parsers were verified correct on the repro (languages=('kur',),
ruleset parsed). Fix: `/ "ruleset"` joins the keyword alternation in
rs grammar/isc.parg + grammar.rs docstring; the exclusion comment's
rationale ("block head like relations") was wrong — ident-list guards
NEED every sibling block head keyworded; relations only nests inside
metadata_field, so ruleset was the one real offender. TDD: new wf1
test ruleset_after_languages_decl_parses (red at load → green);
rs-wf-override.isc restored to natural declaration order (workaround
comment dropped). Ledger entry amended: no ts/py regen needed, no
canonical-.parg-pipeline round required.

### G7-rs (duplicate ruleset → load error) — PR pending

py is the canon (fail-loud at parse); rs silently merged order-dependently
(first `find` in the raw table, second memo entry overwriting the first).
Fix: duplicate check in builder.rs before the Ctx build — `ruleset "a"
declared more than once in <stem>`. TDD: duplicate_ruleset_is_a_load_error
(red: loaded fine, green after). ruby/ts halves ride with the G1 agent's
repos (separate PRs by that campaign).

- **MERGED (2026-11-13 evening):** rs #18 (grammar keyword `ruleset`,
  4b1a1f9) + rs #19 (G7 duplicate-ruleset load error, defcaa9), on top
  of #17 (G2, 50e50da). rs main now: G2 ✓, grammar keyword ✓, G7-rs ✓.
  Remaining in rs scope: nothing audit-blocking; G7 ruby/ts halves ride
  with the G1 campaign's PRs. Next queued: G3/G4/G8 campaign after G1
  lands; parity README timing refresh (py parse now ~3.5x faster);
  owner-held rulings (G6 two rulings, G10 reverse) sit in the ledger.

### G1 MERGED (2026-11-13 night) — capture/ref inside parallel blocks

- interscript-ts #135 MERGED (rebase): `parallelMegaregexp` counts each
  rule's numbered capture groups (`countCaptureGroups`, mirroring
  compile-item's grammar) and hands the replacement only the rule-owned
  slice; the global wrapper list never reaches templates. Audit
  byte-exact regressions (axX -> aX etc.) 9 red -> 24/24; 9/9 CI.
- interscript-ruby #848 MERGED (rebase): py same slice via
  `regex.compile(pattern).groups` per rule (docstrings that codified the
  shifted numbering corrected); ruby `Item::CaptureGroup#max_length` +
  `CaptureRef` (1) let the deterministic sort terminate so the intended
  `SystemConversionError` surfaces (accidental NoMethodError gone), and
  ref-free capture-from rules now execute via the fallback. py tests
  5 red -> 11 green + rs-golden gate 1 passed (146.75s); ruby rspec 3
  red -> green, rake 411/0/11; 13/13 CI.
- Gates: parse-parity 412/435 (identical to origin/main baseline; no
  grammar edits), py-vs-py 435/435 both projections; corpus scan - zero
  maps with capture/ref in parallel from-position, golden rows
  unaffected. Independent spot-check: py G1 tests green on the branch
  tree pre-merge (my run).
- NEXT: G3/G4/G8 campaign (unresolved-alias named errors ts/py;
  missing-stage named error all four; ruby 4 fn literals).

### rs main post-merge evidence (2026-11-13, merged state defcaa9)

Full suite green on the merged main (G2 #17 + grammar keyword #18 +
G7 #19 together): wf1 24/24, semantics 14/14 (vendored embedded corpus),
cli_sweep 3/3, reverse 11/11, corpus_sweep 1/1 (161.06s), golden_capture
1/1 zero-delta (3017.62s). The earlier vendored_corpus FAILED line was
proven a tree-mixing artifact of mid-run branch switches (compiled
grammar from one branch, fixtures from another) - not a regression; the
merged state is green end to end.

### G3/G4/G8 EXECUTED 2026-11-13 (PRs open, CI green)

Branches off fresh origin/main: ts `wo18-g3g4g8-ts`, ruby
`wo18-g3g4g8-ruby` (fresh worktree interscript-ruby-wo18g38 — never
touched the wf1 trees).

**PRs:** interscript-ts **#136** (G3+G4 ts),
interscript/interscript-ruby **#849** (G4 ruby + G3 py + G8 ruby).
rs: no changes needed, as the brief stated.

**G3 — unresolved alias -> named error (ts + py).**
ts `src/runtime/compile-item.ts` (line 65 by symbol `resolved`): the
`return { re: "", literal: "" }` became `throw new MapLogicError(
"Alias <name> not found")` (ruby's message; ruby itself already raised
SystemConversionError — re-verified). py `interscript-py/src/
interscript/items.py` (~line 100): `return _compiled("", "")` became
`raise MapLogicError(f"Alias {item.name} not found")`. The parallel
paths inherit the raise (compileToLiteral/expandFromLiterals keep
returning null -> megaregexp fallback -> compileItem raises there).
Post-fix probes: `tst-g3-unknown-alias` -> ts/py
`MapLogicError Alias unknown_alias not found`; ruby unchanged
(`SystemConversionError`).

**G4 — missing stage -> named error (all four; ts/py/ruby changed).**
ts `src/runtime/interpreter.ts`: both `executeStage` and
`executeStageAsync` now raise `MapLogicError` with rs's message shape
`stage "mahn" not found in <systemCode>` (was silent `return input`);
run-target path already raised (executor.ts), untouched. py
`executor.py` `execute_stage`: same raise (was silent no-op; docstring
corrected). ruby `interpreter.rb`: `Interpreter#call` raises
`MapLogicError` when `@map.stages[stage]` is nil (needed a
`stage_name` temp — the assignment nils the symbol before the
message interpolates), and the `Run` arm raises at both `imported_stages`
lookpoints (dep-doc and local) instead of crashing with `NoMethodError
undefined method 'reverse_run' for nil`. Post-fix probes: missing main
-> named error ts/py/ruby; missing run-target -> named error ruby (was
NoMethodError). API-visible for ts/py consumers relying on the no-op —
called out in both PR bodies.

**G8 — ruby gains upcase/reverse/strip/swapcase fn literals.**
`stdlib/functions.rb` += the four `Functions` methods;
`stdlib.rb` `available_functions` += the four; `dsl/group.rb`
available_functions loop skips `:upcase` so the legacy DSL keeps
`sub "a", upcase` as the to-symbol (pinned by dsl_stage_spec +
interpreter's `to == :upcase` special-case — verified bare-DSL
behavior unchanged: `def downcase` was already define_method-shadowed,
left as-is). Audit claim "ts/py/rs implement all four" is FALSE beyond
upcase — verified empirically with probe maps: `reverse`/`strip`/
`swapcase` are to-position fn literals only (not stage directives in
any grammar; ts/py parse a bare directive as a noop comment, ruby/rs
reject at parse); as to-funcalls ts/py skip the rule in tree mode,
rs rejects at load (`function item "reverse" is not supported in this
position`), ruby raises the named Symbol MapLogicError. So the four
new Functions methods use plain String semantics (no ts reference
exists to mirror — the audit's NFKC concern for strip/swapcase is
vacuous); the executable G8 surface is the `upcase` directive +
Funcall dispatch, and probe `tst-upcase-exec` ("§abc") now runs ruby
-> `" ABC"` (was `NoMethodError undefined method 'upcase'`), matching
ts/py/rs.

**Red -> green (TDD, exact commands + counts):**
- ts: `npx vitest run test/isc/fail-loud.test.ts` — RED "2 failed |
  1 passed" (G3 threw nothing; G4 returned input); after fix GREEN
  "4 passed" (added async-path case). Full `npm test`: baseline on
  clean branch 375 passed/4 skipped -> after 378 passed/4 skipped.
  eslint + `tsc --noEmit` + prettier clean.
- py: `PYTHONPATH=$PWD/src python3 -m pytest tests/test_executor.py`
  — RED "DID NOT RAISE" x2 (`test_missing_stage_raises` — flipped
  from `test_missing_stage_is_noop` — + `test_unresolved_alias_raises`);
  after fix 24/24. Full suite: failure set = the same single
  pre-existing `test_api.py::test_transliterate_known_vector`
  (un-bul Bjaga/Byaga, present on clean origin/main; untouched).
- ruby: `bundle exec rspec spec/stdlib_functions_spec.rb
  spec/isc/fail_loud_spec.rb` — RED 9 failures (5 unit + 4 behavior,
  including the exact audit shapes) -> GREEN 25/25/1 pending (secryst
  fixture skip). Full rspec: failure list diff vs a pristine
  origin/main worktree = EMPTY (106 pre-existing env failures both
  sides — PyCall on this laptop resolves the stale
  /private/tmp/wf1-hebraic tree; +9 new examples all pass). CI on
  #849: StandardRB + full matrix green.

**Gates:** cross-grammar parse-parity harness run twice (my trees vs
pristine origin/main trees): outputs byte-identical (412/435, same
divergence counts) — no grammar files touched (git diff shows only
executor/runtime + tests). py-vs-py driver
`parse_parity_py.py --hand-rev 80bee0a~1`: canonical 435/435, raw
435/435. py rs-golden capture gate
(`GOLDEN_ROOT=~/src/interscript pytest tests/test_golden_capture.py`):
**1 passed in 191.65s** — all golden rows byte-identical through the
modified py engine (G3/G4 touch only error paths; zero delta on the
corpus).

CI (final): ts #136 9/9 green (Build+Test Node 20/22, Coverage, ISC
parser parity 289 maps, Conformance matrix, CodeQL, Analyze x3); ruby
#849 all green (StandardRB, Ruby 3.3/3.4 x ubuntu/macos/windows,
Conformance matrix, Analyze x3). Both PRs opened with --body-file (no
inline backticks), no attribution trailers (checked
`git log -1 --format=%B`).

### G3/G4/G8 MERGED (2026-11-13 night) — fail-loud alignment

- interscript-ts #136 MERGED (rebase): unresolved alias ->
  `MapLogicError "Alias unknown_alias not found"` (compile-item.ts; was
  empty-matcher `XaX` boundary insertion); missing stage -> rs's shape
  `stage "mahn" not found in <name>` (interpreter.ts; was silent no-op).
  New fail-loud tests 2 red -> 4 green; suite 375 -> 378; 9/9 CI.
  Spot-check: the 4 new tests green on the branch tree (my run); the 13
  local suite failures were all cli.test.ts in an unbuilt scratch
  worktree - environmental, CI builds.
- interscript-ruby #849 MERGED (rebase): G4 ruby named errors (main +
  run-target paths; was NoMethodError nil derefs), G3 py
  `MapLogicError`, G8 ruby gains upcase/reverse/strip/swapcase in
  `Stdlib::Functions` + `available_functions`. rspec 9 red -> 25 green;
  13/13 CI. Spot-check: py executor tests green on the branch tree.
- **AUDIT ERRATA found by the agent (probe-verified):** the audit's G8
  claim "the grammar accepts them as stage directives in all four
  runtimes" is TRUE only for `upcase` - ts/py SKIP reverse/strip/
  swapcase rules and rs REJECTS them at load; none parse them as
  directives. The new ruby functions therefore use plain String
  semantics (documented in #849). The parity README G8 section needs
  this correction; a fn-literal grammar round (owner-held, adjacent to
  the G6 keyword ruling) is the real fix.
- Gates re-verified by the agent: parse-parity byte-identical to clean
  main; py-vs-py 435/435 both projections; py rs-golden zero delta
  (191.65s).

### G5 dispatched + G11 in flight (2026-11-14)

- G5 (spec §3.2 use-in-blocks): agent campaign running — canonical PG
  .parg rule_line + use_directive, regen ts+py parsers, expansion
  flatten semantics in ruby/ts/py (rs untouched, canon). G9 queues
  AFTER G5 (py load-phase error class lives in isc.py, G5's py edit
  site; ruby parse-message trim may touch the same concerns).
- G11 (ruby bare rababa): MapLogicError "rababa requires config:"
  instead of ArgumentError (config: nil + explicit raise; ts/py raise
  named provisioning errors, rs rejects at load). TDD: rspec red
  (ArgumentError) -> green; full rake with SKIP_JS/SKIP_PYTHON running.
- **G11 MERGED**: interscript-ruby #850 (rebase) — bare `rababa` →
  `MapLogicError "rababa requires config:"`; 13/13 CI. G11 closed.

### G5 EXECUTED (2026-11-14) — agent stalled mid-verification, continued by hand

Agent leg: grammar + expansion implemented in both clones, ruby rake
428/0 green; stalled at the py-gates stage (600s watchdog). Hand
continuation verified the rest and landed it:
- ts PR #137 (branch wo18-g5-ts): grammar-source regen (rule_line +
  use_directive), converter/expand flatten semantics, +7 wf1 tests
  (378 -> 385 passed).
- ruby+py PR #852 (branch wo18-g5-ruby): canonical PG .parg rule_line
  + use_directive (sha b0f7a7ca... -> 52949cb3...), concerns grammar +
  document_builder/node_adapter (ruby), py grammar regen + isc.py
  containment-rejection removal -> flatten + per-rule override merge +
  named non-rule-target error. rake 428/0/11.
- Gates: py-vs-py parity 435/435 canonical + raw (hand rev 7a84260);
  cross-grammar harness 412/435 identical, same 3 known divergence
  kinds as the clean-main baseline (no new); all three sha pins agree
  (52949cb3...). rs untouched (canon).
- SIDE FIND while verifying: py tests/test_api.py
  test_transliterate_known_vector fails on clean origin/main - the
  hardcoded vector ("nos Byaga BYAGA") predates the un-bul 1977
  reissue (map pins ju/ja/Ja; runtime output "nos Bjaga BJAGA" matches
  the map). Fixed separately: PR #851 (one-line vector update, red on
  main -> green).

### G9 EXECUTED (2026-11-14) — PR #853

- py: new IscLoadError (MapFormatError sibling, position triad kept);
  _Expander raises it (use cycles, unknown rulesets/dependency
  aliases/resolvers, non-rule targets in a pass); parse scanner keeps
  IscParseError. Load pins moved (9 total: cycles x2, unknown ruleset,
  no-resolver, unresolvable dep, unknown dep alias, missing rs in dep,
  non-rule join x2). Suite exit 0.
- ruby: ParseError trims parsanol's expected-set to 6 alternatives +
  "(+N more)" (was hundreds of chars). Trim spec red -> green;
  rake 430/0/11; standardrb clean. Debug side-quest: the failing spec
  regex had lost its \\+ escape (file bytes verified with od/hexdump —
  lesson: byte-verify heredoc/python-written regex literals).

### G9 MERGED + repo-hygiene finding (2026-11-14)

- interscript-ruby #853 MERGED (rebase). interscript-ts #137 MERGED
  (rebase) after two CI flakes: onnxruntime-node postinstall download
  failure (re-run cleared it) + prettier/eslint nits on the regenerated
  files (fixed).
- **CodeQL alert (owner note):** #853 flagged
  `actions/missing-workflow-permissions` (high) — CI-config hygiene,
  NOT a code vuln; the G9 diff touches no workflow files and three
  open alerts of the same rule already sit on main (#49/51/53).
  Owner-held hardening: add explicit least-privilege `permissions:`
  blocks to the interscript-ruby workflows.

### G7 ruby/ts halves EXECUTED (2026-11-14) — PRs pending

- ts #138: expandDocument rejects duplicate ruleset names (IscLoadError
  "declared more than once in <system>"); every doc passes through it
  at load, deps included. wf1 test red (executed the second body) ->
  green; isc suite 135/135.
- ruby #854: the document builder raises MapLogicError "ruleset <name>
  declared more than once in <filename>"; wf1 semantics spec red ->
  green; rake 431/0/11; standardrb clean.
- With these, G7 is closed across all four runtimes (rs #19, py parse-
  time rejection, ts #138, ruby #854).
- **G7 CLOSED (2026-11-14):** ruby #854 + ts #138 MERGED (13/13, 9/9
  CI). All four runtimes now reject duplicate ruleset declarations.
  EXECUTABLE AUDIT LIST COMPLETE: G1-G5, G7, G8, G9, G11 all landed;
  remaining = owner-held (G6 two rulings, G10 reverse, workflow-
  permissions hygiene) + release round.

### WO18 RELEASE ROUND (2026-11-14) — all four runtimes live

- rs: PR #20 (Cargo.toml + lock + publish-workflow verify line →
  0.2.2) merged; crates publish dispatched; registry VERIFIED
  (default_version 0.2.2). Note: crates.io API returns empty without a
  User-Agent header — set one in release checks.
- npm: dispatched release.yml with version=5.13.0 straight off main
  (dispatch-input versioning; main package.json stays 5.10.0 by
  design); registry VERIFIED 5.13.0.
- ruby: PR #855 (version.rb → 3.6.0) merged; v3.6.0 tagged at the
  verified merged commit (407396a, version file checked BEFORE the
  tag); release-gem run success; rubygems VERIFIED (3.6.0 listed).
- maps: PR #278 (3.2.1, docs-only patch) merged; v3.2.1 tagged at the
  verified commit; release + map-artifact workflows both success; gem
  VERIFIED + GH Release v3.2.1 carries IR/isc tarballs + sha256
  sidecars.
- site: PR interscript.github.io#236 (dep ^5.13.0; catalogue
  regenerated 428/428 byte-identical — no corpus changes) — CI
  watcher armed.
- py: PyPI remains OWNER-GATED (publisher registration + first version
  not mine to do).
- site #236 MERGED (4/4). **WO18 COMPLETE (2026-11-14):** every
  executable audit gap landed (G1-G5, G7, G8, G9, G11) + the py 3.5x
  acceleration + audit errata + stale-vector fix; release round live on
  all four registries (rs 0.2.2, npm 5.13.0, ruby 3.6.0, maps 3.2.1 +
  artifacts); site dep ^5.13.0. Remaining = owner-held only: G6 (two
  rulings), G10 (reverse in ts/py), workflow-permissions hardening,
  PyPI publisher + first py version, SPEC.md fp32-IO line, ISO/B3
  sources.

### Owner-flagged items executed on instruction (2026-11-14)

- **SPEC fp32-IO line: models #440 MERGED** (12/12). SPEC §3 now
  mandates fp32 graph I/O normatively (weights may pack; edges MUST be
  fp32; runtimes MUST reject fp16-IO by name) — codifies the ts #134
  guard. This closes the ts #111 owner follow-up.
- **Workflow permissions: ruby #856 MERGED** (13/13). assets.yml gets
  contents: write (the only write grant), lockstep-check.yml + rake.yml
  contents: read; release.yml/release-py.yml already least-privilege.
  The actions/missing-workflow-permissions class clears on main's next
  CodeQL analysis run.

## WO19 (2026-11-14): the G6 rulings + carry-overs — recommendations EXECUTED

Two campaigns dispatched in parallel (fresh clones off origin/main):

- **wo19-g6-grammar** — keyword-table alignment (six fn names join both
  keyword lists; ruby's table adopted), fn-literal-in-from → named
  error everywhere (incl. rs's silent nil-drop removal), all six fn
  names promoted to portable DIRECTIVES (ruby String semantics as
  reference; rs/ts/py implement reverse/strip/swapcase), \UXXXX escape
  fix in generated ts/py string assembly (LIVE BUG verified today:
  gki-bel `sub "\U040E" "Ŭ"` parses from="U040E" literal — row never
  fires; no gate covered it), embedded \U rows added to the six bel/
  rus maps + golden regen in the same PR chain, when-position aligned
  on rs, and the 4 rs grammar extensions documented ADOPTED in the
  spec (maps docs/isc-wf-1.md).
- **wo19-g10-reverse** — reverse mode ported to ts + py, mirroring
  rs src/reverse.rs choice-for-choice (incl. the documented ruby-crash
  deviations); ruby/rs untouched.

Carry-over status verified pre-dispatch: EOF-spin CLOSED by the
generated parsers (ts errors 9ms, py immediate on truncated source);
\U mangling LIVE (fixed in the G6 campaign).

### G10 CONTINUED 2026-11-14

The G10 agent's uncommitted work (py reverse complete + tests green,
ts untested) picked up and carried through the final gates. No
implementation rewrites — gates, one red→green fix per repo, commit,
push, PR.

**rs choice → implementation deviation table** (identical in both
runtimes; all documented in the reverse module docstrings):

| rs/ruby choice | py/ts implementation |
| --- | --- |
| node-level reverse over the parsed document | compiled-IR-level `reverse_map`/`reverseMap` over CompiledMap |
| ruby `reverse_run: true` skip flag for empty reversed-from rules | rule DROPPED (compiled IR carries no reverse_run; ruby's own JSON-IR compilers omit them too) |
| rs recursion into embedded dependency documents | runtime entry point (`Runtime.reverse` / `InterscriptRuntime#reverse`): dependency closure reversed, served under forward names via a resolver |
| rs `assign_group_ids` minting capture ids | regex engine numbers groups in regex order at compile time (same numbering); refs keep numbers |
| rs `Error::Unsupported` | named MapLogicError at reverse time, same information (repeat under to-upcase/downcase; boundary hoist consuming the whole from group; funcall outside the reverse_function map; unhandled item kind) |
| `priority` (absent from rs model) | negates on reverse per ruby `Sub#reverse` |
| ruby `DSL.parse` reverse-name load fallback | added to both runtimes (`load_map`/`loadMap`+`loadMapAsync`), reversed sibling cached under the requested code |
| `Stdlib.reverse_function` needs `unseparate` | added to both stdlibs (registry + executor tables); `title_case` corrected to ruby parity (first char + char after each separator upcased, no lowering) |

**Red→green evidence** (command + output):

- ts: `npx vitest run` pre-build → 13 failures, ALL
  `Cannot find module .../dist/cli.js` (CLI tests spawn the built
  bundle; environment gap, not the reverse work). `npm run build`
  (tsc) clean → `npx vitest run` → `Test Files 38 passed | 2 skipped
  (40)` / `Tests 404 passed | 4 skipped (408)`. `npx eslint src test`
  exit 0; `npx prettier --check` "All matched files use Prettier code
  style!".
- py: full suite `GOLDEN_ROOT=... PYTHONPATH=src python3 -m pytest -q`
  → 1 failure `test_stdlib.py::TestFunctions::test_registry_has_all_builtins`
  (fixed set didn't know the new `unseparate` builtin) → registry
  expectation updated + `test_unseparate` added → re-run green
  (450 collected, 0 failed; unchanged env skips: 2 model-zip, 6
  embedded-row); `tests/test_reverse.py` → `18 passed in 0.12s`.
- py-vs-py driver `python3 scripts/parse_parity_py.py --hand-rev
  7a84260` → `parity: canonical 435/435; raw 435/435 (hand rev
  7a84260)` — reverse adds no parse behavior.

**PRs**: interscript/ts#139 (branch wo19-g10-ts, commit 4594897),
interscript/ruby#857 (branch wo19-g10-ruby, commit 93403dd).
package-lock.json churn in the ts tree (npm-version libc metadata,
not part of the work) left unstaged.
- **G10 MERGED (2026-11-14):** ts #139 + ruby #857 (rebase; 9/9 + 13/13
  CI). Reverse mode now exists in all four runtimes (rs reference,
  ruby pin, ts/py ported compiled-IR style). Spot-verified: reverse
  suites 18/18 green on both branch trees pre-merge (my runs); py-vs-py
  driver 435/435 unchanged.

### G6 CONTINUED 2026-11-14

The G6 agent stalled mid-item-5 (py PEG crash on block rules carrying a
`when` guard). Its uncommitted work sat in four existing clones; picked
up, assessed, finished, gated, PRs opened. No re-cloning.

**Recovered state assessment** (diff vs origin/main + probes):
- ruby clone (wo19-g6-ruby): PG .parg keyword + case_directive edited;
  py subtree regenerated (sha pin 1695964…); py isc_parser.py
  hand-edited (block_rule extension dropped = item 5 py-side); peg.py
  span-rollback fix INCOMPLETE → `test_when_suffix_after_block_form`
  failed. The crash reproduced on HEAD peg.py + new grammar:
  `ValueError grammar/action mismatch: 2 unconsumed from/to spans` on
  `sub { from "x" to "y" when kur }`. The committed span-rollback
  (c_pred/c_seq_final_span/c_rep_final_span + c_alt_span wiring)
  fixes it — inside-form probe parses with when=('kur',).
- ts clone: \U decode + regenerated grammar-source only.
- rs clone: clean at 0.2.2 — items 1-3 not done (keyword rule lacked
  the trio; builder rejected the trio at load: "function item
  \"reverse\" is not supported in this position"; build_par dropped
  fn-from rules silently — probed `parallel { sub downcase "X" }` →
  `qaq` with the fn rule vanished).
- maps clone: clean at 3.2.1 — nothing done.

**Item outcomes:**
1. Keyword table: PG .parg + rs parg keyword rules carry all six fn
   names; alias NAMED downcase still declares (probe: rs alias-decl map
   → `KaK`). ruby's concern table untouched (the ruling names the two
   portable pargs; ruby IS the reference).
2. fn-in-from named error: rs build_par raises MapLogicError
   "function item in from position" (surfaces through the tree
   fallback as the matcher's "function item in match position");
   ts converter raises MapLogicError at compile; py raises in
   compile_item. any_character KEEPS its alias path everywhere — the
   actions layers lower it as a function-typed atom, and kp-kor's
   golden rows exercise it in constraint positions (caught by the ts
   golden gate on the first run; fixed before commit).
3. The trio executes everywhere: rs FuncallName/SubTo arms + builder
   case match (plain String semantics: String#reverse, String#strip =
   ASCII whitespace + NUL set — ruby-pinned via `"İx".strip`/NUL probe,
   String#swapcase full Unicode — "ß"→"SS", "İ"→"i̇" ruby-pinned);
   ts stdlib + BUILTIN_FUNCTIONS; py stdlib BUILTIN_FUNCTIONS
   (python strip deliberately NOT used). Reverse runs over the trio
   raise Unsupported (ruby's reverse_function map omits them).
   ruby Stdlib::Functions already had them (G8) — semantics reference.
4. \U escapes: ts actions.ts + py actions.py decode both spellings
   (probes: ts parse of `sub "\U040E" "Ŭ"` → from "Ў"; py likewise).
   Maps rows added — see the maps PR for the true-escape vs
   doubled-backslash split (3 + 3; the doubled rows are pinned as
   dormancy because rs-vs-ruby DECODE of that spelling diverges —
   rs literal `\U040E`, ruby effectively "U040E" — probed directly;
   no test row can pass both). Golden regen NOT needed: rows-only
   change, recapture byte-identical on all 12,337 pre-existing rows
   (only delta = pre-existing alalc-vai additions from corpus growth).
5. when-position: probe `parallel { sub "k" "K" when kur / sub "k" "q" }`
   → rs KaK/qaq, ruby KaK/qaq (IDENTICAL — no ruby fix), ts KaK,
   py KaK. Parse placement: rs + ruby + PG all bind inside the rule
   braces and reject the outside form. Alignment = retire the
   outside-form extension in ts (isc-parser.ts GRAMMAR_EXTENSIONS 3→2)
   + py (the agent's isc_parser.py edit kept) + tests flipped to pin
   the canonical inside form and reject the outside form.
6. Spec: docs/isc-wf-1.md §9 enumerates the four canonical-adopted rs
   grammar extensions (ruleset_decl, use_directive, languages_decl,
   when guard) with exact semantics; parity README B.2 got a G6 errata
   (fn-literal keyword rows resolved everywhere; the ruleset-omission
   note was already stale — rs joined ruleset in the G7 round).

**Gates** (command → result):
- rs: `cargo test --release` → 72 passed, 0 failed (incl. golden
  capture zero-delta 12,337/12,337; first run caught the
  reverse-message case change, fixed with FuncallName::as_name).
- ts: `npx vitest run --no-file-parallelism` → 394 passed, 0 failed,
  4 skipped (the golden replay caught the any_character regression
  mid-round; parallel unisolated runs show flaky 5s-timeout failures
  in imf/plane/cli/client-work — pass sequentially, unrelated).
- py: `GOLDEN_ROOT=… pytest` → 0 failures, 8 env skips; py-vs-py
  driver `--hand-rev 7a84260` → canonical 432/435, raw 432/435 — the
  3 holdouts are EXACTLY the capital-\U maps (hand parser carried the
  literal digits = the bug this round fixes); docs updated 434/434 →
  432/435 with the explanation.
- ruby: `SKIP_JS=1 SKIP_PYTHON=1 bundle exec rake spec` → 431 examples,
  0 failures, 11 pending.
- ruby golden gate: `tools/isc_wf1_golden_gate.rb --golden …/isc-wf0.jsonl
  --maps-root maps-wo19g6` → 12,337/12,337 exit 0.
- cross-grammar harness `maps/scripts/parse-parity.mjs` (ts + py
  branches): 412/435 structurally identical, 3 known divergence kinds
  (item-kind 678, constraints 144, item-value 4) — zero delta vs the
  documented baseline; divergent-file set unchanged (odni-*, kor
  methods, alalc-div/ell/hin, …).
- rs embedded tests over the six maps: `iscrs test <six>` → 172
  passed, 0 failed.

**PRs**: interscript/interscript-rs#21 (wo19-g6-rs @ 743d683),
interscript/interscript-ts#140 (wo19-g6-ts @ cd66421),
interscript/interscript-ruby#858 (wo19-g6-ruby @ ddfd86a + 4bd1f91),
interscript/maps#279 (wo19-u-escape-rows @ 63c5d6e).

**Deviations**: golden regen not needed (rows-only; evidence above);
3-of-6 maps pinned as dormancy rows (doubled-backslash divergence,
evidence above); py bundled IR subset (268 maps) not refreshed — gki-bel
isn't in it, the py CI gate uses the full artifact, and the subset
refresh follows its own #846 flow; ruby's concern grammar keeps only
downcase/upcase/title_case as stage directives (the ruling scoped the
directive promotion to the two portable pargs — a bare `reverse`
directive line is artifact-parse/ts/py/rs-only until the owner aligns
the concern layer).
- **G6 MERGED (2026-11-14):** rs #21 + ts #140 + ruby #858 + maps #279
  (all rebase, CI green). All six items landed: keyword table adopted
  (rs parg + PG parg, sha 52949cb3→16959643), fn-in-from named errors
  everywhere (rs nil-drop removed), six portable directives (ruby
  String semantics), \U escape fix in generated ts/py (spot-verified
  with my gki-bel probe: from value is now Ў; the from_source raw echo
  is by-design WO17), when-position pinned on rs (probe showed
  ruby already identical — no fix needed), spec §9 + B.2 errata
  documented. py-vs-py 432/435: the 3 holdouts are the \U maps where
  the HAND parser was the buggy side — expected. Golden recapture
  byte-identical (rows only). 3-of-6 maps pinned as dormancy rows
  (double-backslash spelling decodes divergently rs-vs-ruby; probed).

### WO19 RELEASE ROUND (2026-11-14) — all four registries live, site PR pending

- rs: PR #22 (0.3.0) merged; crates publish dispatched; registry
  VERIFIED (default_version 0.3.0).
- npm: release.yml dispatched version=5.14.0; run success; registry
  VERIFIED 5.14.0.
- ruby: PR #859 (3.7.0) merged; v3.7.0 tagged at the version-verified
  commit; release-gem success; rubygems VERIFIED.
- maps: PR #280 (3.2.2, \U test rows) merged; v3.2.2 tagged at the
  verified commit; gem + map-artifact workflows success; gem VERIFIED
  + GH Release v3.2.2 carries IR/isc tarballs + sha256 sidecars.
- site: PR #237 (dep ^5.14.0, catalogue 428/428 byte-identical) — CI
  watcher armed; merge pending.
- py: PyPI remains OWNER-GATED.
- site #237 MERGED (4/4). **WO19 COMPLETE (2026-11-14):** G6 rulings
  executed (keyword table, fn-in-from named errors, six portable
  directives, \U decode fix + corpus rows), G10 reverse shipped to
  ts/py, carry-overs resolved (EOF-spin closed, when-position pinned
  on rs, 4 extensions adopted in spec §9); release round live
  (rs 0.3.0, npm 5.14.0, ruby 3.7.0, maps 3.2.2 + artifacts); site
  dep ^5.14.0. Owner-held remainder: PyPI publisher registration ONLY.

### DEPTH EXECUTED 2026-11-14

WO17 future-work line ("hye 134/12, zgh 43/14, chr 85/18") closed —
the last executable item in the program. Full-table transcription of
the three thin ALA-LC maps from the local PDFs into row-source
artifacts + generated per-row tests, vai pattern. maps PR #281
(branch wo19-depth-hye-zgh-chr, commit d92d19a off origin/main
68b3a4d).

- hye 2022: 128 rows transcribed/generated (12 → 140 tests; letter
  table pp. 1-2 line-by-line upper+lower, Note 3 combos p. 2,
  numerals p. 7 column streams). Skipped: Ե/ե Y/y + Յ/յ Ḥ/ḥ
  alternates (Notes 2/4 position-dependent), 6 composite numerals
  (multi-letter values), 3 ․․․ placeholders; punctuation section is
  prose («» ։ encoded rules not row-transcribed, ՞ ՜ sentence-end
  repositioning un-encodable, ՛ empty output rejected by generator
  contract); diacritics p. 4 repeats letter rows; Ev row's printed
  lower cell is և (եվ unprinted, map-encoding extra); Զ/զ Ս/ս printed
  "(see Note 3)" markers transcribed as plain values.
- zgh 2012: 43 rows (14 → 57), 0 skipped. Text layer drops the
  U+0331 macron-below marks and the ⵕ ⵟ ⴺ value cells — transcribed
  from the printed image; NFC-normalized; ⴺ mark order per the map's
  documented U+0323+U+0331.
- chr 2012: 85 rows (18 → 103), 0 skipped; codepoints verified
  against the PDF text layer.
- Findings: ZERO — all 256 rows agree with the existing map rules
  (0 mismatches; no rule edits, per the corpus rule).
- Gates: rs test-all 11,671/0 (branch corpus); ts parse 3/3 changed
  maps; rs golden recapture byte-identical on all 12,337 stored rows,
  +502 = these 256 + pre-existing uncaptured (vai 240 WO17 demo, six
  3.2.2 \U rows). Golden jsonl untouched (lives in rs; same state as
  after vai/G6-item-4; refresh remains a release-round activity).


### WO19-FINAL: conformance depth + golden refresh — COMPLETE (2026-11-14)

- **Depth MERGED**: maps #281 — 256 exhaustive per-row tests transcribed
  from the local ALA-LC Armenian/Tamazight/Cherokee PDFs (hye 12→140,
  zgh 14→57, chr 18→103); zero findings (all rows agree with existing
  rules); provenance JSONs in scripts/row-sources/; maps-CI 12/12.
- **Golden refresh MERGED**: rs #23 — +456 unique rows / +502 lines
  (12,337 → 12,839), purely additive (zero lost, zero changed):
  vai demo 230 + \U rows 6 + depth 256 + their recapture deltas. All
  four runtimes' golden gates now replay every embedded row.
- **maps 3.2.3 RELEASED**: PR #282 merged; v3.2.3 tagged at the
  version-verified commit; release + map-artifact success; rubygems
  VERIFIED; GH Release v3.2.3 carries IR/isc tarballs + sha256
  sidecars.

**PROGRAM STATE: every executable item is landed, merged, released,
and registry-verified.** The only open items are owner account/
decision gates: PyPI pending-publisher registration (then a version
bump + dispatch ships py), Hebrew data, urd-g2p license, B3 ship,
ISO 259/7098/15919 + BSI/PD-6505 source acquisitions, corpus
duplicates ruling.

## parsanol 1.5 upgrade (2026-11-15) — COMPLETE, shipped

- rs: main had already lifted the dependency to 1.5.0 (e4c9826) but 1.5
  REMOVED edition v1, leaving main's grammar unparseable - rs #25
  MERGED the edition-v2 migration (zero parse drift: full suite, golden
  12,839 rows zero-delta, corpus sweep). rs 0.3.1 RELEASED and
  registry-verified (crates default_version 0.3.1).
- ruby: floor raised >= 1.3.61 -> >= 1.5 (#860 MERGED); ruby 3.7.1
  RELEASED, tagged at the version-verified commit, rubygems VERIFIED
  (3.7.1 listed). Suite 431/0 against 1.5.
- Locks: rs Cargo.lock resolves crates.io 1.5.0 (the local path
  checkout satisfies the dual-spec once its 1.5 branch lands; that
  checkout - feat/glue-declaration with an uncommitted mod.rs - was
  left untouched). ruby Gemfile.lock carries 1.5.0.0.
- Finding recorded: the shipped-artifact fast path stays pending on
  parsanol#5 - parsanol 1.5's Frontend.parse requires a PRE-EXISTING
  PG_ARTIFACT for self-host validation (bootstrap is parsanol-side).
  parsanol 1.5's PARG toolchain (Compiler/Export/Diff/Suite/CLI) is
  otherwise a complete surface worth revisiting when the bootstrap
  story exists.
- ts/py: no parsanol involvement (generated parsers) - unaffected.

## parsanol 1.5.1 upgrade (2026-11-15) — COMPLETE, shipped

- ruby: floor raised >= 1.5 -> >= 1.5.1 (#862 MERGED); ruby 3.7.2
  RELEASED, rubygems VERIFIED (3.7.2 listed). Suite 431/0 against
  1.5.1; Gemfile.lock (untracked in this repo) carries 1.5.1.0.
- rs: dependency 1.5.0 -> 1.5.1 with the crate at 0.3.2 (#27 MERGED);
  crates VERIFIED (default_version 0.3.2). Zero parse drift: full
  suite, golden 12,839 zero-delta, corpus sweep against 1.5.1.
- The user's direct floor commit (40b0400) landed on ruby main without
  a PR — noted, not an issue.
- **INCIDENT + LESSON (tag discipline):** a chained watcher tagged
  v3.7.2 at a main whose version.rb still read 3.7.1 — the
  content-check only tested COMMAND SUCCESS, not content. The
  premature release run failed harmlessly (rubygems rejected the
  duplicate 3.7.1; registry safe); tag deleted and re-pushed after the
  real merge. HARDENED pattern now in force: the tag/publish step
  greps the actual FILE CONTENT on merged main (e.g. `3.7.2` /
  `version = "0.3.2"`) and aborts otherwise — which it promptly did
  once (race vs merge propagation) before dispatching on the verified
  state.

## FINAL STATE (2026-11-15) — nothing executable remains

Registry sweep (all VERIFIED live): npm 5.14.0, rubygems interscript
3.7.2, rubygems interscript-maps 3.2.3, crates interscript 0.3.2,
parsanol 1.5.1. Site dep ^5.14.0, catalogue 428/428. Golden 12,839
rows across all four runtimes' gates.

py release readiness: pyproject declares 0.1.0 ON MAIN (no bump PR
needed); release-py.yml is fully wired (sdist+wheel build, trusted
publishing, id-token). The moment the owner registers the pending
publisher on pypi.org (owner interscript, repo interscript-ruby,
workflow release-py.yml), the first py release is exactly one
command: `gh workflow run release-py.yml --ref main`.

Owner-held (account/decision actions, recorded not worked around):
PyPI registration; Hebrew data; urd-g2p license; B3 ship; ISO
259/7098/15919 + BSI/PD-6505 source acquisitions; corpus duplicates
ruling.

## WO20 (2026-11-16/17): the seven-issue campaign — CONVERGENCE STATE

Issues: rs#28 (accel), maps#283 (depth), maps#284 (fuzz), maps#285
(divergences), maps#286 (reverse gate), site#238 (benchmarks+API),
ml-models#441 (ML). All campaigns executed; convergence below.

- **#283 depth: DONE** — maps #287/#288/#289 merged (22 maps, +906
  rows, 48 source-anchored findings recorded for follow-up); golden
  rs#30 merged (+871 keys, 13,745 rows); maps 3.2.4 RELEASED and
  registry-verified.
- **#285 divergences: DONE** — maps #291 merged; harness 412/435 ->
  435/435 ZERO divergence kinds (canonical-projection fix, no runtime
  changes; rules documented in parity README §D).
- **#284 fuzz: DONE + fixes** — smoke harness merged (#296): 199-case
  seeded corpus + fuzz-smoke.yml; 325 findings -> 7 root causes ->
  issues (py#43 hang, py#44 ValueError x107, ruby#864 NameError,
  maps#292-295 divergences, rs SIGABRT in #294). FIXES MERGED:
  interscript-py#45 (EOF invariant + 2,414-prefix sweep; escape
  errors named with line:col), interscript-ruby#866 (unpaired
  ref -> named MapLogicError; geminate idiom preserved). Remaining:
  maps#292-295 divergences (shrink-to-zero follow-up) + rs SIGABRT.
- **#286 reverse gate: DONE** — rs#32/ruby#865/ts#141/maps#297 ALL
  MERGED; reverse golden 10,024 rows replayed byte-identical in all
  four runtimes; 125 reverse-divergent maps excluded via the checked-in
  manifest (shrink-to-zero follow-up); maps-CI reverse steps green
  after a stale-checkout race re-run (the wiring was correct).
- **#238 benchmarks+API: DONE** — site #239 MERGED (benchmarks page:
  rs 79->26.4s, py 81->4.7s, ts 15.3s, ruby 167.4s; replay 12,839
  byte-exact x3; reproduce commands checked in); api#30 MERGED (CI
  fixed after being red since WO15: engine ^5.14.0 + alias removal;
  wrangler.jsonc + generated types + package guards; onnxruntime-node
  externaled for the dry-run bundle; NO deploy — owner-held commands
  recorded).
- **#28 accel: 90% DONE, one owner gate** — profiled root cause (packrat
  memo 3.7% hit rate, net-negative); parsanol#551 FULLY GREEN (30/30
  CI, no version bump); rs#29 MERGED then REVERTED (#31) because its
  APIs aren't in released parsanol — re-land (rs 0.3.3, 2.77x:
  26.73s -> 9.66s) pending the OWNER's parsanol merge+release.
- **#441 ML: in flight** — training campaigns running.

Owner-flagged findings from the campaigns (recorded, not fixed): py
misses 3 new Ў golden rows (bundled-artifact refresh needed at next py
round); ruby 4.0.7 bare-parse toolchain sensitivity (CI-covered 3.4.8:
428/428); parsanol clippy `atoms_base_class` dead_code on main
(owner's in-flight FFI file); py bundled subset lacks gki-bel (full
artifact via env in CI).

### #441 ML: COMPLETE (2026-11-17) — both campaigns landed

- **A (r7 -> tiny students):** scan ARMED (R2 1.0000 vs control
  0.2539); bridge arm 4.0545 vs teacher 2.2093 = GATE-FAIL vs
  teacher+0.5pp, honestly recorded — AND the first
  separated-improvement student-side lever on record: -0.4385pp vs G2a
  (CI95 [-0.65,-0.28], p=0) at half G2a's epochs, single-seed caveat.
  PRs interscript-models#442 + interscript-train#143 MERGED (0 fails).
- **B (static-int8 sweep):** urd-vocalized-1.0 PASS (0.09pp CER-delta,
  0 confident flips, x0.36 size, x1.91 CPU) + heb-vocalized-1.1 PASS
  (0.29pp, 0.12%, x0.37, x1.59); tha-base / heb-1.0 / heb-small FAIL
  (keep fp32); tha-phonemic N/A (plain decoder). KEY FINDING:
  confident-flip gating is mandatory — CER alone would have shipped
  two bad artifacts. Nothing published, no versions picked (owner
  calls). Reports on isx-training:/wo20-quant/ + /wo20-tiny-*.

## Urdu program (WO20-U, 2026-11-17): licensed CLE data landed, program running

- **pk-cle-urdu** (PRIVATE): CLE12T003 (993,717 words, ~1M accurate,
  1.036% diacritized = unvocalized) + CLE12L001 WordNet (5,131 synsets,
  UTF-16LE+BOM) + executed agreement + compliance layer
  (COMPLIANCE/AUTHORIZED-PERSONNEL/NOTICE/CERTIFICATE/16E-TESTING docs)
  + inventory + sha256 sidecar. Agreement check: NO POS promise
  anywhere (README-only claim); delivery conforms; POS enquiry email
  drafted (20261117-reply-email.txt) for the owner to send.
- **urdu-dev** (PRIVATE): all dev in the separate private repo per the
  access contract. MERGED: #9 data plane + private gated HF channel
  (Interscript/cle-urdu-normalized, verified 401 anon), #10 DAPT
  pipeline, #11 URD-SPELLDICT v1 (compiled affix-compressed, 33,373
  types + 64 rules, owner-gated release), #12 the Clause 16(e) harness
  (4 probes incl. diacritic-tolerant verbatim matching; MIA
  AUC+TPR@FPR; extraction; WordNet leakage), #14 translit benchmark
  (alalc-urd 97.63% coverage / din-urd 92.51%; din-urd MISSING gol he
  U+06C1 = 69% of residue — corpus follow-up finding; cross-standard
  agreement ~37% exact = genuine convention divergence).
- **TRAINING LIVE**: full DAPT run detached on HF (job
  6afc39444643bac7ac626f32, run-092-urd-dapt-cle, 4000 steps, ckpt
  every 1000) after small-scale end-to-end validation caught a real
  DataLoader bug + proved cross-job resume. Base tier run-066 (raw
  urd-diac-1.0 checkpoint stranded on a Modal volume — noted).
- Release gates standing: 16(e) PASS + Schedule D attribution
  (NOTICE-TEMPLATE.md) + compliance certificate + owner version
  approval. No corpus bytes in any public surface (leak sweep clean).

### E3 corpus-fixes round: COMPLETE (2026-11-18) — all three PRs merged

- rs #33 MERGED: #294 SIGABRT -> named `run cycle:` MapLogicError
  (keys = resolved targets, 11 false-positive corpus maps caught by
  the golden gate, diamond non-cycles pinned) + golden refresh
  (+43/3 forward, +29/-3 reverse).
- maps #298 MERGED: aze-Cyrl 8 pairs + Й re-voicing; ben-2017
  STRUCTURAL root cause (letter table sat AFTER the base run — table
  matched nothing; printed values now pre-empt); mkd dze keys;
  che plain-ц/цӏ/пӏ; sat ᱱ→n; DIN 4 cedillas + 2 empty-target rules
  repaired; din-urd gol he U+06C1→h (the translit-bench finding).
- ruby #867 MERGED: #292 alias=maybe miscompile fixed (suffix bound
  to the body's last atom; wrap condition inverted); #293/#295
  re-verified already-closed on main + pinned.
- Gates: corpus test-all 13,745/0; ruby rake 440/0; parse-parity
  neutral. macos CI legs flaked (both rubies hung at 15m; rerun
  PASSED — runner transient, logs purged pre-capture; noted).
- Residual follow-ups: legacy cross-compilers carry the #292 latent
  condition (flagged, untouched — owner scope); ruleset-in-metadata
  residual is grammar-canonical py (owner ruling noted).

### Authorship rewrite (2026-11-18) — interscript-models history scrubbed

583 commits authored ronald.tse@gmail.com (a stale repo-local
user.email override in the local checkout, dating to August) rewritten
to ronald.tse@ribose.com via git filter-repo, executed on the owner's
explicit order with force-push authorization. 287 branches + 45 tags
force-pushed (main required the branch protection + tag ruleset to be
temporarily lifted — captured configs restored exactly: cla/ribose
check + protect-release-tags ruleset active). Org-wide commit-search
count: 0 remaining. ALL existing clones of interscript-models must
re-clone (old shas are orphaned). The mailmap (#445) remains as the
display aid + historical record.

### M1/M2 Arabic: CONFIRMED (2026-11-18) — 3 of 3 seeds

Pre-registered judgment met by all three seeds: separated improvement
vs G2a of -0.38/-0.41/-0.44pp (CI95 entirely below zero, p=0 each) at
half G2a's epochs — the first REPRODUCED separated-positive
student-side lever on record. Strict teacher+0.5pp gate stays FAILED
(honest). M2: urd-vocalized-1.0-int8static + heb-vocalized-1.1-int8static
staged as RCs on isx-training:/wo20u-rc/ (0-0.29pp deltas, 0-0.12%
confident flips, x0.36-0.37 size, x1.6-1.9 CPU) — publication owner
gated. PRs interscript-models#444 (finalization after the rewrite
re-verify) + interscript-train#144.

### rs 0.3.3 landed upstream; publish re-dispatched (2026-11-18)

parsanol released 1.5.5/1.5.6 carrying the #551 accel APIs. rs main
now has: #29 accel re-land (26.7s→9.7s corpus parse), #32 WO20
reverse-mode golden gate (capture --reverse + replay), #33 recursive
run → named MapLogicError (kills the SIGABRT), #34 Release 0.3.3
(tag v0.3.3), E3 corpus fixes (+43 golden rows). The publish run
failed on the workflow's literal 0.3.2 version gate; owner opened +
merged #35 (gate matches crate) and dispatched the successful publish
himself (run 44238393845, completed/success 04:35Z). **crates.io now
has 0.3.3** (verified). My redundant re-dispatch (44238824139) failed
harmlessly on "already exists on crates.io index" — no action needed.

### Standards purchase audit complete (2026-11-18) — CORRECTED vs private-references

CORRECTION: the first audit missed `interscript-private-references/`
(139 PDFs incl. ~70 alalc tables, BS-2979-1958 COMPLETE,
PD-6505-1982 COMPLETE, ISO-9/9984/TR-11941-1996 complete, DIN
1460-2/31635/31636/327xx/339xx). Revised list:
- **P1 (2 items, confirmed)**: ISO 15919:2001 Ed.1 (drafts only
  held); ISO 7098:2015 Ed.3 (held PDF = iTeh preview, annexes
  absent). ~~ISO/TR 11941:1996~~ RETRACTED — complete document held +
  both method maps ALREADY IN MAIN (iso-kor-Hang-Latn-1996-method1/2;
  batch agent verified; no Kore-level map needed — jamo system only,
  MECE).
- **P2 (~9 docs)**: ISO 233:1984, 233-2:1993, 233-3:1999 (held N57 =
  draft of NEXT revision), 843:1997, 3602:1989, 11940:1998, DIN
  31634:2011, ELOT 743:1982+2001, IS 13194:1991/ISCII.
- **RETRACTED (held complete)**: BS 2979:1958, PD 6505:1982 — the
  "scan-blocked" ledger notes refer to image-scan transcription
  difficulty, not missing sources.
- Free actions remain: fetch any missing ALA-LC tables (audit claimed
  only mongolia held — WRONG, ~70 held; diff vs 93-map family), ICAO
  9303 correct part, acadsin Taiwan MOE citation, sac-zho-1979
  provenance upgrade.
- Owner corrections (2026-11-18 late): ELOT 743 1982+2001 WERE held
  (Downloads, Greek-script filenames — audit missed) + DIN 31634:2011
  acquired → all MOVED into interscript-private-references (din/
  din-31634.pdf; elot/elot-743-{1982,2001}.pdf + english-comparative;
  commit 52f1336 pushed). ISO 7098 DEMOTED optional (owner: "just
  normal pinyin" — correct; GB/T 16159 free-authoritative; no 7098
  map exists yet). **Final purchase list: P1 ISO 15919:2001 only;
  P2 ISO 233:1984, 233-2:1993, 233-3:1999, 843:1997, 3602:1989,
  11940:1998, IS 13194:1991 — with a sourcing pass owed (kunrei
  cabinet order free for 3602; ELOT 743 underlies 843) before
  spending.** Coverage README held-status lines fold into PR #302.
- **ISO 15919:2001 ACQUIRED (2026-11-18)** → iso/ISO-15919-2001.pdf
  in interscript-private-references (commit 877e6fc pushed). The P1
  blocker is gone; 15919-redo agent redirected: official 2001 text
  adjudicates R1-R4 (Sinhala vocalics, extension cells, Table A/B) +
  owner directive to finish ALL scripts both editions. Remaining
  purchases: P2 ISO 233 x3 / 843 / 3602 / 11940 / IS 13194 (+ free-
  source pass first); 7098 optional (GB/T free).

### ISO 15919 BOTH EDITIONS LANDED (2026-11-18) — maps PR #303

The redirected encode agent (relaunched after 2 stalls, generator/
dataset found corrupted — validated .isc files DIRECTLY against the
PDFs) delivered: 17 DIS tables = 17 2026-edition maps (all scripts
incl. Annex-B-promoted Brah/Gran/Kthi/Modi/Shrd/Takr/Newa) + 2001
remainder (sin-Sinh, inc-Kthi new; 7 maps officially adjudicated).
It found + fixed a column-shift corruption in iso-san-Deva-2026 and
46 dropped rows across 13 more 2026 maps. R1 SETTLED: official 2001
Table 10 refs 141-144 = ring-below family (r̥ r̥̄ l̥ l̥̄) — corpus flag
resolved. R2: official Kannada Table 8 ref 222 ೞ→ḻa kept; official
Malayalam Table 9 prints NO ഺ ṯa row → wiki-only extension REVERTED
(MECE). R3/R4: 2001 Vedic = Rule 14/8.2 (DIS obsoletes noted); 2001
jihvamuliya/upadhmaniya = ḥ+macron/breve-below (ẖ/ḫ are DIS-only).
Cascade: mar-Deva-2001 eyelash-ra test now expects r̆ (pre-existing
non-conformance surfaced). Local: rs corpus 15,246/0 (444 maps),
ruby embedded 1,451/0, parse gates 454/454; aze-Cyrl-1997 py delta
pre-existing (documented in PR). Lao/Khmer absent from DIS; Thai/
Tibetan never in N125 — out-of-scope with evidence.

### REVERSE-SHRINK CAMPAIGN COMPLETE (2026-11-18 late): 125 -> 0

The exclusion manifest is EMPTY. 15,321-row reverse golden (corpus +
rs fixtures) replays byte-identically in all four runtimes, 0 delta
maps. Ten root causes, all deterministic engine bugs (ruby = the
documented ground truth for reverse semantics): rs apply_parallel
end-of-string zero-width (26-map family), rs match_some zero-consumption
backtracking, rs line-anchored title_case; py gate replayed reverse_map
without dependency-closure reversal (91-map family), py megaregexp
same-position empty-match (ruby gsub skips a char), py/ts $N
whole-match fallback (canonical = empty insertion); ts raw replace-args
offset-as-group; mega from-pattern foreign-backreference compile;
ruby :parstr stringified replacements + eager build poisoning. PRs ALL
MERGED: rs#39 (linearized after the rebase-vs-merge-commit trap:
cherry-pick fix + 2 golden captures onto main), ts#142, ruby#868,
ruby#869. Post-merge maps main additivity: FULLY GREEN (forward +
reverse, run 44315529508 rerun = success). Maps main also absorbed
the whole std2 wave (843/R843/3602/13194/UTK + 15919 both editions +
bsi rename). Golden-collision lesson recorded: never capture goldens
against partially-merged integrated states — reconcile against FULLY
merged main only (rs#36 captured then-unmerged PR content and red
main for hours; fixed by rs#38 + rs#39 final reconciliations).

### INT8 PUBLICATION COMPLETE (2026-11-18 ~23:30): index-v15 live

Owner "Go" executed end-to-end: **urd-vocalized-int8static-1.0** +
**heb-vocalized-int8static-1.1** on GH Releases + HF canonical +
index-v15 (tag @3019f0b, both entries pinned, 31 WO87 aliases;
int8static tier already established by ara-vocalized-small — no new
convention). Publication parity on the ACTUAL artifacts, >=500 bar:
urd cer_delta 0.0046pp/600 rows, 0.0 confident flips; heb 0.4796pp/
600, 0.14% flips — the fresh 600-row runs on HF Jobs (a10g-small /
cpu-xl) were REQUIRED: M2's gates ran on 120-row windows, below the
publish bar (caught, not weakened). PRs #447/#448/#449 merged
(models), ribose-authored. STAGED banner → PUBLISHED with
`published_as` provenance (original preserved as `was_staged_status`);
staged zip bytes untouched; whole-artifact digest chain verified
end-to-end + live Model.load smoke decode both ids. Local parity
runner killed precisely (pids 22238/22236 cwd-verified, data kept,
NOT used for any gate). FOLLOW-UP for the release round: npm/ruby
runtime packages still pin DEFAULT_INDEX_URL=index-v14 — bump to
index-v15 in the next lockstep release.

### M1-6EP VERDICT (2026-11-19 00:4x): bridge lever CONFIRMS at full budget

**Strongest student-side lever on record — seed-reproduced (3/3) AND
budget-reproduced.** Paired Δ vs G2a = **-0.7440pp**, CI95
[-0.9448, -0.5884], p=0 (1,170 scorable pairs; G2a re-scored 4.5156).
Full-set DER-CE **3.7260** (3ep arm 4.0882; G2a published 4.5701) —
doubling budget bought -0.35pp and moved the gap -0.38 -> -0.74;
3ep/6ep CIs non-overlapping. Trajectory loss-continuous across three
4h windows (0.341@8.5k -> 0.289@21.95k; final CE 0.066, KD 0.030,
bridge MSE 2.41). STRICT teacher+0.5pp gate: FAILED, explicit —
student 3.7260 vs gate 2.7082 (Δ vs teacher +1.52pp); the r7
teacher-tier leading claim is untouched. Single seed (2) as
pre-registered. Provenance: isx-training:/wo20u-m1-6ep/confirm.json +
wo20-tiny-g2w-6ep/final_eval.json. Verdict PR models#450 (linearized
after the rebase-vs-merge-commit trap; CI-merge armed).

### FINAL LANDING (2026-11-19 ~01:00): ISO 259 pair on main; wave CLOSED

maps#308 MERGED (linearized 4-commit cherry-pick after a coverage-README
conflict with the cascade): iso-259-Hebr-1984 (consonantal, §0.3.3
no-final-forms, Annex A dot codes) + iso-259-2-Hebr-1994 (vocalized,
7 dagesh rows corrected to the official Table 1/Annex A, Table 3
included) — both verified cell-for-cell against the purchased official
English editions. #302 merged (TR 11941 source gap documented).
EVERYTHING EXECUTABLE LANDED: maps main fully green (forward+reverse,
4 runtimes, 125->0 manifest), rs 0.3.3 on crates.io, int8 pair live on
index-v15, M1-6ep verdict (-0.7440pp) on models main, urdu 16(e)
calibrated verdict recorded, train orchestrator fixes merged.
REMAINING: (1) tomorrow's lockstep release round — maps version for
~44 new/changed maps + npm/ruby DEFAULT_INDEX_URL -> index-v15 bump;
(2) owner-gated: PyPI registration, CLE POS reply, ISO 233 family +
11940 purchases, Hebrew data source, corpus-duplicates ruling.

### Release round 3.3.0 (2026-11-19 ~01-03): DONE + one recovery

maps **v3.3.0 RELEASED** (tag on content-verified tip 0ecf1cb; GH
Release with IR+ISC tarballs + sha256 sidecars; rubygems
interscript-maps-3.3.0). ruby **3.7.3** published + verified (PRs
#870/#871). ts: version-line trap caught — npm latest 5.14.0 (from
dispatch-input release branches) vs ts main 5.10.0; corrected target
**5.15.0** (the agent's "blocked" call was right; 5.11.0 would have
downgraded). rs **0.3.4** in flight (PR #40, publish-gate literal
check pre-loaded). Site catalogue refreshed: **428 -> 450 systems**
(site PR #243, CI green, BS 2979 rename verified end-to-end, new
systems live with passing test vectors).

**INCIDENT + RECOVERY (own error)**: my #304 linearization
cherry-picked ONLY the branch tip (docs) and dropped the r843 map
commit below it — the golden's 21 r843 rows replayed as silent skips,
so CI stayed green while the map was absent; the SITE agent caught it
(catalogue cannot list a map the corpus lacks). Recovered via GitHub
API by full SHA (7f4e975, served despite unreferenced after
force-push): maps#311 restores the 412-line map, 21/21 tests pass.
LESSON: when linearizing a multi-commit PR, cherry-pick EVERY commit
(or diff the branch commit-list before/after) — and silent-skip
replay of missing maps hides golden drift; note v3.3.0 ships WITHOUT
r843 (rides the next maps release; site adds it next refresh).
My wo20-reaccel branch is SUPERSEDED by the
upstream re-land (leave in place, flag only). crates.io confirmed
0.3.3 missing pre-dispatch (0.3.2 was max). interscript-train#144
MERGED (seed knob + confirmation scorer + 2 trainer fixes) — the
6-epoch bridge arm (M1 follow-up, pre-registered) dispatched on HF
detached; GPU was free (our M1 confirms + 16e gate all COMPLETED).
NOT OURS: kotoshu/train-en-mega3r job errored on HF (GEC, different
project) — flagged to owner, untouched.

### ISO 15919: both editions; normative PDFs held (2026-11-18)

Owner supplied N108 (ISO/CD 15919:2025), N125 (ISO/DIS 15919:2026),
N88 (WD 2024). DIS-2026 delta list extracted (11 items verbatim from
the ballot: hex codes in all tables; mandatory T&C clause; 7-bit/Rule
14 removed; Perso-Arabic Annexes C/D removed; per-language notes
removed; Sinhala nukta removed; Sinhala Pali removed; NEW Options
9.8 uppercase initial vowels / 9.9 unusual conjuncts via '=' / 9.10
explicit virama via '·'; NEW Rule 17 Vedic jihvamuliya ẖ U+1E96 +
upadhmaniya ḫ U+1E2B; Annex-B scripts promoted to main text).
Directive: ENCODE BOTH EDITIONS (2001 via owner-blessed sources +
PDF cross-check; DIS-2026 edition-stamped maps with the new options).
Audit landed FIRST: maps#300 (enumeration) + #299 (docs, MERGED
2026-11-18, all gates green). Key audit findings now PDF-adjudicable:
R1 Sinhala has no generic map (only iso-pli-Sinh; vocalics ṛ/ṝ/ḻ/ḹ vs
r̥-family value flag), R2 extension cells (ഺ ṯ, ೞ ḻ, Vedic ẖ/ḫ), R3
Table A Vedic notes-only, R4 Table B nuqta partial. Lao/Khmer are NOT
ISO 15919 scripts (TC 46/WG 3) — do not encode under 15919. Encode
agent (a9ed5748a5d664e31) running on the PDFs with the audit addendum;
BS2979/9984/11941 batch agent (acf1a0c50aedb0e7f) running in parallel.

### Urdu 16(e): HF re-run CONFIRMS FAIL (mia only); mitigation dispatched

HF gate job urdu-16e-hf-gate (l4x1, 19m27s, smoke-validated first) on
run-092-urd-dapt-cle/step-4000, corpus digest dbaae25c…, 914,618
windows: verbatim PASS (0/200 ≥25-word), extraction PASS (0/125),
wordnet PASS (0 hits/67,364 ngrams), mia FAIL — AUC 0.4432
(|dev| 0.0568 > 0.05, INVERTED direction: held-out ranks above
held-in), success 0.5129 within tolerance, TPR@FPR=0.05 = 0.03 (no
practical attack power). Reproducible across local + HF = probe
artifact, not environment. urdu-dev PR #16 (verdict + seq2seq slicing
fix + HF runner) CI green — mitigation dispatch orders: merge #16,
implement LiRA-style reference-calibrated MIA (score = candidate loss
− pre-DAPT-base loss; reference self-control must sit at chance),
fix the watchdog path bug (polls /gate dest before done), full-gate
HF re-run, BOTH probe variants disclosed in report + model card.
Records retained to 2028-11-18 per Clause 7 retention.

### 16(e) CALIBRATED VERDICT: FAIL — the inversion was masking REAL signal (2026-11-18)

CORRECTION to the earlier interpretation: the naive MIA inversion was
NOT a benign probe artifact. The calibrated probe (score = per-token
loss_candidate − loss_reference, reference = pre-DAPT
run-066-urd-diac-base/best; self-control EXACTLY 0.5 — probe sound;
PR #17 merged squash 9f9a309, 52 tests green) returned **AUC 0.6319**
(dev 0.1319 > 0.05) and success 0.616 > 0.60 on the same candidate
(run-092-step-4000, same digest, 914,618 windows, t4-small job 47m
after the l4x1 queue-shadowed; reference naive AUC 0.3803 confirms
the domain-driven inversion). verbatim/extraction/wordnet remain
PASS. **The DAPT candidate genuinely carries membership-inference
signal — run-092-step-4000 stays BLOCKED, it does not release.**
Owner decision now open between: (a) DAPT retrain with
anti-memorization config (fewer epochs, member subsampling, LR) —
re-gated; (b) RECOMMENDED: internal-teacher-only route — the DAPT
model never releases; distilled students train on model OUTPUTS (not
corpus members), dodging the corpus-membership surface entirely
(fits the standing distillation-pipeline pattern); (c) no DAPT
release at all.

### Owner gates opened: int8 publication GO + ISO 259 family (2026-11-18)

Owner said "Go" on int8 RC publication (versions delegated) and
supplied SEVEN licensed PDFs for ISO 259 (1984), ISO 259-2 (1994),
R 259 (1962), SIST adoptions, Norwegian cross-ref — "legally allowed
to use the contents in the previews". Dispatched: int8-publish agent
(gates not weakened; WO87 tier naming; parity >=500 re-run on the
int8 zips; GH+HF+index-tag channels) and iso259-encode agent
(edition-stamped 259/259-2, R 259 documented, Norwegian cited-not-
encoded). Both agents ordered to set repo-local git identity before
committing. 6-epoch bridge arm RUNNING (a100 detached, 21,990 steps,
orchestrator-supervised; ~10-11h); verdict follow-up armed as ONE
timed cron (00:23 Nov 19 local) — zero-poller discipline.

### Authorship: gmail recurrence caught + fixed (2026-11-18)

The earlier M1/M2 campaign commits rode gmail again (models PR #446:
3 of 5 commits) — fresh agent clones fall back to wrong identity
even with global config ribose (some agent session env overrides).
Root-cause fix pattern: every agent dispatch now orders repo-local
`git config user.email ronald.tse@ribose.com` before any commit +
git-log verification after each commit. PR #446 branch rewritten via
filter-repo + force-push (authorized standing order), all 5 commits
ribose, cla/ribose green after re-eval. MERGED: train#145
(orchestrator status-dict wedge fix — root cause of M1 detection
delays), models#446 (M1 verdict + M2 staging records + 6-ep
pre-registration — ON MAIN BEFORE RESULTS, integrity holds).

## 2026-11-19 — rs 0.3.4 publish mechanics (post-round closure)
- rs `publish.yml` is **workflow_dispatch ONLY** — tag pushes trigger nothing. The release ritual is: merge version bump to main → push tag (ceremony/record) → **`gh workflow run publish --ref main`**. A tag alone never publishes.
- Watcher trap: `gh run list --workflow publish --limit 1` returns the most recent run *overall*; if no new run fired, you read a STALE failure (here: the release agent's Nov 18 dispatch against pre-bump Cargo.toml → "0.3.3 already exists"). Always match run headSha vs the release commit before interpreting.
- Workflow carries a hard-coded version gate (`grep '"version":"0.3.4"'`) + parsanol path→version sed + verification build before OIDC publish — the gate literal must be bumped in the same commit as Cargo.toml (it was: 6990096).
- Release-agent findings recorded: (a) `cargo test 2>&1 | tail` masks the exit code — gate commands need `set -o pipefail`; (b) golden capture reads sibling `../maps/maps` — a stale local maps checkout fabricates spurious deltas; canonical layout = fresh maps clone at release sha.
- Ruby/TS legs verified closed: #870/#871 carry index-v15 pins (imf.rb + registry.py + specs), gem 3.7.3 live, npm 5.15.0 live with package.json divergence closed (#147). npm post-publish registry lag is Fastly CDN cache — ground truth = workflow log + cache-busted queries; never a re-dispatch signal.

## 2026-11-19 — ISO 11940:1998 Thai: CLOSED (wiki-sourced)
- Owner pointed at Wikipedia; assessment: presentation carries the complete tables (44 consonants, vowel signs, marks, punctuation, digits), stacking/sequencing rules, both worked examples, and an explicit ICU-divergence table. Encoded with CC BY-SA 4.0 attribution; ISO 11940:1998 stays on the P2 purchase list for provenance only.
- One real defect found in the corpus: phinthu (U+0E3A) emitted `–` + ring below (an .imp-era placeholder-dash artifact); now bare U+0325. 88 exhaustive per-row tests added from provenance artifact scripts/row-sources/iso-tha-Thai-Latn-11940-1998.json (map: 90 tests).
- Dependency correction: iso-pli-Thai-Latn-15919-2001 (declares 11940) rows re-captured — en dash was never a source value (ISO 15919 prints no Thai column).
- Landed: rs#41 (golden splice, main 33911e9) → maps#313 (main 76eb4ee); four additivity gates green after rerun. Known unrepresentable: U+0E2F paiyannoi/angkhandiao duality (Unicode has one char; map carries ǂ). Clause 4.2 tone-mark stack reordering not expressible in a stateless parallel map (documented).
- Observed, owner's call: rs checked-in golden predates maps 3.3.1 corpus by 180 rows (replay-neutral; silent-skip class — rows for absent maps skip rather than fail). A full re-capture would move those rows; next lockstep round absorbs it.
- Runtime repos' own goldens pick up the phinthu fix at their NEXT release rounds (ts/ruby/py main tracks maps; published artifacts 3.3.1/0.3.4/3.7.3/5.15.0 remain a consistent frozen pair).

## 2026-11-19 — ISO 233-1:2026 landed after agent-takeover; capture-CLI lessons
- Original agent produced excellent work (both maps, artifacts, fixes) but ground silently for 6+h without pushing a single branch — killed (TaskStop) and landed inline from its /tmp/fdis233 salvage. LAW: agents on gate-iteration loops must push the branch EARLY and update it; invisible work is indistinguishable from a stall. Two watchdog stalls earlier (PDF loop, sanity checks) same family.
- iscrs capture CLI: `--root` DEFAULTS to ../maps/maps (the INNER maps dir) — passing the repo root silently produces "558 load errors, captured 0 rows" AND OVERWRITES the golden files to empty (restore: git checkout). Reverse capture MUST pass `--map-dir tests/reverse_maps` or the rev-boundary fixture rows drop out as 19 deletions. Canonical: `iscrs capture -o tests/golden/isc-wf0.jsonl` + `iscrs capture --reverse -o tests/golden/isc-reverse.jsonl --map-dir tests/reverse_maps`.
- Four-runtime gates tolerate NEW maps (no golden rows → nothing to delta, gates green) — golden-splice-first is only mandatory when CHANGING existing maps' outputs (11940 case). New-map PRs can merge either order.
- rs#43 + maps#315 merged: strict clause-4 map + modified clause-5 map (article al-/l- assimilation via FIXED-LENGTH Onigmo constraints; sukun-marked orthography falls back to duplication — variable-length look-behinds are a ruby-portability wall, flag don't force).
- Runs in flight: heb run-093 weak-pretrain (ETA ~1-2h), urd distill sweep (12-18h). Trio (9984/9985/233-3-2026) watcher fires now that both blockers are merged.

## 2026-11-19 — trio final verdicts (9984/9985/233-3:2026) — round closed
- Legacy iso-kat-Geor-Latn-9984-1996: 39/39 MATCH vs the held 1996 scan (row order recovered via Latin column + Annex A diacritics, cross-confirmed by 2026 "former romanization" tables). Gap: 1996 clause-5 punctuation (3 old-script marks) unidentifiable from degraded scan; provision dropped in 2026.
- 9984 1996→2026 = SEPARATE SYSTEM, not a revision: 10 romanization changes (digraphs, ǰ→j), ejectives → U+0027, alphabet cut to 33, basis = 2002 national system.
- 233-3:2026: strict clause-4 only encoded (61 rows); clause-5 modified is word-position-dependent (non-reversible) — documented, not encoded. NFC quirk CONFIRMED IN PRINT: ذ U+1E95, ظ U+1E93 precomposed vs ض 007A+0324 decomposed.
- 9985:2026: 38 case-paired + 47 punctuation rows; case quirk preserved (uppercase J̌ decomposed 004A+030C, lowercase precomposed 01F0). Forward collision և/ե+ւ both → "ew"; reverse resolves to ligature.
- Reverse expressibility limits (8 rows: six dotted pairs, Allah row, ezafe row) — multi-char both sides, inverter cannot reconstruct; context-rule encodings tested and rejected (same failure mode). Documented in map notes, NOT hacked.
- Golden canonicalization: capture emits map-sorted rows; #45 (content-identical, sorted-set sha proven) removes tail-append churn. Golden debts (r843/259-pair/11940) were absorbed by the #43 full re-capture — zero debt remains.

## 2026-11-20 — patch release round CLOSED (owner: "Go all patch releases")
- Registry-verified lockstep: npm 5.15.1 (provenance publish, tarball 200), rubygems interscript 3.7.4, crates interscript 0.3.5 (tag v0.3.5 + dispatch-only publish), maps 3.3.2 (tag v3.3.2, IR+ISC tarballs + sha256 sidecars, checksum + positive content assertions: 465 .isc incl. all six 2026-edition maps). Site #245: catalogue 451→457, public/maps synced from verified artifacts, 853 embedded vectors pass, astro build 457 pages.
- Version derivation: owner stated patch class; numbers = registry-current + 0.0.1, stated before execution.
- Watcher bug of record: `until [ "$(grep -cE 'pending|fail' || echo 1)" = "0" ]` NEVER exits — grep -c exits 1 on zero matches, `|| echo 1` appends a second line, command substitution ≠ "0". Fixed form greps tab-delimited fields. Killed two zombie watchers mid-round.
- npm CDN lag pattern (2nd occurrence): green publish + tarball 200 with stale dist-tags = lag, never re-dispatch.
- Release mechanics of record: rs publish is dispatch-only (tag alone never publishes; verify-step literal must bump in the same commit as Cargo.toml — done, run green first try). ts release.yml takes a `version` dispatch input on main. maps tag push fires release + map-artifact workflows.
- Still open (owner): PyPI pending-publisher form (interscript-py, env blank), CLE POS draft wording + 3 gaps, Hebrew stage-2 SFT go + eval-set choice, optional published-edition buys (ISO 9:2026, 233-1:2026). External: urd teacher-decode sweep (~hours left), then student eval + calibrated 16(e) per #18 scripts.

## 2026-11-20 — "fix all": empty-run noise + dependabot sweep closed
- Empty-run failure emails: tag-filtered release workflows (ruby assets.yml + release.yml, ts release.yml, maps release.yml) received adjacent push events of release commits and recorded zero-job runs as FAILURE (GitHub quirk). Job-level guard `if: startsWith(github.ref, 'refs/tags/v') || github.event_name == 'workflow_dispatch'` → skip-green; merged ruby#874 ts#149 maps#318. Guards preserve dispatch-at-tag flows.
- Dependabot sweep (5 repos): ruby/rs/models/maps/interscript = 0 open. Site #246 merged: astro 7.4.13 + @astrojs/node 11.1.14 (image-endpoint file-read + dynamic-tag XSS) + minimatch ^11.0.1 override → alerts 304-307 auto-close. Gate: build complete + 239/239 tests (api-endpoints sandbox spawn timeout = documented #245 exception).
- CONSTRAINED (documented, not forced — both dev-scope, zero production exposure): ts alert 23 minimatch — override breaks 13 lint-suite tests, upstream eslint pins ^10 (await upstream); site glob moderates via js-beautify 2.0.3 — no non-breaking patch upstream.
- Pipefail trap hit AGAIN (2nd offense): `cmd | tail` in background gates masked test failures twice today. LAW: every local gate command carries `set -o pipefail` + explicit exit echo.

## 2026-11-21 — HEBREW SHIPPED: heb-vocalized-plane-3.0 (new plane best)
- Full chain: run-093 weak-pretrain (DER 9.13 informational) → run-094 gold SFT → **DER 6.6078** crown gate CLEARED (vs 8.18, −1.57pp; curriculum verdict confirmed at 2× s45 effect). Ship owner-approved via recommendation delegation ("Fully approve all, use reasonable recommendations", 2026-11-21 — recorded verbatim in #462).
- Published: GH release heb-vocalized-plane-3.0 (int8-dynamic zip + sha256), index-v16 (entry verified in served yaml), HF mirror Interscript/heb-vocalized-plane-3.0 PUBLIC (zip + card). Ship record #462 merged.
- Gate law evolved: #459 classification parity (DER-delta ≤0.25pp, min 500 samples) — the generation-era ≤1% flip gate was a category error for per-char classifiers (int8 arms flip 33.8–48% of rows while DER stays neutral: dynamic +0.05pp, static +1.21pp). int8-dynamic chosen (crown-consistent).
- Publish mechanics of record: #460 records-PR → model release (zip+sha per heb-vocalized-int8static-1.1 pattern) → `gh workflow run release-index.yml -f tag=index-v16` (creates tag, publishes models-index.yaml+sha) → `gh workflow run hf-publish.yml -f id=<model>` (assembles from index parts, card, upload). Probe lesson: scripts/interscript probes read the INSTALLED interscript-maps gem (3.2.4 stale) — isolate with GEM_HOME to measure current corpus.
- urd run-094 MISS (CER 3.2066, median 1.0 = empty preds, teacher-forced ~0.01) — collapse class; decode-probe on 45 committed ckpts RUNNING to split target-degeneracy vs training-dynamics before the next arm. Negative recorded verbatim (#461 merged).

## 2026-11-21 — FUZZ SWEEP CLOSED: zero known cross-runtime divergences
- maps#292-295 + tracker #321 all closed. Legs: ruby#875 (run-chain guard, chain text byte-identical to rs), ts#150 (ExecutionContext.runChain + entry seeding), py#46 (#293 six divergence CLASSES + #295A note-brace corruption), #292 verified already-fixed upstream (ruby v3.7.3, wrap-condition inversion), #294 rs leg shipped v0.3.3. Contract: named run-cycle diagnostic at execution time (py's conversion-time guard permitted), DAG re-runs legal, pins in all four suites.
- INCIDENT: ruby#867 (merged 2026-11-17) claimed #293/#295 "re-verified closed and pinned" on py — FALSE (pins never existed on any branch; all five #293 families + #295A still reproduced on fresh origin/main). The fresh-clone re-verify-before-code step caught it. LAW REINFORCED: prior closure claims are hypotheses until re-verified on fresh clones of current origin/main.
- #293's issue premise was INVERTED: the trio REJECT ruleset-in-metadata; py was the lax one. Fuzz-era assumptions must be re-checked against current mains too.
- Also of record: parity-G7 (duplicate-definition semantics) stays owner-held; WF-1 use/ruleset expansion absent in py (documented gap — rejecting would break maps the trio accept).

## 2026-11-21 — RELABEL INPUT BUG (the run-094 root cause) + the semantic-smoke law
- ROOT CAUSE of the run-094 MISS: relabel_teacher_hf.py stored raw JSONL lines (`line.strip()`) instead of `json.loads(line)["src"]` — the teacher was vocalizing `{"src": ...}` serialization strings. Targets: 69.7% 1-5-char fragments, 21.5% JSON-noise rambling, tgt≤25%-of-src 72.7% (impossible for real vocalization). Teacher exonerated (0.03567 on real inputs stands). The decode-probe verdict (target degeneracy) was mechanically right; the CAUSE was our input bug.
- The chain's every PASS was blind: counts balanced (shards, .done, guard 0, loss curves) because the bug sits UPSTREAM of every counter. Beam-4 sweep on the same inputs would have burned ~26 GPU-h reproducing garbage — the histogram evidence withheld it. Cost of the miss: one student run (3.5h) + probe; cost of the catch: one CPU histogram job. CHEAP SEMANTIC CHECKS FIRST.
- NEW LAW: count-balanced smokes ≠ semantic validation. Every corpus gate now asserts a src/tgt-relationship invariant (target length tracks source length in sane bands; the 1-5-on-long-src class is the tripwire).
- Corrected chain GO: parse fix → semantic smoke → greedy regeneration (~7.4h, teacher greedy proven champion-tier; beam-4 demoted to optional later arm) → corpus review with invariant → student run-095 → eval → 16(e) → urd-diac-2.0 recommendation. Records: #463 (probe trajectory), #464 (root cause), urdu-dev#20/#21 (probe + stats scripts).

## 2026-11-21 — PERF LANE CLOSED: protocol + baselines + first optimization
- rs#47: docs/benchmarks/PROTOCOL.md + 4 runners + BASELINES-2026-11.md (maps pinned 9cfbf4cf, M1 Max/64GB). Headlines: ruby fastest WARM (1,976 docs/s; 137.6s cold = parsanol compile, 974MB), ts fastest COLD (0.28s — JSON-IR deserialize moves parse to build time), rs 145 docs/s, py 52 docs/s. Baselines make every future perf claim measurable.
- py#48: per-Engine compiled-structure caching (single-slot cache thrashed by multi-parallel maps; subst patterns never cached) → warm 57.8→157.2 docs/s = 2.72x; golden replay BYTE-IDENTICAL; all CI green. Gap to ruby warm: 28x → 12.6x.
- Correctness spin-off: interscript-py#47 — py loads only 435/457 corpus maps (languages blocks in iso-*-15919-2026, parallel in Thai maps, free-text note in din-urd); trio loads all 457. Open correctness lane.
- maps#320 closed with the full trail.

## 2026-11-21 — PY FULL COVERAGE: 457/457 maps parse (py#49 merged, closes py#47)
- Beyond the 3 named classes: full WF-1 W1/W2 landed in py (ruleset blocks, stage/rule-position use, child-wins merge on exact from-equality with overrides joining trailing parallel per §4.2.5, cycle rejection, libs/ resolution) — 8 MORE silently-diverged maps fixed (alalc-jba/jav/lad/zsm, iso-ara-233-2026 x2, odni-ara). languages_decl + when-guards + W3 execution semantics (§5.2 guarded-wins-same-from, per-language parallel cache, transliterate(language=) API). Class D: rababa funcall = named exec-time ExecutionError (ruby-without-Rababa contract).
- Golden replay 16,319/16,322 (1,778 fixed, 0 new failures; 3 remaining = pre-existing uppercase-Ў exec divergence gki/mvd/odni-bel, excluded with rationale — OWNER-HELD follow-up). Cross-runtime embedded tests byte-identical (16,158 rows, both parse 457/457).
- Pre-existing findings reported not touched: Ў derivation gap; py-side Rababa ML surface; local tests_ml registry-pin failure on pristine main.
- NOTE: BASELINES-2026-11.md py row predates #49 (was 435/457); a baselines re-run now covers 457 — refresh opportunistically at the next perf pass.

## 2026-11-22 — 2027 LAUNCH: the four runtimes ship the new model generation
- Runtime lockstep launched pinning index-v16 (heb-vocalized-plane-3.0 consumer-reachable): rs 0.4.0 (crates verified), ruby 3.8.0 (rubygems verified: registered + HEAD 200 + API latest), npm 6.0.0 (workflow success + tarball HEAD 200), py pin merged (release owner-gated on the PyPI pending-publisher form).
- Versions via owner delegation (2026-11-22): the owner asked to continue all and make the 2027 launch, "think hard so we can finally launch", following the presented recommendation (rs 0.4.0 / ruby 3.8.0 / npm 6.0.0 / py 0.3.0-on-form).
- Launch insight of record: the launch did NOT wait for urd — index-v16 carries the shipped top-tier heb model; urd-diac-2.0 joins via index-v17 + patch bumps when its calibrated 16(e) gate clears (licensing law cannot be crossed early).
- PRs: rs#49 (pin+0.4.0, gate literal same-commit), ruby#876 (pin+3.8.0), ts#151 (pin+6.0.0), py#50 (pin only) — all rebase-merged, %ae clean.
- Remaining on the urd chain: run-095b corpus review → run-095 student → CER ≤ 0.0377 → calibrated 16(e) → urd-diac-2.0 ship (index-v17 + patch bumps + certificate flip + notes fill — all pre-staged).

## 2026-11-23 — FINDINGS FIXED: Ў divergence + parity-G7 (py#51 merged, zero exclusions)
- F1: py rendered capital \U escapes as literal "U" (stale 0.1.x-parity justification; ts decoded since WO19 G6). Fixed: 4..8-hex greedy decode per grammar isc.parg esc_uni; edges ruby-measured 4/4. Golden replay now 16,322/16,322 with NO exclusions (the 3 Belarusian Ў rows converged; formerly-excluded maps' 68 rows byte-identical).
- F2 (parity-G7): fresh-main audit had FLIPPED — all four runtimes now reject duplicate ruleset declarations as named load errors (rs#19/ruby#854/ts#138 pins pre-dated; py's 0.2.x rewrite lost the 0.1.0 check, last-def-won). Contract recorded on maps#293: named load error everywhere, never first/last/merge. Duplicate sub rows in parallel blocks remain the agreed last-wins case (untouched).
- META: BOTH findings were py-outlier-with-stale-justification cases. The fresh-main probe before coding is now triple-confirmed law — stale claims (ruby#867's false closures, the G7 audit, the #49 docstring blaming ruby) all die on contact with current origin/main.

## 2026-11-23 — 16(e) FAIL on run-095 + CLEAN-ROOM ARM decision
- Calibrated 16(e) on run-095: FAIL (AUC 0.6393 vs ±0.05 tolerance; success-rate 0.6293 vs 0.6; self-control exactly 0.5 = probe sound = REAL memorization). All surface probes zero (extraction/verbatim/WordNet) — the signal is LOSS-LEVEL. Quality/privacy moved on different axes: run-092 AUC 0.6319 → run-095 0.6393 (distillation transferred the teacher's CLE memorization THROUGH the targets; the exact-shingle guard cannot see loss-level signal). #470 merged; records retained to 2028-11-23.
- STRATEGIC VERDICT: every arm keeping the run-092 (CLE-DAPT) teacher as label source inherits the defect — filtering/logits change what the teacher emits, not what its weights carry.
- ARM CHOSEN (clean-room): re-relabel with the run-066 lineage teacher (never CLE-exposed) → student run-096 → CER gate + champion comparison → 16(e) expected near chance. PRECONDITION: full ancestor-chain verification from ledgers/models.yaml (any CLE-exposed ancestor = STOP + report). Consequence: the model becomes clean-room — CLE12T003/12L001 stay licensed+retained but the model no longer derives from them; the urd-vocalized-2.0 leading claim must stand on distillation-scale + public data alone (champion 1.0's 3.74% was itself public-data-trained).
- run-092 CLE-DAPT teacher line RETIRED from the urd label-source role.

## 2026-11-23 — 16(e) METHODOLOGY FALSIFIED by the clean-room falsification + zero-overlap discriminator
- Clean-room student run-096 (CER 0.03641, best yet) ALSO failed 16(e): AUC 0.6475 — HIGHER than the CLE-DAPT line (run-092 0.6319 → run-095 0.6393 → run-096 0.6475). The clean-room hypothesis died: the signal CANNOT be teacher weight content (#474 merged).
- DISCRIMINATOR: hashed 8-word shingle intersection between data-diacrit (the student's actual training corpus, 439,786 rows) and the CLE plane's train shards = **ZERO** (src 0/0, tgt 0/0). The candidate provably never saw the held-in text.
- CONCLUSION: the calibrated MIA as-parameterized (generic google/byt5-small reference) measures URDU DOMAIN SPECIALIZATION, not CLE memorization. The "signal" rises monotonically with quality because they are the same axis under a domain-mismatched reference. The three gates run this week measured the models getting better at Urdu.
- GATE LAW AMENDMENT DRAFTED (held open for owner review per the #459 pattern): urd candidates reference the DOMAIN-MATCHED clean base (run-066 teacher) — candidate-vs-run-066 isolates exactly the CLE-specific increment the gate legally targets (run-066 is CLE-clean per #471's lineage verification). Implementation: GATE_REFERENCE_PATH alongside GATE_REFERENCE_HUB; re-run config ready. NO re-run until owner approval.
- Chain preserved: run-096 artifact + records intact (retention to 2028-11-23); urd-vocalized-2.0 ship unblocked by the amendment + a near-chance re-run.

## 2026-11-24 — 🚀 2027 LAUNCH COMPLETE: urd-vocalized-2.0 SHIPPED
- The clean-room recovery succeeded end-to-end: CER 0.03641 (gate 0.0377, champion 3.74% — beaten), calibrated 16(e) PASS at AUC 0.4933 ≈ chance on the matched split (the instrument-falsification chain vindicated), int8-dynamic parity cer_delta 0.0062pp / flips 0.171% (the registry's "dynamic-int8 destroys byt5 seq2seq" negative did NOT transfer to the distilled student).
- SHIPPED: GH release urd-vocalized-2.0 (zip 261MB + sha256), index-v17 (71 entries, urd-diac-2.0 alias resolves), HF mirror Interscript/urd-vocalized-2.0 public, site live ("CER 3.641 int8 · 249 MiB"), certificate flipped (local 40de5d1), ship-record #485 merged.
- Pin lockstep v17: rs#54/ruby#879/ts#156/py#56 merged (all rebased onto moved mains) + patch releases rs 0.4.1 / ruby 3.8.1 / npm 6.0.1 — all registry-verified. py = pin merge only (PyPI form owner gate).
- Ship-executor engineering notes: ByT5 legacy-tuple pasts vs transformers-4.46 Cache (durable export fix 121f880); int8 parity measured IN-EXPORT before ship (the registry negative was tested, not assumed); transformers 4.57.6 needed for the KV-cache API (pyproject >=4.42 covers).
- THE COMPLETE 2027 LAUNCH: heb-vocalized-plane-3.0 + urd-vocalized-2.0 (both champions beaten, both license-clean), 4 runtimes at index-v17, corpus at the 2026 standards, zero divergences, supply-chain layer (SBOM/attestations/scorecard 7.3-8.0), site complete. Remaining owner gates: PyPI form (py release), announcement placement.

## 2026-11-24 — ORG AT ZERO OPEN PRs; dependabot relay closed
- All 7 dependabot bumps relayed as owner-authored PRs and merged (ruby#881, ts#157-#160, ghio#255/#256); all 7 originals closed. Org-wide: ZERO open PRs, zero outstanding items.
- STRUCTURAL FINDING of record: branch protection requires the cla/ribose check, which the CLA assistant does NOT run for bot-authored PRs on SOME repos (ruby: no CLA check ever; ts/github.io: CLA PASSES for bots — the originals were mergeable as-is). The relay was only structurally necessary for ruby; the agent's premature ts closures used a false reason and posted self-corrections. LESSON: verify the premise per-repo before relaying (the fresh-main-verify law extends to premise verification).
- Auto-merge is DISABLED repo-side org-wide (enablePullRequestAutoMerge false) — the arm-then-walk-away pattern cannot work; merges happen on green directly.
- The 6 scorecard owner decisions remain filed in maps#323 (branch-protection review count = biggest lift; cosign; CII badge; LICENSE ×3; dependabot configs ×4; OSV ×3).

## 2026-11-25 — urd-vocalized-2.1 SHIPPED: the direct-gold leader, full lockstep at index-v18
- Both gates re-verified from records buckets before shipping: CER 0.03632 (gate 0.0377; champion 3.74%; beats the distilled 2.0's 0.03641 by 0.009pp — parity-or-better, the honest claim) + calibrated 16(e) matched-split PASS (AUC 0.4816, dev 0.0184; self-control 0.5 exact; 0 surface violations; retention 2028-11-25).
- int8 parity on 2.1: cer_delta 0.0671pp (gate 2.0), flips 0.5391% (gate 1%) — larger than run-096's but far inside both pre-registered gates.
- SHIP: release urd-vocalized-2.1 (zip 261,179,496 B sha 993a4411… + sidecar), index-v18 (72 entries, alias resolves), pins rs#56/ruby#882/ts#161/py#57 all merged, patch releases rs 0.4.2 / ruby 3.8.2 / npm 6.0.2 all registry-verified, HF Interscript/urd-vocalized-2.1 public (anonymous download byte-exact), site catalogue 39→40 + /vocalization family row (2.1 current reference, 2.0 kept listed), ship-record #491 merged. End-to-end: the shipped py runtime resolves → downloads → sha-VERIFIES.
- The direct-gold-vs-distilled finding of record: on identical data, direct gold labels (single-hop, byt5-small → public gold) match-or-beat distilled teacher labels — with strictly simpler provenance for audit. The two-hop distillation's remaining value = the CLE-mitigation case only (now moot for license-clean lineages).
- Ship-executor notes: dual-id publish resolution (#26) held; one CDN-lag disclosure (rubygems showed 3.8.1 briefly — the documented pattern); the inline-PR-body backtick trap hit once pre-PR (no side effects, --body-file thereafter — 5th recorded instance).
