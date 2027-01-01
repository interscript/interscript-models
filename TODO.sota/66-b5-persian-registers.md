# WO66 — B5: Persian — hold < 0.7 across registers

Status: IN PROGRESS — poetry register arm + two-model line shipped (WO99);
router prototype measured (WO585, 2027-01-01); owner approved the
default-crown routing policy + cc-fa-web colloquial slice (2027-01-01);
colloquial gold-CER acceptance still gated on a human-vocalized gold slice
Goal: fas-diac 0.603 row-mean holds < 0.7 on poetry and colloquial
registers; Arabic-loan vocalization probe (the known residual).
Method: register-stratified eval sets (build from poetry corpora,
colloquial sources); probe the scar (docs 0.52% lesson: corpus-level vs
row-mean declared); targeted data if registers degrade; VRR.
Acceptance: register-stratified external-protocol numbers published.


## Source dossier (2026-10-25, for owner approval)

| source | register | license | note |
|---|---|---|---|
| Ganjoor (ganjoor.net) | poetry (Hafez/Saadi/…) | CC BY-SA 3.0 (site-stated) | the largest digitized divan corpus; attribution + share-alike |
| fa-Wikisource | poetry + classical prose | CC BY-SA 4.0 | attributable, steady quality |
| OSCAR-fa | colloquial/web | Common-Crawl-derived (CC0-shaded tooling) | register = modern web; quality filters needed |

Owner picks the sources -> corpora/<x>.yaml with sha256 pins ->
the register-hold arm (target: CER < 0.7 across registers).


## Register gap MEASURED (2026-10-26, full run)

fas-diac-base-1.0 on the Ganjoor vocalized poetry eval (3,497 verses,
79 poets, harakat-stripped inputs vs vocalized gold): **CER 33.67%** —
vs 0.603% on the news-classic register. The register gap is ~56x, now
quantified. The poetry corpus + eval are pinned
(run-089-fas-poetry-eval, sha 94f318f688b556be). The register-hold arm
(<0.7 across registers) requires poetry in training: the 3,497
vocalized verses are the seed; the owner source picks (dossier above)
scale it.


## Register arm RESULT (2026-10-26): the poetry seed HALVED the gap

The register-adapted model (fas-diac-base fine-tuned on the full 446k
corpus + the 3,497-vocalized-verse seed x10; gate-passed 0.69% on
news-classic) scores **CER 16.55%** on the identical Ganjoor eval —
vs 33.67% pre-register. HALVED. The per-section trajectory shows the
residual concentrates in dense-vocalization verses (the late eval
sections). Scale-up path: the owner source picks (dossier) grow the
vocalized seed; the recipe (checkpoint fine-tune + seed oversample)
is proven.


## Router prototype (WO585, 2027-01-01): two-model line measured

Prototype per-input router between `fas-vocalized-base-1.0` (crown) and
`fas-vocalized-poetry-1.0` (poetry specialist) measured on the pinned
poetry gate + clean docs (issue #585;
`docs/RESULTS.md#wo585-persian-two-model-per-input-router-prototype-20270101-issue-585`).
Both checkpoints decoded under the lineage protocol (specialist poetry
0.148401 and clean docs 0.199303 reproduced exactly; crown clean docs
0.006528 vs recorded 0.006527 — +0.0001pp).

| split | crown-only | poetry-only | oracle row-best | router (`nb_full`, t=0.5) |
|---|---|---|---|---|
| poetry gate (3,497) | 0.297277 | 0.148401 | 0.145803 | 0.156969 |
| clean docs (7,621) | 0.006528 | 0.199303 | 0.006475 | 0.011038 |
| pooled (11,118) | 0.097979 | 0.183293 | 0.050299 | 0.056938 |

- **Router:** `nb_full`, 34 input-only features (surface structure +
  orthography + top-64 cue fractions + 7 token-log-odds features over a
  14,045-token train-corpus lexicon), train-heldout register accuracy
  0.9779; deterministic, no gold/model-output/LLM input; frozen in
  `scripts/fas_router.py` + `scripts/fas_router_lexicon.json`. It recovers
  92.6% of the poetry-split oracle gain and 86.1% pooled; 2.32% of clean
  docs rows route to the specialist (175 crown-better rows), regressing
  docs clean 0.6527% → 1.1038%. Threshold sweep t=0.98 holds clean docs at
  0.6841% with poetry 0.195010 (t=0.5 is pooled-optimal). PROTOTYPE only —
  routing policy is owner-held; no release/version.
- **Baseline correction:** the WO66/WO99 "baseline (crown) 33.67%" is not
  the shipped crown's poetry row. The shipped crown
  (`fas-vocalized-base-1.0` = run-078/best) measures 29.73% (0.297277);
  the historical `fas-diac-base-1.0` (run-077/best, byt5-small) measures
  29.75% (0.297544; its docs full 0.6011% reproduces the historical
  0.603%). 0.3367 is not reproduced by either released lineage checkpoint
  under the protocol that reproduces the specialist rows exactly, and the
  WO66 eval script is absent from the bucket; treat 0.297277 as the
  shipped crown's pinned-gate row. The register gap is 29.73% → 14.84%
  (~2.0×), not 33.67% → 14.84%.
- **Owner decision (2027-01-01, issue #585):** (1) routing policy —
  **adopted `default-crown`** (t=0.98; alternative `pooled-optimal` t=0.5
  recorded), implemented as a prototype-status API
  (`scripts/fas_router.py` + `scripts/fas_router_policy.json`;
  `route(text, policy=None)` defaults to `default-crown`, CLI command
  path; 23 synthetic tests; no release/version/runtime wiring);
  (2) colloquial-register slice — **source `cc-fa-web`** approved
  (LicenseRef-CommonCrawl-Terms owner-reviewed/accepted; OSCAR-fa
  suspended); 2,000-row pinned slice built (slice sha `95f78b50…`,
  manifest `efeabeec…`, counts in `conformance/wo585/manifest.json`;
  corpus not republished), 0 overlap/decontam hits, decoded as a
  gold-free register probe:
  - router on colloquial/web scores docs-like (mean 0.029001; 32/2,000
    ≥ 0.5, 2/2,000 ≥ 0.98); `default-crown` routes **0.10%** (2 rows)
    to the specialist — comparable to clean docs (0.14%), 16× below
    `pooled-optimal` (1.60%);
  - crown vs specialist outputs disagree everywhere on colloquial text
    (0 exact match; mean char distance 0.2076; specialist mark density
    0.0228 vs crown 0.3158 — docs-like specialist behavior);
  - gold CER is **not computable** on cc-fa-web (unvocalized: harakat
    density 0.000626, no reference). Exact remaining gate: a
    **human-vocalized colloquial gold slice** for the B5 register-hold
    CER acceptance (candidates: vocalize the pinned 2,000-row slice or
    the CC-BY-4.0 `shenasa/persian-colloquial-read-speech` prompts; the
    only HF colloquial+diacritized_text dataset found,
    `Mousiol/fa_tts_dataset_studio`, has no licence metadata and
    synthetic provenance — ineligible pending owner review).
  Details: `docs/RESULTS.md#wo585-owner-decision-default-crown-routing-policy-adopted-20270101-issue-585`.
