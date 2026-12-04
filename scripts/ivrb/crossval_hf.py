#!/usr/bin/env python3
"""IVRB §9.4 cross-validation — engine-only, decode-free.

Replicates ivrb.py --crossval exactly (same seed, same sampling, same
comparison) against the pinned harness, without the vocalizer decode loop
the full run would precede it with. §9.4 cross-checks the ROMANIZATION
ENGINE (in-process py vs iscrs binary) on >= 200 randomly sampled rows per
system — the vocalizer is not part of this measurement.
"""

import json
import os
import random
import sys
import time
from pathlib import Path

sys.path.insert(
    0, os.path.join(os.environ.get("IVRB_WORK", "/work"), "h/benchmarks/ivrb"))

import ivrb  # the pinned harness (env-pinned paths, sha-verified data)

SEED = 20261125
SAMPLE_N = 200
OUT = Path(os.environ.get("IVRB_CV_OUT", "/work/out"))
OUT.mkdir(parents=True, exist_ok=True)


def run_lang(lang: str) -> dict:
    data = ivrb.DATA[lang]
    path = Path(data["path"])
    assert path.exists(), f"data missing: {path}"
    got = ivrb.sha256_file(path)
    assert got == data["sha256"], f"data sha mismatch {lang}: {got}"
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()
            if l.strip()]
    assert len(rows) == data["rows"], f"row count {len(rows)} != {data['rows']}"

    golds = [r["tgt"].strip() for r in rows]
    if lang == "urd":
        skels = [r["src"].strip() for r in rows]
    else:
        skels = [ivrb.heb_skeleton(g) for g in golds]

    transliterate = ivrb.load_engine()

    rng = random.Random(SEED)
    sample = rng.sample(range(len(golds)), min(SAMPLE_N, len(golds)))

    crossval = {}
    for sysid in ivrb.SYSTEMS[lang]:
        agree = 0
        mism = []
        for idx in sample:
            for txt in (golds[idx], skels[idx]):
                py_out = transliterate(sysid, txt)
                rs_out = ivrb.iscrs_transliterate(sysid, txt)
                if py_out == rs_out:
                    agree += 1
                elif len(mism) < 3:
                    mism.append({"py": py_out, "rs": rs_out})
        total = 2 * len(sample)
        rate = agree / total
        crossval[sysid] = {"agreement": round(rate, 4), "checked": total,
                           "sample_mismatches": mism}
        print(f"[crossval] {lang} {sysid}: {agree}/{total}", flush=True)

    return {
        "lang": lang,
        "seed": SEED,
        "sample_rows": len(sample),
        "systems": crossval,
        "pins": {
            "data_file": str(data.get("note", "")),
            "data_sha256": data["sha256"],
            "iscrs": ivrb.ISCRS_GIT,
            "maps": ivrb.MAPS_GIT,
            "py_engine": ivrb.PY_ENGINE_GIT,
            "harness": os.environ.get("IVRB_MODELS_SHA", ""),
        },
    }


def main() -> None:
    t0 = time.time()
    records = {lang: run_lang(lang) for lang in ("urd", "heb")}
    records["_seconds"] = round(time.time() - t0, 1)
    out_path = OUT / "crossval-records.json"
    out_path.write_text(json.dumps(records, indent=1, ensure_ascii=False),
                        encoding="utf-8")
    all_pass = all(s["agreement"] == 1.0
                   for r in records.values() if isinstance(r, dict)
                   for s in r.get("systems", {}).values())
    print(f"[done] all systems 100% agreement: {all_pass}; wrote {out_path}",
          flush=True)


if __name__ == "__main__":
    main()
