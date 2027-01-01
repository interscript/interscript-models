# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "numpy>=1.26",
#   "pyarrow>=15",
#   "soundfile>=0.12",
#   "huggingface_hub>=0.26",
#   "phonemizer>=3.2",
# ]
# ///
"""WO643 — Hebrew G2P spoken-norm line: pinned probe slice + convention audit.

Issue interscript/interscript-models#643 (owner approval 2027-01-01 to
explore the ivrit.ai audio path). This job does two counts-only things
on the ivrit.ai pair corpora that the rhtse HF token can access today
(audio-labeled, crowd-transcribe-v5):

A. PROBE SLICE (`/ckpt/heb-audio-643/probe-v1/`)

   A small pinned held-out audio+transcript probe for Hebrew G2P
   stress/spoken-norm evaluation and training. Source: the official
   `test` splits of `ivrit-ai/audio-labeled` and
   `ivrit-ai/crowd-transcribe-v5` (gated=auto; access granted on the
   rhtse account). Selection is deterministic: parquet files in sorted
   filename order, row order, keep rows whose uuid is NOT in the WO36
   training-label set (`run-062-ivrit-student/labels.jsonl`), keep
   non-empty Hebrew transcript and `1.0 <= duration <= 30.0` seconds,
   take the first CAP_PER_REPO rows per repo. Each kept row is decoded
   to 16-bit PCM WAV at native sample rate (header + sr recorded) and
   joined by repo+uuid with the WO36 pointing pass
   (`run-049-ivrit-point/pairs-pointed.jsonl`, crown plane-2.0 output)
   to attach `pointed` text when present.

   Output: per-repo tar shards (`row-NNNN.wav` + `row-NNNN.json`),
   `probe_manifest.json` (counts, durations, selection rule, per-file
   sha256; no transcript text and no uuids), `SHA256SUMS.txt`.
   Corpus text and audio stay on the private bucket.

B. CONVENTION AUDIT (`/ckpt/heb-audio-643/audit.json`, counts only)

   WO36's audio-supervised chain was recorded as "vowel-full pointed
   targets". This audit checks the convention actually used by
   run-062 (`labels.jsonl`) against the espeak-ng Hebrew phonemizer
   the teacher was trained with (`tok.init_backend("he")` ->
   `phonemizer` espeak backend `he`, `language_switch="remove-flags"`):

   - vowel fraction / stress-mark coverage of the run-062 labels;
   - nCER of the labels vs espeak-he(unpointed transcript) and, for
     the matched pointed rows, vs espeak-he(pointing);
   - espeak-he point-phonemization breakage rate (espeak-ng switches
     language and emits letter-name phonemes on a fraction of pointed
     sentences);
   - phonikud `gt.tsv` structural floors (vowel-stripped gold nCER;
     espeak-he(unpointed source) nCER vs gold), i.e. what a
     consonant-skeleton-convention system can score at best.

Env:
  OUT_DIR=/ckpt/heb-audio-643/probe-v1
  AUDIT_DIR=/ckpt/heb-audio-643
  LABELS_JSONL=/ckpt/run-062-ivrit-student/labels.jsonl
  PAIRS_POINTED=/ckpt/run-049-ivrit-point/pairs-pointed.jsonl
  GT_TSV=/repo/benchmarks/data/heb-g2p/gt.tsv
  CAP_PER_REPO=200        selected rows per repo (probe)
  LIMIT=0                 smoke: cap selected rows per repo (0 = CAP_PER_REPO)
  SKIP_PROBE=0            set 1 to run only the audit
  SKIP_AUDIT=0            set 1 to run only the probe build

Dispatched on HF Jobs (cpu-xl, detached; bucket mounted rw):

    hf jobs run --flavor cpu-xl -d --timeout 4h --secrets HF_TOKEN \\
      -v hf://buckets/Interscript/isx-training:/ckpt:rw \\
      python:3.12 bash -c 'set -euo pipefail; \\
        apt-get update -qq; apt-get install -y -qq espeak-ng; \\
        pip install -q numpy pyarrow soundfile huggingface_hub phonemizer; \\
        mkdir -p /repo; \\
        curl -sSL <repo tarball for branch> | tar -xz -C /repo --strip-components=1; \\
        python /repo/tools/heb_audio_643_probe_job.py'

where <repo tarball for branch> is the GitHub archive of the PR branch,
e.g. https://github.com/interscript/interscript-models/archive/refs/heads/\\
<branch>.tar.gz .
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import tarfile
import time
from pathlib import Path

OUT = Path(os.environ.get("OUT_DIR", "/ckpt/heb-audio-643/probe-v1"))
AUDIT_DIR = Path(os.environ.get("AUDIT_DIR", "/ckpt/heb-audio-643"))
LABELS = Path(os.environ.get("LABELS_JSONL", "/ckpt/run-062-ivrit-student/labels.jsonl"))
PAIRS = Path(os.environ.get("PAIRS_POINTED", "/ckpt/run-049-ivrit-point/pairs-pointed.jsonl"))
GT = Path(os.environ.get("GT_TSV", "/repo/benchmarks/data/heb-g2p/gt.tsv"))
SOURCES = ("audio-labeled", "crowd-transcribe-v5")
CAP_PER_REPO = int(os.environ.get("CAP_PER_REPO", "200"))
LIMIT = int(os.environ.get("LIMIT", "0"))
SKIP_PROBE = os.environ.get("SKIP_PROBE", "0") == "1"
SKIP_AUDIT = os.environ.get("SKIP_AUDIT", "0") == "1"
MIN_S, MAX_S = 1.0, 30.0
AUDIT_N = 200
STRESS_CHARS = "ˈˌ.-"
VOWELS = set("aeiou")

# Per-repo parquet transcript column (as used by the WO36 builder).
TEXT_COL = {
    "audio-labeled": "text",
    "crowd-transcribe-v5": "sentence",
}


def log(*args) -> None:
    print("[heb-audio-643]", *args, flush=True)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def norm_ipa(text: str) -> str:
    """Same normalization as the WO36 student gate: strip stress/space."""
    for ch in STRESS_CHARS:
        text = text.replace(ch, "")
    return text.replace(" ", "")


def lev(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def ncer(hyp: str, ref: str) -> float:
    ng, nh = norm_ipa(ref), norm_ipa(hyp)
    return lev(nh, ng) / max(1, len(ng))


def vowel_frac(ipa: str) -> float:
    chars = [c for c in ipa if not c.isspace() and c not in STRESS_CHARS]
    if not chars:
        return 0.0
    return sum(1 for c in chars if c in VOWELS) / len(chars)


def has_hebrew(text: str) -> bool:
    return any("\u05d0" <= c <= "\u05ea" for c in text)


def mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0


# ---------------------------------------------------------------------------
# A. Probe slice
# ---------------------------------------------------------------------------


def load_labels_uuids() -> set[str]:
    uuids: set[str] = set()
    with LABELS.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                uuids.add(json.loads(line)["uuid"])
    return uuids


def list_test_parquets(api, repo: str) -> list[str]:
    info = api.dataset_info(f"ivrit-ai/{repo}", files_metadata=True)
    return sorted(
        s.rfilename
        for s in info.siblings
        if s.rfilename.startswith("data/test-") and s.rfilename.endswith(".parquet")
    )


def audit_test_split(fs, api, repo: str, labels: set[str]) -> dict:
    """Counts-only audit of the official test split (uuid column only)."""
    import pyarrow.parquet as pq

    files = list_test_parquets(api, repo)
    rows = 0
    in_labels = 0
    for rel in files:
        with fs.open(f"datasets/ivrit-ai/{repo}/{rel}", "rb") as fh:
            pf = pq.ParquetFile(fh)
            for batch in pf.iter_batches(batch_size=4096, columns=["uuid"]):
                for u in batch.column("uuid").to_pylist():
                    rows += 1
                    if f"{repo}-{u}" in labels:
                        in_labels += 1
    return {
        "split": "test",
        "parquet_files": len(files),
        "rows_total": rows,
        "rows_in_wo36_labels": in_labels,
    }


def select_probe_rows(fs, api, repo: str, labels: set[str], cap: int) -> tuple[list[dict], dict]:
    """Deterministically select up to `cap` held-out rows from the test split."""
    import numpy as np
    import pyarrow.parquet as pq
    import soundfile as sf

    text_col = TEXT_COL[repo]
    selected: list[dict] = []
    inspected = filtered_dur = filtered_text = skipped_labels = 0
    files = list_test_parquets(api, repo)
    for rel in files:
        if len(selected) >= cap:
            break
        with fs.open(f"datasets/ivrit-ai/{repo}/{rel}", "rb") as fh:
            pf = pq.ParquetFile(fh)
            for batch in pf.iter_batches(batch_size=32, columns=["uuid", "audio", text_col]):
                for row in batch.to_pylist():
                    if len(selected) >= cap:
                        break
                    inspected += 1
                    uuid = row.get("uuid")
                    if f"{repo}-{uuid}" in labels:
                        skipped_labels += 1
                        continue
                    text = (row.get(text_col) or "").strip()
                    if not text or not has_hebrew(text):
                        filtered_text += 1
                        continue
                    audio = row.get("audio")
                    raw = audio.get("bytes") if isinstance(audio, dict) else audio
                    if not raw:
                        filtered_text += 1
                        continue
                    try:
                        pcm, sr = sf.read(io.BytesIO(raw), dtype="int16", always_2d=True)
                    except Exception:  # noqa: BLE001 — undecodable row skipped
                        filtered_text += 1
                        continue
                    if pcm.shape[1] > 1:
                        pcm = pcm.mean(axis=1, keepdims=True).astype("int16")
                    dur = pcm.shape[0] / float(sr)
                    if not (MIN_S <= dur <= MAX_S):
                        filtered_dur += 1
                        continue
                    selected.append(
                        {
                            "uuid": uuid,
                            "repo": repo,
                            "split": "test",
                            "dur": round(dur, 3),
                            "sr": int(sr),
                            "text": text,
                            "pcm": np.asarray(pcm[:, 0], dtype=np.int16),
                        }
                    )
    stats = {
        "split": "test",
        "parquet_files": len(files),
        "rows_inspected": inspected,
        "skipped_in_wo36_labels": skipped_labels,
        "filtered_no_text": filtered_text,
        "filtered_duration": filtered_dur,
        "selected": len(selected),
        "seconds": round(sum(r["dur"] for r in selected), 2),
        "hours": round(sum(r["dur"] for r in selected) / 3600, 4),
    }
    return selected, stats


def attach_pointed(rows: list[dict], wanted_keys: set[str]) -> int:
    """Join run-049 pointed text (crown plane-2.0) by repo+uuid."""
    by_key = {f"{r['repo']}-{r['uuid']}": r for r in rows}
    hits = 0
    if not wanted_keys or not PAIRS.exists():
        return 0
    with PAIRS.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            rec = json.loads(line)
            key = f"{rec.get('repo')}-{rec.get('uuid')}"
            if key in wanted_keys:
                by_key[key]["pointed"] = (rec.get("pointed") or "").strip()
                hits += 1
                wanted_keys.discard(key)
                if not wanted_keys:
                    break
    return hits


def write_probe_tar(path: Path, rows: list[dict]) -> list[dict]:
    import soundfile as sf

    entries = []
    with tarfile.open(path, "w") as tf:
        for i, r in enumerate(rows):
            meta = {
                "uuid": r["uuid"],
                "uuid_key": f"{r['repo']}-{r['uuid']}",
                "repo": r["repo"],
                "split": r["split"],
                "dur": r["dur"],
                "sr": r["sr"],
                "text": r["text"],
                "pointed": r.get("pointed", ""),
            }
            jb = json.dumps(meta, ensure_ascii=False).encode("utf-8")
            wb = io.BytesIO()
            sf.write(wb, r["pcm"], r["sr"], format="WAV", subtype="PCM_16")
            wav = wb.getvalue()
            for name, data in ((f"row-{i:04d}.json", jb), (f"row-{i:04d}.wav", wav)):
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))
            entries.append(
                {
                    "row": i,
                    "dur": r["dur"],
                    "sr": r["sr"],
                    "wav_bytes": len(wav),
                    "meta_bytes": len(jb),
                }
            )
    return entries


def run_probe() -> dict:
    import pyarrow  # noqa: F401 — fail early if deps missing
    import soundfile  # noqa: F401
    from huggingface_hub import HfApi, HfFileSystem

    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    token = os.environ.get("HF_TOKEN") or None
    api = HfApi(token=token)
    fs = HfFileSystem(token=token)
    labels = load_labels_uuids()
    log(f"labels exclusion set: {len(labels)} uuids")

    manifest: dict = {
        "probe": "heb-audio-643/probe-v1",
        "issue": "interscript/interscript-models#643",
        "selection_rule": (
            "official test splits; parquet files sorted by filename, row order; "
            "exclude uuids in run-062 labels.jsonl; non-empty Hebrew transcript; "
            f"{MIN_S}s <= duration <= {MAX_S}s; first CAP rows per repo; "
            "audio decoded to 16-bit PCM WAV at native sr; pointed text joined "
            "by repo+uuid from run-049 pairs-pointed.jsonl (crown plane-2.0)"
        ),
        "cap_per_repo": CAP_PER_REPO,
        "sources": {},
        "files": [],
        "exclusion_set": {
            "path": str(LABELS),
            "rows": len(labels),
            "sha256": sha256_file(LABELS) if LABELS.exists() else None,
        },
        "pointed_source": {
            "path": str(PAIRS),
            "sha256": sha256_file(PAIRS) if PAIRS.exists() else None,
        },
    }

    cap = LIMIT if LIMIT > 0 else CAP_PER_REPO
    all_rows: list[dict] = []
    for repo in SOURCES:
        audit = audit_test_split(fs, api, repo, labels)
        rows, stats = select_probe_rows(fs, api, repo, labels, cap)
        stats["audit"] = audit
        manifest["sources"][repo] = stats
        log(f"{repo}: audit={audit} selected={stats['selected']} ({stats['hours']:.2f}h)")
        all_rows.extend(rows)

    wanted = {f"{r['repo']}-{r['uuid']}" for r in all_rows}
    hits = attach_pointed(all_rows, wanted)
    manifest["pointed_joined"] = hits
    manifest["pointed_missing"] = len(all_rows) - hits

    for repo in SOURCES:
        rows = [r for r in all_rows if r["repo"] == repo]
        if not rows:
            continue
        tar_path = OUT / f"probe-{repo}.tar"
        entries = write_probe_tar(tar_path, rows)
        manifest["files"].append(
            {
                "name": tar_path.name,
                "bytes": tar_path.stat().st_size,
                "sha256": sha256_file(tar_path),
                "rows": len(rows),
                "seconds": round(sum(r["dur"] for r in rows), 2),
            }
        )
        manifest["sources"][repo]["tar_sha256"] = manifest["files"][-1]["sha256"]
        log(
            f"wrote {tar_path.name}: rows={len(rows)} "
            f"bytes={tar_path.stat().st_size} sha256={manifest['files'][-1]['sha256'][:16]}…"
        )
        del entries

    manifest["totals"] = {
        "rows": len(all_rows),
        "seconds": round(sum(r["dur"] for r in all_rows), 2),
        "hours": round(sum(r["dur"] for r in all_rows) / 3600, 4),
        "pointed": hits,
    }
    manifest["wall_s"] = round(time.time() - t0, 1)
    (OUT / "probe_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    sums = []
    for name in sorted(p.name for p in OUT.iterdir() if p.is_file()):
        if name == "SHA256SUMS.txt":
            continue
        sums.append(f"{sha256_file(OUT / name)}  {name}\n")
    (OUT / "SHA256SUMS.txt").write_text("".join(sums), encoding="utf-8")
    log(json.dumps({"totals": manifest["totals"], "files": manifest["files"]}))
    return manifest


# ---------------------------------------------------------------------------
# B. Convention audit
# ---------------------------------------------------------------------------


def load_espeak_backend():
    from phonemizer.backend import BACKENDS

    # Same construction as transformers Wav2Vec2PhonemeCTCTokenizer.init_backend
    # (used by the WO36 teacher scripts): language_switch="remove-flags".
    return BACKENDS["espeak"]("he", language_switch="remove-flags")


def is_breakage(phones: str) -> bool:
    """espeak-ng he language-switch artifact: spells letter names."""
    stripped = phones
    for ch in STRESS_CHARS:
        stripped = stripped.replace(ch, "")
    return "hiːbɹu" in stripped or "hi:bɹu" in stripped


def run_audit() -> dict:
    t0 = time.time()
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    backend = load_espeak_backend()

    result: dict = {
        "audit": "heb-audio-643/convention-audit",
        "issue": "interscript/interscript-models#643",
        "sources": {
            "labels": str(LABELS),
            "labels_sha256": sha256_file(LABELS) if LABELS.exists() else None,
            "pairs_pointed": str(PAIRS),
            "pairs_pointed_sha256": sha256_file(PAIRS) if PAIRS.exists() else None,
            "gt_tsv": str(GT),
            "gt_sha256": sha256_file(GT) if GT.exists() else None,
            "run062_verdict": "/ckpt/run-062-ivrit-student/verdict.json",
        },
    }
    verdict_path = Path("/ckpt/run-062-ivrit-student/verdict.json")
    if verdict_path.exists():
        v = json.loads(verdict_path.read_text(encoding="utf-8"))
        result["run062_reported"] = {
            k: v.get(k) for k in ("cer_raw", "cer_normalized", "pairs", "model")
        }

    # --- run-062 labels sample ---
    sample = []
    with LABELS.open(encoding="utf-8") as fh:
        for line in fh:
            if len(sample) >= AUDIT_N:
                break
            if line.strip():
                sample.append(json.loads(line))
    # labels.jsonl `uuid` already carries the repo prefix
    # ("crowd-transcribe-v5-<parquet uuid>"); pairs-pointed keys are
    # f"{repo}-{uuid}", the same key.
    sample_keys = {r["uuid"] for r in sample}
    pointed = {}
    with PAIRS.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            rec = json.loads(line)
            key = f"{rec.get('repo')}-{rec.get('uuid')}"
            if key in sample_keys:
                pointed[key] = (rec.get("pointed") or "").strip()
                if len(pointed) == len(sample_keys):
                    break

    lab_vf, lab_stress = [], []
    cer_unp, cer_pt, pt_vf = [], [], []
    broken_unp = broken_pt = 0
    matched = 0
    for r in sample:
        lab_vf.append(vowel_frac(r["ipa"]))
        lab_stress.append(1.0 if "ˈ" in r["ipa"] else 0.0)
        out_unp = backend.phonemize([r["text"]])[0]
        if is_breakage(out_unp):
            broken_unp += 1
        else:
            cer_unp.append(ncer(r["ipa"], out_unp))
        key = r["uuid"]
        pt = pointed.get(key)
        if pt:
            matched += 1
            out_pt = backend.phonemize([pt])[0]
            if is_breakage(out_pt):
                broken_pt += 1
            else:
                pt_vf.append(vowel_frac(out_pt))
                cer_pt.append(ncer(r["ipa"], out_pt))

    result["labels_sample"] = {
        "n": len(sample),
        "vowel_frac_mean": mean(lab_vf),
        "stress_mark_fraction": mean(lab_stress),
        "vs_espeak_unpointed": {
            "n_scored": len(cer_unp),
            "broken_rows": broken_unp,
            "ncer_mean": mean(cer_unp),
        },
        "pointed_join": {
            "sample_matched": matched,
            "broken_rows": broken_pt,
            "espeak_pointed_vowel_frac_mean": mean(pt_vf),
            "vs_espeak_pointed_ncer_mean": mean(cer_pt),
        },
    }

    # --- phonikud structural floors ---
    gt_rows = []
    with GT.open(encoding="utf-8") as fh:
        for line in fh:
            s, _, p = line.rstrip("\n").partition("\t")
            if s and p:
                gt_rows.append((s, p))
    gold_vf, strip_cer, espeak_cer = [], [], []
    espeak_broken = 0
    for s, p in gt_rows:
        gold_vf.append(vowel_frac(p))
        hypo = "".join(c for c in p if c not in VOWELS)
        strip_cer.append(ncer(hypo, p))
        out = backend.phonemize([s])[0]
        if is_breakage(out):
            espeak_broken += 1
        else:
            espeak_cer.append(ncer(out, p))
    result["phonikud_floors"] = {
        "rows": len(gt_rows),
        "gold_vowel_frac_mean": mean(gold_vf),
        "vowel_stripped_gold_ncer_mean": mean(strip_cer),
        "espeak_unpointed_ncer_mean": mean(espeak_cer),
        "espeak_unpointed_scored": len(espeak_cer),
        "espeak_unpointed_broken": espeak_broken,
    }

    result["wall_s"] = round(time.time() - t0, 1)
    out_path = AUDIT_DIR / "audit.json"
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    log("AUDIT " + json.dumps(result))
    return result


def main() -> int:
    if not SKIP_PROBE:
        run_probe()
    if not SKIP_AUDIT:
        run_audit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
