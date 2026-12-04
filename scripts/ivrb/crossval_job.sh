#!/bin/bash
set -euo pipefail

WORK=/ivrbcv
MODELS_SHA="${IVRB_MODELS_SHA:?IVRB_MODELS_SHA must pin the harness commit}"
mkdir -p "$WORK/out"
cd "$WORK"

echo "[cv] harness=$MODELS_SHA engine=py@bf3ac6f maps=cc67dd3 iscrs=f054108"

# pinned sources (same pins as the decode legs, benchmarks/ivrb/hfjob.sh)
mkdir -p h/benchmarks
git clone -q --filter=blob:none https://github.com/interscript/interscript-models.git h/models
git -C h/models checkout -q "$MODELS_SHA"
cp -r h/models/benchmarks/ivrb h/benchmarks/ivrb
cp /data/ivrb_crossval_hf.py "$WORK/ivrb_crossval_hf.py"
git clone -q https://github.com/interscript/interscript-py.git ipy
git -C ipy checkout -q bf3ac6f66458c18e87ede58848d0aacdee47ef9d
git clone -q --filter=blob:none https://github.com/interscript/maps.git maps
git -C maps checkout -q cc67dd3

export IVRB_PY_SRC="$WORK/ipy/src"
export PYTHONPATH="$IVRB_PY_SRC${PYTHONPATH:+:$PYTHONPATH}"
export IVRB_MAPS="$WORK/maps/maps"
export IVRB_MODELS_SHA="$MODELS_SHA"
export IVRB_DATA_URD="$WORK/urd-test.jsonl"
export IVRB_DATA_HEB="$WORK/heb-test.jsonl"
export IVRB_CV_OUT="$WORK/out"

# deps (no onnxruntime python pkg: the crossval never loads the vocalizer;
# but the iscrs binary links ort-sys statically — g++ supplies libstdc++)
apt-get update -qq && apt-get install -y -qq python3 python3-venv g++ >/dev/null
python3 -m venv /cvvenv
export PATH="/cvvenv/bin:$PATH"
pip install -q pyyaml numpy "huggingface_hub[cli]"
export HF_TOKEN="${HF_TOKEN:?HF_TOKEN secret required}"

# data (house channels; harness sha256-verifies both)
hf buckets cp "hf://buckets/rhtse/jobs-artifacts/rababa-urdu-cc174b96/data-diacrit/test.jsonl" "$IVRB_DATA_URD"
python3 - <<'PY'
from huggingface_hub import hf_hub_download
import os, shutil
p = hf_hub_download("Interscript/hebrew-v4", "test.jsonl", repo_type="dataset",
                    token=os.environ["HF_TOKEN"])
shutil.copyfile(p, os.environ["IVRB_DATA_HEB"])
print("[cv] heb data fetched")
PY

# iscrs binary (release/0.2.2 @ f054108 — the harness pin)
git clone -q https://github.com/interscript/interscript-rs.git iscrs
git -C iscrs checkout -q f054108
# the pinned Cargo.toml declares parsanol as a maintainer-local path dep to
# "the 0.19.8 crates.io release" — redirect the transport to crates.io at
# exactly that release; the pinned code is unchanged
sed -i 's|^parsanol = .*|parsanol = "=0.19.8"|' iscrs/Cargo.toml
# the rust:1 image's default rust-lld cannot resolve C++ static-archive
# symbols (ort-sys's wchar_t strings); force the gcc linker + libstdc++
export RUSTFLAGS="-C linker=gcc -C link-arg=-lstdc++"
cargo build --release --manifest-path iscrs/Cargo.toml
export IVRB_ISCRS="$WORK/iscrs/target/release/iscrs"
"$IVRB_ISCRS" --help >/dev/null && echo "[cv] iscrs binary ok"

# §9.4 crossval (decode-free; seed + sampling identical to ivrb.py --crossval)
python3 "$WORK/ivrb_crossval_hf.py"

# upload + verify read-back
hf buckets cp "$WORK/out/crossval-records.json" \
  "hf://buckets/rhtse/jobs-artifacts/ivrb-crossval/crossval-records.json"
hf buckets cp "hf://buckets/rhtse/jobs-artifacts/ivrb-crossval/crossval-records.json" \
  "$WORK/verify-crossval-records.json"
cmp "$WORK/out/crossval-records.json" "$WORK/verify-crossval-records.json" \
  && echo "[cv] uploaded + verified"
echo "[cv] DONE"
