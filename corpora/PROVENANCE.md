# Corpus license provenance — the license gate's evidence file

Verified 2026-10-17. The gate blocks on `UNVERIFIED` (terms not read)
and on `LicenseRef-*` (read but restricted). Only verified-open SPDX
licenses clear it.

| corpus | upstream | license | verdict |
|---|---|---|---|
| fas-dia | [MahtaFetrat/HomoRich-G2P-Persian](https://huggingface.co/datasets/MahtaFetrat/HomoRich-G2P-Persian) | **CC0-1.0** (HF cardData, verified via API) | CLEAR |
| urd-g2p-dict | [humair025/urdu-g2p-dictionary](https://huggingface.co/datasets/humair025/urdu-g2p-dictionary) | **non-commercial** (HF card `license_name`, terms at github.com/humair-m/urdu-g2p) | BLOCKED — owner: may weights trained on it ship under the BSD release lane? |
| qcri-wiki | QCRI `Wikipedia_20240420.diac.jsonl`; system repo [kdarwish/Qatara](https://github.com/kdarwish/Qatara) carries **no license file** | default copyright | BLOCKED — owner: contact QCRI for terms |
| urd-dia | mixture of the `mahwizzzz` + `humairmunirawn` corpora (rababa-urdu/docs/paper-urdu/main.pdf) | none found on either source (HF/GitHub search) | BLOCKED — owner: contact authors or replace the corpus |
| tashkeela (classical, r8-mined) | tashkeela-processed via SourceForge/Kaggle (rababa-tashkeela/README.adoc) | **GPLv2** "as per the original datasets" | CLEAR for training; copyleft note for weight redistribution |
| khm-mekongphon | [byu-matrix-lab/MekongPhon](https://github.com/byu-matrix-lab/MekongPhon) @ `f80f6c1840c4818b51e05f2e00cded4701a5b662` (seed lexicon 8,040 pairs) | **none** on the repo — no LICENSE file (GitHub API licence null; README no licence section); LREC 2026 paper 2026.lrec-1.129 CC BY 4.0 (paper only); HF model card byumatrixlab/khmer-ipa apache-2.0 (weights only) | OWNER-APPROVED 2027-01-01 (#579) — licence/terms risk accepted; ingest + B7 retrain |
| khm-multi | run-090-khm-multi mixture (secryst/data-khmer-translit `<latn>` + Chuon Nath `<ipa>`, LGPL-2.1) + khm-mekongphon `<ipa>` | `LicenseRef-mixed-upstream` (upstream notes in khm-latn.yaml / khm-dict.yaml / khm-mekongphon.yaml) | OWNER-APPROVED 2027-01-01 (#579) for the MekongPhon addition; mixture licence_review records the mixed upstream |
| khm-latn-clean | cleaned rebuild of secryst/data-khmer-translit `<latn>` pairs (same source as khm-latn.yaml; cleaned deterministic filter, 8,873/17,911 rows; `scripts/build_khm_latn_clean.py`) | **none** upstream — secryst/data-khmer-translit carries no licence file (predecessor repo); MekongPhon seed lexicon used as pronunciation cross-check only (no rows enter) | OWNER-APPROVED 2027-01-01 (#579) for the B7 retrain line (same source; khm-multi.yaml review); publication owner-gated — the source licence stays UNVERIFIED |

## Owner decision queue (what the license gate is holding)

1. **urd-g2p** — non-commercial data: ship weights research-only, or
   retrain on an open replacement before release?
2. **qcri-wiki (ara-diac)** — QCRI has no license on Qatara; their own
   models are published. Ask QCRI for explicit terms, or retrain the
   ara lane on Tashkeela-derived data only (GPLv2 implications then
   apply to weights).
3. **urd-dia** — no licenses found on the mixed sources. Contact the
   paper authors, or rebuild the corpus from licensed sources.

Notes:
- Derived corpora (staged jsonl splits) inherit their upstream license.
- micsell/hebrew_speech_kan_nikud: NO license (WO43) — excluded from
  the registry entirely; owner ask drafted in TODO.sota/43.
