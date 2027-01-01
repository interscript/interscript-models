# WO43 — HE gold-nikud speech arm: the second contender path for g2p

## The insight

Our SHIPPED Hebrew g2p chain is nikud-model → nikud→IPA rules
(py#29/#30) at **0.2393** nCER. Its ceiling is the NIKUD model, not
the rules. The audio chain (WO36) attacks g2p directly; this arm
attacks the OTHER end: better nikud → the shipped chain improves with
NO new runtime artifact. The frontier reference: ReNikud 0.0244 grade
nikud would put our chain near-frontier without winning the audio
contest.

## Resource (availability VERIFIED 2026-10-14)

`micsell/hebrew_speech_campus_nikud` — public, non-gated, 28.6 GB,
117 train parquets, **GOLD nikud annotations** over campus-radio
speech (WO36 "alternative noted", never pulled). Also
`micsell/hebrew_speech_kan_nikud` (same family). License check
against the dataset README REQUIRED before any training run
(third-party data → owner visibility per the no-unauthorized-use
instinct; note in RESULTS before launch).

## Arms

1. **run-068-nikud-gold-ft** — fine-tune the shipped nikud champion
   lineage (plane-2.0 architecture, WO04 trainer) on campus-nikud
   pairs (unpointed→pointed derived from gold). Mix with the original
   training corpus (replay to avoid register forgetting — the
   r9-yallamorph convention-drift lesson). Gate: nikud DER ≤ 8.18 on
   the crown benchmark AND g2p-chain nCER (nikud+rules on the
   phonikud gt) < 0.2393.
2. If plane-arch retraining is too heavy for the queue: byt5-base
   nikud arm as a MEASUREMENT (is gold speech data worth anything to
   the chain?) before committing the plane retrain.

## License check (2026-10-14): FAILED — arm BLOCKED

The dataset README carries NO license field (default all-rights-
reserved). Training on it without permission is off-limits. Unblock
path: owner-to-owner ask to micsell for a research license; until
granted, the gold-nikud arm stays parked and the HE g2p path rides on
WO36/42 only.

## Queue position

After WO41 (urd-diac-base) and only if WO36/42 haven't closed the
audio path — the two paths are complements; whichever converges
first ships. NOT launched this wave (fleet full: e12 a100, WO39 l4,
parity l4, 500h cpu).

## Cost

Fine-tune ≈ 8-14 GPU-h; byt5 measurement arm ≈ 6 GPU-h.

## Owner-ask draft (micsell, pending review — do NOT send without approval)

Subject: Research license request — hebrew_speech_campus_nikud

Hi — we (Interscript, BSD-3-Clause open source) would like to use
hebrew_speech_campus_nikud (gold nikud annotations over campus-radio
speech) to fine-tune our open Hebrew nikud model. The dataset README
carries no license, so we are asking directly: would you grant a
research-use license (attribution + share-alike of derivative
annotations acceptable)? Happy to discuss terms.

## Audio path probe — issue #643 (2027-01-01)

Owner approval 2027-01-01 (issue #643): explore the ivrit.ai audio path
(HF terms + ~$500 labeling budget) or the micsell licence ask. No
external emails or requests were sent; the micsell draft above stays
owner-held.

**HF access (rhtse token, data-file resolve probe).** GRANTED today:
`ivrit-ai/audio-v2`, `audio-vad`, `audio-labeled`, `crowd-transcribe-v5`
(plus ungated `audio-v2-40s`, `jbd`, `turbo-benchmark`,
`hebrew-asr-bench-results`). GATED 403 — "Access to dataset
ivrit-ai/<repo> is restricted and you are not in the authorized
list.": `audio-base`, `audio-transcripts`, `audio-v2-transcripts`,
`audio-v2-opus`, `eval-d1`, `eval-whatsapp`, `crowd-transcribe-v4`,
`crowd-transcribe-v4-wm`, `whisper-training`, `crowd-recital`,
`crowd-recital-whisper-training`, `crowd-recital-yi`,
`crowd-recital-yi-whisper-training`, `crowd-whatsapp-yi`,
`crowd-whatsapp-yi-whisper-training`, `knesset-plenums`,
`knesset-plenums-whisper-training`, `knesset-committees`, `VoxKnesset`,
`eval-forced-alignment`, `hebrew-handwriting-ocr-benchmark`,
`jpress-demo`. Owner action: accept HF terms on each repo page
(gated=auto = one click per repo; the card may read while the data
file still 403s — probe the data file, not the README). The WO36 pair
corpora are usable now; the ivrit.ai eval sets are not until the owner
clicks. Note: `audio-v2` (raw, >20K h) has no transcripts without the
gated companions; the pair repos (`audio-labeled` 88,379+13,386,
`crowd-transcribe-v5` ~165K) are self-contained and need no alignment.

**Public gold pointed speech (checked 2027-01-01).** Only the micsell
family is gold-niqqud speech and it stays licence-blocked (no license
field): `micsell/hebrew_speech_kan_nikud` (8,000 train + 2,000 test;
audio 16 kHz + pointed `sentence`; ungated public),
`micsell/hebrew_speech_campus_nikud` (60,739 + 15,185 rows; precomputed
Whisper features + token labels), `micsell/nikud` (text-only
576,112 + 63,882). Also public: `Phonikud/saspeech` (OpenSLR 134
SASpeech 30h: 4h manual gold-standard transcripts + 26h automatic;
custom non-commercial IPBC licence; card text carries diacritics +
non-standard phonetic marks, phonemes from phonikud),
`Phonikud/ILSpeech` (~2h studio, 2 speakers, id|ipa|text, phonikud
phonemes + manual corrections, non-commercial),
`renikud/phoneme-dataset` (CC-BY-4.0 text→IPA derived from VoxKnesset
via whisper; no audio). None of these unblock the line.

**WO36 convention audit — the run-062 student verdict is INVALID.**
`run-050` WDS shards carry an EMPTY `pointed` field on every row
(verified on shards 0000/0050/0100/0125 and the run-063 prefix):
`ivrit_wds_core.build_sample` looks up `pointed_map.get(text, "")`
while `build_wds.load_pointed_by_uuid` keys `f"{repo}-{uuid}"` — the
join never matches. Teacher v3 (`run-061`) therefore never saw pointed
text: its espeak-he targets are consonant skeletons from unpointed
transcripts, and WO40's `ivrit_dev_per_true` 0.1382 is a skeleton
PER. `run-062` labels.jsonl (136,767 rows, all crowd-transcribe-v5;
unique uuids 128,398) has vowel fraction 0.1534 (phonikud gold 0.4101)
and 0.0 stress marks; nCER vs espeak-he(unpointed) 0.1183 vs
espeak-he(pointing) 0.4550 (200/200 matched; 25/200 = 12.5% of
pointed sentences break espeak-he into letter-name language-switch
phonemes — needs a target guard or another phonemizer). Phonikud
floors: vowel-stripped gold nCER 0.4101, espeak-unpointed nCER 0.4251
— the run-062 student's 0.4462 is a skeleton-convention structural
score, not a domain-mismatch signal; "converged at 0.44 / label-filter
parked" does not describe a vowel-full experiment. Also: the 200.61h
slice consumed only crowd-transcribe-v5 and (sorted `test-*` before
`train-*`) ate its official test split: 20,695/20,711 = 99.92% of
`crowd-transcribe-v5` test rows are in the WO36 labels; `audio-labeled`
test is clean (0/13,386). run-063's 500h build is incomplete (95
shards, no BUILD_DONE/build_report; same empty pointed). Transformer
tokenizer targets also default `with_stress=False` → no stress marks
(phonikud/MILIM gold carry U+02C8).

**Pinned probe slice.** `hf://buckets/Interscript/isx-training/heb-audio-643/probe-v1/`:
210 rows / 1,064.87 s (0.2958 h) from the clean official test splits,
excluding the WO36 label uuids: `probe-audio-labeled.tar` (200 rows,
1,040.56 s, sha256 `fe424bf1…`), `probe-crowd-transcribe-v5.tar`
(10 rows, 24.31 s, sha256 `38774162…`), `probe_manifest.json` sha256
`1c71bffa…`, `SHA256SUMS.txt` `f4b546f3…`; 209/210 rows carry
run-049 plane-2.0 `pointed` text. Counts/hashes only in git; audio and
text stay on the private bucket. Audit record:
`hf://buckets/Interscript/isx-training/heb-audio-643/audit.json` sha256
`ff412009…`. Jobs: `rhtse/6b37478c8ed4b5948fa2cb0d` (cpu-xl, 99 s),
smoke `rhtse/6b3746a196fdc27e8a659f7b` (cpu-xl, 129 s); code
`tools/heb_audio_643_probe_job.py` sha256 `1258398d…` in this PR.

**Minimal spoken-norm line (execution WO, NOT launched).**
1. Fix the pointed join (uuid key) and rebuild a pointed slice
   (run-049 pairs-pointed.jsonl already has 326,190 pointed rows);
   add an espeak-he breakage guard (drop/repair the letter-name rows)
   and `with_stress=True` (or another stress source) at target time.
2. Retrain the teacher on pointed vowel-full targets (re-define the
   held-out PER gate in the same convention; WO40's 0.1382 is
   skeleton-convention) → relabel the slice → byt5-base student →
   evaluate MILIM-Bench + phonikud with the merged harnesses. Cost:
   WO43's 8-14 GPU-h class (teacher ≈ 3 GPU-h; relabel + student ≈
   run-062's shape).
3. Labeling compute at the WO09 rate ($0.28/audio-hour): $500 ≈
   1,786 audio-hours; the 200h slice ≈ $56; a 500h slice ≈ $140; the
   full >20K h corpus ≈ $5.6K (outside the envelope).
4. Remaining owner gates: accept HF terms on `eval-d1` / `eval-whatsapp`
   (and any other gated repos the WO needs); decide whether to send
   the micsell licence ask; approve the corrected-convention execution
   WO protocol (pre-registered gates: held-out vowel-full PER,
   MILIM-Bench WER/CER/exact, phonikud nCER < 0.2393). Issue #643 stays
   OPEN for these gates.
