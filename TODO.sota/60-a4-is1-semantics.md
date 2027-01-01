# WO60 — A4: IS-1 v2 — denotational semantics

Status: **DRAFT COMPLETE — D2 release pending (WO74); §15 items 1–6
closed** (2027-01-01: cross-runtime sync, semantics-fix follow-up, and
the owner ruling on item 6, Option B). The semantics text is
`docs/IS-1-v2.md` (DRAFT v2), authored from the WO80 ten-point
inventory: every ruled point names its grammar anchor, reference
interpreter anchor and frozen vector; the remaining cross-runtime
divergences are recorded as OPEN in §15 rather than forced (items 1–6
are now closed; item 7 is the owner-held publication gate).

Progress: batches 1–5 (ruby#818/#820/#821/#822/#823), strict parse
(ruby#828), closure-audit vectors (ruby#931: `semantics_spec.rb`
27 → 34 examples, 0 failures; `rababa_model_id_spec.rb` 5/5;
`fail_loud_spec.rb` 12/12), cross-runtime sync (ruby#932, ts#202),
semantics-fix follow-up (ruby#933, ts#203, rs#106). Point 4 (ML
adapter) is ruled on the ISC surface and pinned by SPEC.md §6 +
ruby#926 + `rababa_model_id_spec.rb`; cross-runtime provisioning is
ruled Option B (2027-01-01, models#613; §12 R12.6, §14; TS audit
divergences fixed in interscript-ts#206).

Goal: complete the ISC specification with a semantics section so every
runtime behavior is derivable from the document; zero open rulings.
Method:
1. Collect every behavior where runtimes might diverge: boundary
   semantics, parallel rule priority, maybe composition, capture/ref,
   funcall typing, casing interactions, dependency staging order.
2. Write the denotational (or operational) semantics for the ISC
   fragment in IS-1; give each ruling a test vector.
3. Property-test all three runtimes against the semantics — the
   2026-12-31 closure audit ran the three-compiler probes and recorded
   the divergences as OPEN items.
Acceptance: IS-1 v2 released with the semantics section; the rulings
list emptied; each ruling has vectors in all runtimes' suites.
Remaining before release: `docs/IS-1-v2.md` §15 items 1–6 are closed —
only the owner-held D2 release (WO74: version/tag, artifacts, citation)
remains.
Depends: nothing; feeds A5.
