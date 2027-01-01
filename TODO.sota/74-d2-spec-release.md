# WO74 — D2: IS-1/ISC as a citable standard

Status: **READY FOR OWNER RELEASE DECISION — all engineering
preconditions closed (2027-01-01)** — A4 authoring is done (2026-12-31
closure audit): `docs/IS-1-v2.md` DRAFT v2 is the spec document (the
2026-10-21 finding — "the IS-1 spec document does not exist in any
repo" — is addressed: the A4 work authored it). §15 items 1–5 were
fixed in the 2027-01-01 cross-runtime sync and the semantics-fix
follow-up; item 6 (ML provisioning cross-runtime) was resolved by the
owner ruling of 2027-01-01 (Option B, models#613; normative §12 R12.6
/ §14; TS audit divergences fixed in interscript-ts#206). The
publication itself is owner-held: no tag, PDF/HTML artifact or citation
block is created from this work. The pre-publication pack is
`docs/IS-1-v2-publication-pack.md` (models#614; updated for the item 6
ruling): §15 status snapshot, WO61 certification-kit inventory, draft
citation block with placeholders, pre-publication checklist and
link/test verification notes. It chooses no version or tag.

Preconditions before the v2.0 tag:
- `docs/IS-1-v2.md` §15 items 1–6 closed — DONE (items 1–3: strict-parse
  sync in the PG grammar → TS/Py; dependency alias scoping + qualified
  form; reverse/strip/swapcase directives. Items 4–5: parallel `to` fn
  literal; word_boundary/non_boundary primitives. Item 6: ML provisioning
  cross-runtime, owner ruling 2027-01-01, Option B).
- Owner sets the version/tag (v2.0 per WO74) and the release artifacts
  — still open (owner-held).

Goal: versioned spec releases with a citation block; the spec becomes
an artifact others implement against.
Method: IS-1 v2 (WO60) tagged as spec release v2.0 on the canonical
repo; spec PDF/HTML artifacts attached; citation block (BibTeX) in the
README + site spec page. D1 (PyPI publisher) remains tracked in
WO53-ship-set; do not nag.
Acceptance: spec release tagged; citation renders on the site.
