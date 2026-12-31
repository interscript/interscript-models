# WO75 — D3: catalogue completeness on the site

Status: **PARTIAL — drift measured 2026-12-31; freshness check absent**
(see §Current state). The site's models catalogue is current; the site
maps catalogue and this repo's model catalogue are stale, and no CI job
fails on catalogue drift.

Goal: every shipped object (481 maps, all current index-v21 models,
three runtimes + API status) browsable on interscript.org.

Method: audit the site's map/model catalogue against models.yaml +
maps corpus; fill gaps; add runtime status cards (versions, conformance
level per WO61).

Acceptance: catalogue diff = zero; automated freshness check (site
build pulls the index and fails on drift).

## Current state (measured 2026-12-31)

- **Site models catalogue** — `interscript.github.io` (origin/main
  `6ce85c4`) `src/data/models-catalogue.json`: **43** entries =
  `interscript-models` `models.yaml` **43** models (0 drift).
  Generator: `scripts/generate-models.mjs` (reads
  `../interscript-models/models.yaml`).
- **Site maps catalogue** — `interscript.github.io`
  `src/data/maps-catalogue.json`: **457** entries vs `interscript/maps`
  origin/main `42b93d9` **481** maps → **24 maps missing** (last
  regenerated 2026-11-20, maps v3.3.2). Generator:
  `scripts/generate-catalogue.mjs` (parses `../maps/maps/*.isc` with
  the `interscript` npm parser; merges
  `docs/coverage/invertibility-ledger.json`).
- **This repo's model catalogue** — `docs/catalogue/models-catalogue.json`:
  **34** models (generated from `models.yaml` + index-v12, 20e7331,
  2026-10-23; the note says "regenerate, never edit", but no generator
  lives in this repo). Missing vs current `models.yaml` (43):
  `fas-vocalized-poetry-1.0`, `heb-vocalized-int8static-1.1`,
  `heb-vocalized-plane-3.0`, `khm-phonemic-1.0`,
  `multi-vocalized-base-1.0`, `multi-vocalized-base-1.0-ur`,
  `urd-vocalized-2.0`, `urd-vocalized-2.1`,
  `urd-vocalized-int8static-1.0`. Current index is **index-v21** (pins:
  ruby #930, ts #196, py #99) — the catalogue note still says index-v12.
- **Freshness check** — none. Site CI `.github/workflows/build.yml`
  runs `npm run check`, `npm run build`, `check:conformance` and the
  NewsML check; it never regenerates the catalogues or diffs them.
  `test/catalogue.test.ts` / `test/maps-pages.test.ts` are component
  tests with fixture data.
- **Runtime status cards** — not present in the site catalogue data;
  blocked on the WO61 certification report schema (runtime name,
  version, conformance level).

## Concrete steps

1. Site maps catalogue: check out `interscript/maps` at the released
   tag (v3.3.5), run `npm run generate:catalogue` in the site repo,
   commit the regenerated `src/data/maps-catalogue.json` (481 entries).
2. Site models catalogue: `npm run generate:models` after the next
   models.yaml index release; keep it in lockstep with the index tag.
3. This repo: regenerate `docs/catalogue/models-catalogue.json` from
   the current `models.yaml` + index-v21 (add the generator script here
   or make the note point at the site's `generate-models.mjs` + a
   source field); fix the `generated_note` index reference.
4. Freshness check (the D3 acceptance gate): add a `--check` mode to
   both generators (compute the catalogue, diff against the committed
   JSON, no write) and a site CI job that checks out `maps@vX.Y.Z` and
   `interscript-models@index-vN`, runs both `--check`s, and fails on
   drift. Acceptance command (local):
   `node scripts/generate-models.mjs --check && node scripts/generate-catalogue.mjs --check`.
5. Runtime cards: after WO61 ships the report schema, add
   `src/data/runtimes-catalogue.json` (version + certification level
   per runtime) generated from the WO61 reports and rendered on the
   site.

## Acceptance (testable)

- Regenerating both catalogues produces zero diff (`--check` exits 0).
- A deliberate drift (one map/model added to the source) makes the CI
  job fail.
- Catalogue counts equal the sources: maps = `maps/*.isc` of the
  released maps tag (481 at v3.3.5), models = `models.yaml` entries
  (43 at index-v21).
- Runtime cards render each runtime's version and WO61 level.

Note: the maps catalogue count follows the **released** maps tag (owner
version decisions); the site refresh does not invent a maps version.
