# WO74 — D2: IS-1/ISC as a citable standard

Status: **READY FOR OWNER RELEASE DECISION** — A4 authoring is done
(2026-12-31 closure audit): `docs/IS-1-v2.md` DRAFT v2 is the spec
document (the 2026-10-21 finding — "the IS-1 spec document does not
exist in any repo" — is addressed: the A4 work authored it). The
publication itself is owner-held: no tag, PDF/HTML artifact or citation
block is created from this work. The pre-publication pack is
`docs/IS-1-v2-publication-pack.md` (models#614): §15 status snapshot,
WO61 certification-kit inventory, draft citation block with
placeholders, pre-publication checklist and link/test verification
notes. It chooses no version or tag.

Preconditions before the v2.0 tag:
- `docs/IS-1-v2.md` §15 items 1–5 closed or explicitly scoped out
  (strict-parse sync in the PG grammar → TS/Py; dependency alias
  scoping + qualified form; reverse/strip/swapcase directives; parallel
  `to` fn literal; word_boundary/non_boundary primitives).
- Owner sets the version/tag (v2.0 per WO74) and the release artifacts.

Goal: versioned spec releases with a citation block; the spec becomes
an artifact others implement against.
Method: IS-1 v2 (WO60) tagged as spec release v2.0 on the canonical
repo; spec PDF/HTML artifacts attached; citation block (BibTeX) in the
README + site spec page. D1 (PyPI publisher) remains tracked in
WO53-ship-set; do not nag.
Acceptance: spec release tagged; citation renders on the site.
