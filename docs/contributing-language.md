# Contributing a language — the 2-YAML path

Everything Interscript trains is **config-driven**: a language is two
YAML files plus a held-out eval set — never a fork of the pipeline.
This document is the onboarding and community-intake path: what to
bring, the provenance and licence record, the two file shapes with a
worked example, the pre-registered gates a PR must pass, where a
learned component slots in when the table underdetermines, and how to
run the checks locally.

If you need something this document does not say — or a documented
command does not work — that is a framework bug: file it on
[interscript-models](https://github.com/interscript/interscript-models/issues)
(see [Known gaps](#known-gaps)) instead of working around it.

## What you bring

| you have | you contribute |
|---|---|
| An authority document (BGN/PCGN, ALA-LC, ISO, UN/UNGEGN, national standard) | a deterministic **map** — a `.isc` system in [interscript/maps](https://github.com/interscript/maps) (no model needed) |
| A licensed corpus of (input → output) pairs | a learned model through the two-YAML path below |
| Both | both: the map carries what the table determines; the model completes what it underdetermines |
| A vocalized dataset without a recipe | an [intake offer](#offering-a-language-map-or-dataset-community-intake) — triage happens before any GPU time |

A model-backed language is normally two PRs: the map (and the map's
model hook, below) in interscript/maps, and the corpus + recipe in
this repo. The deterministic map stays the authority-backed layer; the
model is only where the table cannot decide.

### Provenance and licence law

1. **Every corpus source declares a licence.** Use an SPDX identifier
   (e.g. `CC0-1.0`, `CC-BY-SA-4.0`, `MIT`, `Apache-2.0`, `LGPL-2.1`,
   `GPLv2`). Two markers are blocked:
   - `UNVERIFIED` — terms not read;
   - `LicenseRef-*` — terms read, but restricted (non-commercial,
     unlicensed, custom).

   A blocked source cannot reach publish. Only an explicit, dated,
   attributed owner waiver opens it: a `license_review` record on the
   source — `{status: owner-approved, date: "...", note: "..."}`. The
   licence string itself is never loosened.
2. **Provenance is recorded, not assumed.** Each source carries
   `provenance: <upstream URL> (snapshot date)`; the corpus header
   records who produced the data, what it derives from, how the licence
   was verified (e.g. HF cardData checked via API), and any attribution
   or ShareAlike requirement. Derived corpora inherit the upstream
   licence. The original verification ledger is
   [`corpora/PROVENANCE.md`](../corpora/PROVENANCE.md).
3. **Pins are immutable.** Every split declares `path`, `rows` and
   `sha256` (the 64-lowercase-hex digest of the file, or of the
   `SHA256SUMS.txt` sidecar that pins every shard); all three are
   schema-required and a placeholder (`SEE-RUN`, `TODO`, any value that
   is not 64 lowercase hex digits) is rejected by `isxml validate`. Corpus
   references are pinned:
   `name@YYYY-MM-DD` or `name@v1[.2]`, never a moving ref (`main`,
   `latest`). Placeholders are not pins.
4. **Data lives on the sanctioned channels.** Stage splits on a HF
   bucket (`kind: bucket`) or HF dataset (`kind: hf-dataset`); release
   assets use `kind: gh-release`. Never `raw.githubusercontent.com`,
   never a large local file.
5. **No LLM teacher for diacritization.** The contract validator
   rejects any diacritization recipe whose stage or route names an LLM
   (`llm`, `gpt`, `claude`, `gemini`, `glm`). LLM labels hallucinate
   haraqat; the corpus is the authority.
6. **Weights and code are BSD-3-Clause.** Data keeps its own licence; a
   restricted upstream licence attaches a dependency note to the
   weights.

## The two YAMLs

Both live in this repo, at the paths shown; the filenames must match
the declared `id` (`isxml plan <id>` looks up `recipes/<id>.yaml`).

### 1. `corpora/<source>.yaml` — the pinned data

| field | meaning |
|---|---|
| `id` | corpus id, lowercase `^[a-z][a-z0-9-]*$` |
| `task` | `diacritization`, `g2p`, `transliteration` or `tagging` — must equal the recipe's `task` |
| `sources[]` | ≥ 1 source: `kind`, `id`, `license`; optional `revision`, `sha256`, `mount`, `provenance`, `license_review` |
| `splits{}` | at least `train` and `test`; each split is `{path, rows, sha256}` — all three required, `sha256` a 64-lowercase-hex digest (other splits such as `dev`, `val`, `sadeed` are allowed and follow the same rule) |
| `raw`, `recovery_run` | optional recovery lineage (raw files as staged, and the run that rebuilt the splits) |

`kind` is schema data, but `isxml plan` mounts only registered volume
providers: `bucket` (`hf://buckets/<id>`) and `hf-dataset`
(`hf://datasets/<id>`), both read-only at `mount` (default
`/data/<index>`; legacy trainers declare fixed mounts such as
`/data-dia`), and `gh-release` (fetched at runtime, not mounted). An
unregistered `kind` fails at plan time with the registered list.

### 2. `recipes/<lang>-<task>.yaml` — the training contract

| field | meaning |
|---|---|
| `id` | `<lang>-<task>`, `^[a-z]{2,3}-[a-z0-9-]+$` |
| `task` | same four kinds; must match the corpus |
| `corpora` | `{train: <ref>, test: <ref>}` — refs are `name@pin` or `name@pin#split`; the test ref may name a different corpus (see `heb-diac`) |
| `model` | declared model family (e.g. `byt5-base`, `byt5-plane`) |
| `stages[]` | ordered stages; `stage` must be a registered type (`sft`, `oracle_relabel`, `distill`, `decode_policy`, `plane`, `lexicon_fusion`); a stage needs a `route` (`legacy:<path-to-trainer>`) and/or `params` |
| `gates` | `quality` (≥ 1 of `cer_max`, `wer_max`, `per_max`), `convention` (`row-mean` or `corpus-level`), `anchor` (the protocol/ledger line the gate is anchored to), `parity`, `license` (default true) |
| `negative_results[]` | refuted techniques recorded so nobody retries them |
| `deps` | wheels installed before a legacy route runs (default `torch==2.5.1`, `transformers==4.46.3`, `accelerate>=1.1.0`, `sentencepiece`) |
| `channel` | only `gh-releases` |

How a stage becomes a job: with a `route`, `isxml plan` emits a
budget-guarded HF Jobs argv (script from the route's basename, params
as `<ENV_PREFIX>_<KEY>` env vars plus `<ENV_PREFIX>_RUN`, default
prefix `U`); without a route (e.g. `decode_policy`) it is metadata that
travels with the artifact, not a job.

### Worked example — the smallest shipped pair

`fas-dia` (Persian diacritization data, CC0-1.0) and `fas-diac` (its
recipe) are the smallest complete pair in the registry. Copy their
shape.

[`corpora/fas-dia.yaml`](../corpora/fas-dia.yaml):

```yaml
id: fas-dia
task: diacritization
sources:
  # Upstream: verified CC0-1.0 via HF cardData (2026-10-17).
  # haraqat targets derived deterministically from HomoRich's Mapped
  # Phoneme field per rababa-farsi/docs/RESULTS.md — derived work of a
  # CC0 dataset stays CC0.
  - kind: hf-dataset
    id: MahtaFetrat/HomoRich-G2P-Persian
    revision: main
    license: CC0-1.0
  # Staged jsonl splits consumed by training (bucket copy of the above).
  - kind: bucket
    id: Interscript/isx-training/run-076-fas-diac-retrain
    revision: run-076
    license: CC0-1.0
splits:
  train: {path: train.jsonl, rows: 445869, sha256: 05ea4b33aaaec7fcddabd8d6bbefa56323efd6fac30b6ae242869372026eb845}
  test: {path: test.jsonl, rows: 9288, sha256: 67513aa16ec142abde1df2d1782d548aa84f3841c171150b53a7ba82cb60b95f}
```

[`recipes/fas-diac.yaml`](../recipes/fas-diac.yaml):

```yaml
id: fas-diac
task: diacritization
corpora:
  train: fas-dia@v1
  test: fas-dia@v1#test
model: byt5-base
stages:
  - stage: sft
    route: legacy:interscript-train/train_fas_diac_hf.py
    params: {epochs: 3, bs: 16, accum: 2, gate: 0.0052}
gates:
  anchor: TODO.sota/47-fas-diac-release.md (docs split, corpus-level)  # the 0.52% docs line
  convention: corpus-level
  quality: {cer_max: 0.0052}
  parity: {mode: single-row, agree_min: 0.98, three_way: true}
negative_results:
  - byt5-small undershoots the docs recipe on the same split and data
    (0.65% at 3ep, 0.60% at 6ep vs docs 0.52%) — the docs 0.52% line is
    ByT5-base 3ep on the 464K derived pairs (rababa-farsi RESULTS.md);
    backbone, not epochs, is the variable (run-077/run-078)
```

## The eval-set expectation

- **A held-out split your gate numbers are honest against.** Every
  corpus declares `train` and `test` (schema-enforced). The recipe's
  `test` ref names the split the quality gate is measured on — it may
  be a different corpus from `train` (`heb-diac` trains on
  `heb-knesset-weak` and evaluates on `hebrew-v4@v1`).
- **Weak or machine-labelled mass is never the eval split.** It can
  carry supervision or a structural key, but the quality gate reads a
  gold held-out set; decontaminate it against every pinned eval
  (overlap windows, exact-duplicate removal) and say how in the corpus
  header.
- **Declare the aggregation convention and the anchor.** A gate number
  without its `convention` (`row-mean` or `corpus-level`) and `anchor`
  (the protocol/ledger line) is rejected by the schema — the `fas`
  scar. Quote both conventions when they differ.
- **Parity is measured on ≥ 500 samples in the shipped decode mode**
  (single-row greedy, `ids = byte + 3` with trailing EOS; see
  [`SPEC.md`](../SPEC.md) §4 and
  [`conformance/CONFORMANCE.md`](../conformance/CONFORMANCE.md)).
- **The regression gate compares against the registry's best-known
  numbers** and flags a worse candidate for owner review; it never
  blocks silently.

## Pre-registered gates a PR must pass

The threshold values live in `recipes/<lang>-<task>.yaml` and are
authored **before** training. Changing a threshold after seeing a
result is a re-registration and must be recorded as such; refuted
techniques stay in `negative_results`.

| gate | what it checks | passes when | blocks publish |
|---|---|---|---|
| **quality** | recipe `gates.quality` thresholds (`cer_max`, `wer_max`, `per_max`) against the metrics JSON (`{"cer": …}`) | every declared metric ≤ its threshold | yes |
| **parity** | runtime-mode parity. Generation (`kind: generation`, default): `ort_single_cer` present, `single_vs_batched_agree` ≥ `agree_min`, and with `three_way: true` (default) `agree_bf16_ort` ≥ `agree_min`. Classification (`kind: classification`): `der_delta_pp` (or `der_reference_pp` + `der_candidate_pp`) ≤ `der_delta_max_pp` (default 0.25pp) on ≥ `min_samples` (default 500) rows | all declared criteria met | yes |
| **license** | every source of every corpus the recipe references | none is `UNVERIFIED` / `LicenseRef-*` unless an owner `license_review` waives it | yes |
| **conformance** | a frozen vectors file for the model (`model`, `decode.mode: single-row-greedy`, ≥ 1 `src`/`out` row) — supplied to the gate with `--conformance`; byte-exact reproduction of every row by the runtime (`isxml conformance`) | vectors valid and runtime byte-exact | yes |
| **regression** | metrics vs the registry's best-known numbers — supplied with `--registry` | never blocks — flags for owner waiver | flag only |
| **budgets** | declared `perf.size_mb` / `perf.decode_ms_per_row` vs actual index entry / measurement | within the declared budget | yes, when declared |
| **graph_io** | ONNX graph inputs/outputs are fp32 (WO79) | fp32-clean boundary | yes, at export/publish |

The publish guard (`pipeline.publish.check_publish_ready`) enforces the
last mile: an explicit semver (versions are the owner's decision — never
a moving ref), green quality / parity / license gates, and a
conformance vectors file present. `isxml validate` reports structural
contract errors as `FAIL` (exit 1) and restricted-licence sources as
`BLOCKED` (exit 0 — the contract is valid, publish stays blocked until
the owner waiver exists).

## How a learned component slots in when the table underdetermines

A deterministic map carries what the authority table determines.
Where the table cannot decide — diacritization / vocalization,
grapheme-to-phoneme, phonotactic targets — the map keeps the
deterministic layer and calls a model through its `rababa` funcall's
`config:` key:

```
stage main {
  rababa config: "<model-id>"
}
```

Per [`SPEC.md`](../SPEC.md) §6, the key resolves as an IMF model id
against the `models.yaml` index (re-verified cache hit, or
sha256-verified download into the cache); legacy config `"200"` keeps
its legacy meaning; a bare URL is never a config key. The artifact
kind selects the runtime: `kind: plane` runs the plane K-pass model,
any other IMF artifact runs single-row greedy byte decode.

Technique dispatch (the WO62 doctrine; `model:` in the recipe declares
the family):

- **Finite ambiguity the table fully determines** → rules only, no
  model.
- **Abjad + lexicon** (Arabic, Urdu, Persian, Hebrew diacritization) →
  ByT5 SFT, optionally `oracle_relabel` and `decode_policy`; never RL
  at SFT convergence and never LLM teachers.
- **Abugida** → lexicon-first (`lexicon_fusion`) with ByT5 fallback and
  a rule composite; report lexicon hit-rate.
- **Phonotactic / G2P targets** → ByT5 SFT; never CTC (Thai plateaus
  around 70% PER under CTC). Report VRR alongside DER for vocalization
  tasks.

Naming: the published id follows `{lang}-{target}[-{tier}]-{major.minor}`
with the target tag from `docs/naming/` (`vocalized`, `ipa`,
`phonemic`, `latn`), assigned from decode evidence. The version is an
owner decision, never picked in a PR.

## Offering a language, map, or dataset (community intake)

**Maps and authority references.** Open a PR or issue in
[interscript/maps](https://github.com/interscript/maps) with the
authority citation (document, edition/date, pages). The deterministic
map follows the maps repo's own `CONTRIBUTING.md`.

**Vocalized datasets and corpora.** Open an issue in this repo
(`Data offer: <language> <task>`) with:

- language and task (`diacritization` | `g2p` | `transliteration` | `tagging`);
- upstream / authority (URL and snapshot date);
- licence and terms (SPDX id or licence text), including attribution,
  ShareAlike, or research-only conditions;
- size, format, and a 3-row schema example — not bulk text;
- whether a held-out eval split exists, and whether any labels are
  machine-generated;
- provenance (who produced it, what it derives from);
- where it can be staged (public HF dataset / bucket, or a private
  bucket for owner review).

**Triage and verification path — every offer follows this order:**

1. **Zero-GPU probe.** Read the licence terms, count rows, check
   dedupe and decontamination against the pinned evals, identify the
   ambiguity classes, and decide map vs model vs decline. No GPU time
   is committed before this clears.
2. **SHA-pinned corpus.** Stage the splits and write
   `corpora/<source>.yaml` with sources, licence, provenance, `rows`
   and `sha256`.
3. **Pre-registered gate.** Write `recipes/<lang>-<task>.yaml` with the
   quality threshold, convention, anchor, parity policy and
   `negative_results` — before any training run.
4. **Train on HF Jobs** through the spine (`isxml plan`): `--detach`,
   `--timeout >= 4h`, step checkpoints, bucket I/O, at most two
   concurrent big-GPU apps.
5. **Export + gates + conformance.** IMF v1 artifact (fp32 graph
   boundary), quality/parity/license gates, frozen conformance
   vectors.
6. **Owner-gated publish.** Explicit version, `models.yaml` entry and
   index tag, GH Releases + sha256 sidecar, HF mirror, model card.

**Maintainer response template:**

```
Thank you for offering <language> <task> <map/data>. We have logged the
offer and started the zero-GPU triage (licence/provenance check, row
count, decontamination against our pinned evals, ambiguity-class
assessment). Nothing is trained until that probe clears.

To continue we need:
- [ ] licence terms (SPDX id or licence text) and any attribution /
      ShareAlike / research-only conditions
- [ ] provenance: upstream URL + snapshot date, who produced the data,
      whether any labels are machine-generated
- [ ] size and format, with a 3-row schema example (not bulk text)
- [ ] a held-out eval split, or confirmation that none exists
- [ ] where the data can be staged (public HF dataset/bucket, or a
      private bucket for owner review)

If the probe passes, the path is: sha-pinned corpora/<source>.yaml ->
pre-registered recipes/<lang>-<task>.yaml (thresholds fixed before
training) -> HF Jobs training -> gates + conformance vectors ->
owner-gated models.yaml release under BSD-3-Clause weights.

Status: <probe pending / probe PASS -> corpus PR #N / probe FAIL: reason>
```

## Running the checks locally

Python ≥ 3.10. Install the dev extras (this also puts `isxml` on PATH):

```sh
pip install -e ".[dev]"
```

Or run the same entry point without installing: prefix every command
with `PYTHONPATH=src python -m pipeline.cli`.

```sh
# 1. Contracts — what CI's `contracts` job runs
isxml validate

# 2. Dry-run job plan for a recipe (prints the exact HF Jobs argv; never launches)
isxml plan fas-diac --run <run-id>

# 3. Evaluate the gates against your metrics/parity JSON
isxml gate <recipe> --metrics metrics.json --parity parity.json \
  --conformance conformance/<vectors>.json [--registry <baseline.yaml>]

# 4. Byte-exact conformance of an exported IMF zip
isxml conformance --vectors conformance/<vectors>.json --zip <model>.zip

# 5. The repo test suites and lint
PYTHONPATH=src python -m pytest tests/test_pipeline_contracts.py tests/test_pipeline_plan_gate.py -q
PYTHONPATH=src python -m pytest tests/ -q
ruff check src tests
```

Input file shapes for step 3:

```json
{"cer": 0.0052}
```

```json
{"ort_single_cer": 0.0052, "single_vs_batched_agree": 1.0, "agree_bf16_ort": 1.0}
```

For a `kind: classification` parity gate, supply
`{"der_reference_pp": …, "der_candidate_pp": …, "samples": 500}` (or
`der_delta_pp`).

`--conformance` points at the model's frozen vectors file (for the
worked example: `conformance/fas-diac-base-vectors.json`); without it
the conformance gate fails loudly. `--registry` points at the
regression baseline: either a baseline map keyed by recipe id —

```yaml
fas-diac:
  best: {cer: 0.0052}
```

— or a `models.yaml`-style index (top-level `models:`), where an entry's
best-known numbers come from its `best` block or its `metrics:` list;
entries declare the recipe they train with `recipe: <recipe-id>`.
Numbers are compared as recorded, so the metrics JSON must use the same
metric name and convention as the baseline entry. The regression gate
is flag-only: a worse candidate is reported for owner waiver, never a
non-zero exit.

CI on a PR runs `isxml validate`, the pytest matrix, `ruff check src
tests`, and a non-blocking `mypy src`. No GPU time is triggered by a
recipes/corpora PR.

### Dry-run record (2026-12-31, `origin/main` 028f184)

The documented commands were exercised against the smallest shipped
pair (`fas-dia` + `fas-diac`) on a fresh worktree, Python 3.10.5, no
GPU and no data download:

| command | result |
|---|---|
| `PYTHONPATH=src python3 -m pipeline.cli validate` | `0 problem(s), 1 owner-blocked`, exit 0 (the block is `cle-urd-digest-iob`, an expected owner-review item) |
| `PYTHONPATH=src python3 -m pipeline.cli plan fas-diac --run b8-dryrun-fas-diac` | prints one `hf jobs run` argv for `sft` with `/ckpt` rw, both corpus sources ro, `-e U_EPOCHS=3 … -e U_RUN=b8-dryrun-fas-diac`, `--timeout 23h -d`, exit 0 |
| `PYTHONPATH=src python3 -m pipeline.cli gate fas-diac --metrics m.json --parity p.json` (fixture inputs matching the schema above) | `PASS quality`, `PASS parity`, `PASS license`, `PASS regression`, `PASS budgets`, `PASS graph_io`; `FAIL conformance: no conformance vectors file`, exit 1 — see [Known gaps](#known-gaps) |
| `PYTHONPATH=src python3 -m pytest tests/test_pipeline_contracts.py tests/test_pipeline_plan_gate.py -q` | 22 passed |
| `PYTHONPATH=src python3 -m pytest tests/test_pipeline_*.py -q` | 66 passed |
| `ruff check src tests` | All checks passed |
| `pipeline.conformance.validate_vectors` over the 12 committed `conformance/**/*.json` vector files | 12 files, 0 invalid |

Not exercised in this dry-run: GPU training, export/publish (both
owner-gated), and byte-exact `isxml conformance` against a zip (no
artifact was downloaded). The gate fixture inputs are schema-shape
samples used to exercise the gate logic, not measurements.

Follow-up after the #591/#592 fixes: the same command with
`--conformance conformance/fas-diac-base-vectors.json` exits 0 with
`PASS conformance: 11 vectors, single-row-greedy` (all other gates
PASS); `isxml validate` stays `0 problem(s), 1 owner-blocked`.

## Known gaps

Found by the dry-run above and tracked separately. Both are now fixed:

- **#591** — `isxml gate` accepts `--conformance` and `--registry` and
  forwards both to the gate registry; `check_publish_ready` passes
  `conformance_path` into `evaluate()` so its gate map agrees with the
  separate file check (and refuses invalid vectors).
- **#592** — `SplitSpec` now requires `path`, `rows` and a 64-hex
  `sha256` on every split (placeholders are rejected by the schema); the
  shipped `corpora/khm-latn.yaml` `SEE-RUN` placeholders were replaced
  with the digests computed from the staged bucket files, and
  `corpora/qcri-wiki.yaml`'s unpinned `test`/`sadeed` splits were pinned
  from the source dataset files.


## Built by B8 (2027-01-01, issue #636)

Three outside languages ran the full path — corpora + recipe → `isxml
validate` → `isxml plan` → HF Jobs → candidate IMF export → `isxml gate`:

| language | corpus | recipe | rows train/test | verdict |
|---|---|---|---|---|
| Vietnamese (`vie`) | `vie-dia` | `vie-diac` (diacritization) | 10,403 / 1,427 | PASS — CER 0.03294 (< 0.0536) |
| Burmese (`mya`) | `mya-roman` | `mya-latn` (transliteration, BGN/PCGN — first `transliteration` recipe) | 1,858 / 642 | PASS — CER 0.0010, PER 0.00406 |
| Maltese (`mlt`) | `mlt-g2p-dict` | `mlt-g2p` (g2p, /IPA/) | 12,162 / 1,308 | PASS — CER 0.0139, PER 0.01748 |

Friction the three real runs surfaced (fixed on the spine, not forked):

- `isxml plan`'s `bash -c` dep bootstrap emitted `accelerate>=1.1.0`
  unquoted — inside `bash -c`, `>` is a redirection (`=1.1.0`), so the
  dep installed unpinned and a junk file appeared in the workdir. The
  planner now shell-quotes every dep specifier (`src/pipeline/planner.py`).
- The generic `{src,tgt}` trainer was the language-named
  `train_fas_diac_hf.py` (CER only; `MAXLEN 256` truncates long rows: 522
  Vietnamese train targets exceed 256 bytes and 204 Burmese train sources
  exceed it). The registered language-agnostic route is
  `train_byt5_seq2seq_hf.py` (interscript-train): row-mean CER + token
  PER (`U_PER_CONVENTION=whitespace|ipa`), verdict gate `U_GATE` on
  `U_GATE_METRIC`, `U_MAXLEN` default 1024 (truncation cap only), step
  checkpoints (`U_CKPT_EVERY`).
- The trainer script still has to be copied into the run dir
  (`/ckpt/<run>/<script>`) — `isxml plan` resolves the route to the
  basename only; unchanged, recorded as remaining friction.
- `imf.schema.ID_PATTERN` requires a trailing `major.minor` on the model
  id, so a candidate artifact cannot be named without a version-like
  suffix — candidate exports use a `-cand-0.0` placeholder (release
  versions remain owner-stated).
- The export parity arms use batched torch generate (fp32 + bf16) vs ORT
  single-row (the WO51 protocol); the cache-free per-row torch reference
  loop (`imf.parity.reference_decode`) is too slow on CPU for
  sentence-length targets (multi-hour for 600 rows) and was not used.
- The greedy KV self-check helper (`imf.export.onnx_greedy_kv`) cut
  generation whenever a 24-token window reappeared anywhere earlier in
  the output. ByT5 tokens are bytes — 24 tokens is ~16 Vietnamese
  characters — so repeated legal/administrative formulas truncated 8/600
  vie-diac parity rows to a prefix (unguarded ORT decode matched the
  torch reference exactly). The guard now only cuts consecutive echoes
  (`_loop_detected`; `tests/test_imf_loop_guard.py`).

See `TODO.sota/69-b8-community-intake.md` and `docs/RESULTS.md` WO69
B8a/B8b/B8c for the record.
