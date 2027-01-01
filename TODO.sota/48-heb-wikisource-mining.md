
## API-route verdict (2026-10-15): all three API routes exhausted

he-wiki allpages-extracts: 1,244 pairs (thin). he-wikisource
categorymembers-extracts: 0 paragraphs (TextExtracts returns empty
with the categorymembers generator on Wikisource — confirmed twice).
The remaining viable route: **Wikisource database dumps**
(dumps.wikimedia.org, raw wikitext preserves niqqud inline, CC
BY-SA) — parse markup offline, no API rate limits. Next-session
item; the fine-tune trainer is ready and waiting on this supply.

## Dump probe (2027-01-01): 469,816-row candidate corpus staged; CC BY-SA owner gate

The dump route WORKS. Dump `hewikisource-20261201-pages-articles.xml.bz2`
(470,131,076 B; sha1 `eba4d4c3…`/sha256 `1ecea077…`/md5 `7c002db7…`;
CC BY-SA 4.0, site `rightsinfo`) streamed in-job (no local data) on
cpu-upgrade. Miner: `scripts/mine_heb_wikisource_dump.py` (probe + mine
modes; tests `tests/test_mine_heb_wikisource_dump.py`, 22 synthetic
tests).

- Thresholds (calibrated on the crown test: density min 0.4783 / p5
  0.5833 / median 0.6765 → 0.55 sits below p5; the WO48 draft's 0.85
  would keep only 4/1,864 rows): sentence unit, Hebrew letters >= 20,
  voc_frac >= 0.55 (share of Hebrew letters carrying >= 1 niqqud mark),
  Hebrew-letter share (excluding combining marks) >= 0.5. Cantillation
  U+0591–U+05AF dropped from targets; `src` = crown skeleton strip
  (18-char HEB_MARKS incl. maqaf; qamats qatan kept).
- Yield: 1,639,737 pages seen · 1,540,914 ns0 · 1,296,745 redirects ·
  28,185 pointed pages cleaned → 3,108,414 sentences → **469,816 kept
  rows / 30,053,872 letters** (avg 64.0 letters/row; 12,694 pages;
  900,408 cantillation marks stripped). Sweep (probe): (20, 0.55) raw
  592,889 / unique 481,810; (8, 0.55) unique 650,229; (40, 0.55) unique
  244,273; (20, 0.7) unique 154,500; (20, 0.85) unique 1,197.
- Dedupe: exact 71,951 + near 36,743 dropped (meteg-insensitive near
  key collapses /ניקוד vs /טעמים subpages). Contamination: 13+16 exact
  and 960+1,482 window (40-char, stride 20, visible input) drops — merged
  index 3,604 exact keys / 13,753 windows from hebrew-v4/test.jsonl
  (1,864 rows) + pinned Nakdimon gold (110 docs; commit 66ec5b6; MIT) —
  1,498 rows, 0.26% of threshold-passing candidates.
- Artifact: `hf://buckets/Interscript/isx-training/heb-wikisource-mined/`
  — 8 shards × 58,727 rows (244,471,465 B), `manifest.json` sha256
  `6d8f3c4697cc5c5662154cf00140a601e7712e19a29c61ce17b33484b80a3a7a`,
  `SHA256SUMS.txt` sha256 `a7f42390…`, `DONE`; `probe/probe.json`
  sha256 `b6ab06f8…` + 60-row reservoir `sample.jsonl` sha256 `79571fb6…`.
  Verify job re-hashed every file from the bucket: 9/9 OK, 469,816 rows,
  0 bad rows. Rows carry `src, tgt, title, pageid, revid` (per-row
  attribution). Jobs: probe `rhtse/6b372c9196fdc27e8a6586a8`, mine
  `rhtse/6b37306c8ed4b5948fa2afbd`, verify `rhtse/6b3733d88ed4b5948fa2b3e3`
  (first diagnostic probe `rhtse/6b3727e98ed4b5948fa2a703`).

**Gate (owner sign-off required; NO training run, nothing published).**
1. Licence: CC BY-SA 4.0 — share-alike/copyleft question for weights
   trained on the corpus (same line as the WO94 Ganjoor record) and
   whether he-wikisource gold supplements the crown lineage
   (hebrew-v4 is LicenseRef-mixed-internal, owner-approved 2026-11-21);
   attribution = per-row title + pageid + revid (page history) + card.
2. GPU for the fine-tune (~8–14 GPU-h per WO48) and the WO48 quality
   gate: nikud DER <= 8.18 on the crown benchmark AND g2p-chain nCER
   < 0.2393.
No `corpora/*.yaml` entry yet — register only after the owner's licence
decision. `docs/RESULTS.md` "WO48b — he-wikisource dump mining probe".
